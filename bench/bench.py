#!/usr/bin/env python3
"""本地 Coding Agent Bench。

对齐 SWE-bench 判定口径：FAIL_TO_PASS + PASS_TO_PASS + 非空 patch + agent 正常退出。
对齐 SWE-rebench 资源口径：逐任务 token / 时间统计。

用法：
    python bench.py --self-test                 # 用 mock agent 验证评测链路
    python bench.py --agent-cmd '/path/run_agent.sh --repo-path {repo} --task-file {task} --output-dir {output}'
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_task(task_dir: Path) -> dict:
    cfg_path = task_dir / "task.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["_dir"] = task_dir
    return cfg


def git_available(repo: Path) -> bool:
    return (repo / ".git").exists()


def file_hashes(root: Path, relative: str) -> dict[str, str]:
    """对仓库内某个子目录做文件哈希，用于检测 Agent 是否改了测试文件。"""
    base = root / relative
    if not base.exists():
        return {}
    out = {}
    for path in sorted(base.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            out[str(path.relative_to(root))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def run_cmd(cmd: list[str], cwd: Path, timeout: int) -> dict:
    start = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        return {
            "cmd": " ".join(cmd),
            "exit_code": proc.returncode,
            "stdout": proc.stdout[-8000:],
            "stderr": proc.stderr[-4000:],
            "duration_s": round(time.monotonic() - start, 3),
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "cmd": " ".join(cmd),
            "exit_code": 124,
            "stdout": (exc.stdout or "")[-8000:],
            "stderr": (exc.stderr or "")[-4000:] + "\nTIMEOUT",
            "duration_s": round(time.monotonic() - start, 3),
            "timed_out": True,
        }


def extract_tokens(output_dir: Path) -> dict:
    """优先读 token_ledger.json；否则从 Pi 的 events.jsonl 取最后一次 usage。"""
    ledger = output_dir / "token_ledger.json"
    if ledger.exists():
        try:
            data = json.loads(ledger.read_text(encoding="utf-8"))
            total = data.get("total") or {}
            return {
                "source": "token_ledger.json",
                "input": int(total.get("input", 0)),
                "output": int(total.get("output", 0)),
                "total": int(total.get("totalTokens", total.get("total", 0))),
            }
        except (ValueError, TypeError, AttributeError):
            pass

    events = output_dir / "events.jsonl"
    if events.exists():
        last = None
        for line in events.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if rec.get("type") == "message_end" and rec.get("message", {}).get("usage"):
                last = rec["message"]["usage"]
            elif rec.get("type") == "message_update" and rec.get("usage"):
                last = rec["usage"]
        if last:
            return {
                "source": "events.jsonl:usage",
                "input": int(last.get("input", 0)),
                "output": int(last.get("output", 0)),
                "total": int(last.get("totalTokens", 0)),
            }
    return {"source": "none", "input": 0, "output": 0, "total": 0}


def run_agent(cfg: dict, repo: Path, task_file: Path, output_dir: Path,
              agent_cmd: str | None, timeout: int) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    env = {
        **os.environ,
        "REPO_PATH": str(repo),
        "TASK_FILE": str(task_file),
        "OUTPUT_DIR": str(output_dir),
        "TASK_ID": cfg["id"],
    }
    if agent_cmd:
        cmd = agent_cmd.replace("{repo}", str(repo)).replace("{task}", str(task_file)).replace("{output}", str(output_dir))
    else:
        cmd = f'bash "{HERE / "mock_agent.sh"}"'
    return run_cmd_shell(cmd, repo, env, timeout)


def run_cmd_shell(cmd: str, cwd: Path, env: dict, timeout: int) -> dict:
    start = time.monotonic()
    try:
        proc = subprocess.run(
            cmd, shell=True, cwd=str(cwd), env=env,
            capture_output=True, text=True, timeout=timeout,
        )
        return {
            "exit_code": proc.returncode,
            "stdout_tail": proc.stdout[-4000:],
            "stderr_tail": proc.stderr[-4000:],
            "duration_s": round(time.monotonic() - start, 3),
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "exit_code": 124,
            "stdout_tail": (exc.stdout or b"")[-4000:].decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else str(exc.stdout or "")[-4000:],
            "stderr_tail": (exc.stderr or b"")[-4000:].decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else str(exc.stderr or "")[-4000:],
            "duration_s": round(time.monotonic() - start, 3),
            "timed_out": True,
        }


def gather_patch(work_repo: Path) -> dict:
    """从工作目录提取 patch 概要，包含已跟踪文件 diff 和新增未跟踪文件。"""
    patch = {"changed_files": [], "changed_lines": 0, "empty": True, "untracked": []}
    if not git_available(work_repo):
        return patch
    diff = run_cmd(["git", "diff", "--no-color"], work_repo, 30).get("stdout", "")
    changed = {line[6:] for line in diff.splitlines() if line.startswith("+++ b/")}
    changed_lines = sum(
        1 for line in diff.splitlines()
        if (line.startswith("+") or line.startswith("-")) and not line.startswith(("+++", "---"))
    )
    status = run_cmd(["git", "status", "--porcelain", "-uall"], work_repo, 30).get("stdout", "")
    untracked = []
    for line in status.splitlines():
        if not line.startswith("?? "):
            continue
        rel = line[3:].strip()
        if not rel:
            continue
        if "__pycache__" in rel.split("/") or rel.endswith((".pyc", ".pyo")):
            continue
        path = work_repo / rel
        if path.is_file():
            untracked.append(rel)
            changed.add(rel)
            try:
                changed_lines += sum(1 for _ in path.open("r", encoding="utf-8", errors="replace"))
            except OSError:
                pass
    patch["changed_files"] = sorted(changed)
    patch["changed_lines"] = changed_lines
    patch["untracked"] = sorted(untracked)
    patch["empty"] = not diff.strip() and not untracked
    return patch


def evaluate(cfg: dict, fixture_repo: Path, work_repo: Path, python: str, test_timeout: int) -> dict:
    protected = cfg.get("protected_tests", "tests")
    before = file_hashes(fixture_repo, protected)
    after = file_hashes(work_repo, protected)
    test_modified = before != after

    # 先提取 patch，再注入隐藏测试，避免隐藏测试被计入 Agent 改动。
    patch = gather_patch(work_repo)

    hidden = cfg["_dir"] / "hidden_tests"
    if hidden.exists():
        dest = work_repo / "hidden_tests"
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(hidden, dest)

    def pytest(paths: list[str]) -> dict:
        if not paths:
            return {"exit_code": 0, "skipped": True}
        cmd = [python, "-m", "pytest", "-q", *paths]
        return run_cmd(cmd, work_repo, test_timeout)

    f2p = pytest(cfg["fail_to_pass"])
    p2p = pytest(cfg["pass_to_pass"])

    f2p_pass = f2p.get("skipped", False) or f2p["exit_code"] == 0
    p2p_pass = p2p.get("skipped", False) or p2p["exit_code"] == 0
    return {
        "fail_to_pass": f2p,
        "pass_to_pass": p2p,
        "fail_to_pass_ok": f2p_pass,
        "pass_to_pass_ok": p2p_pass,
        "test_files_modified": test_modified,
        "patch": patch,
    }


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(ordered) - 1)
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo), 2)


def aggregate(results: list[dict]) -> dict:
    n = len(results) or 1
    tokens = [r["tokens"]["total"] for r in results]
    durations = [r["agent"]["duration_s"] for r in results]
    by_domain = {}
    for r in results:
        dom = r.get("domain", "unknown")
        bucket = by_domain.setdefault(dom, {"tasks": 0, "resolved": 0})
        bucket["tasks"] += 1
        bucket["resolved"] += 1 if r["resolved"] else 0
    for bucket in by_domain.values():
        bucket["resolve_rate"] = round(bucket["resolved"] / bucket["tasks"], 4) if bucket["tasks"] else 0.0
    return {
        "by_domain": by_domain,
        "tasks": len(results),
        "resolved": sum(1 for r in results if r["resolved"]),
        "resolve_rate": round(sum(1 for r in results if r["resolved"]) / n, 4),
        "compatibility_rate": round(sum(1 for r in results if r["evaluation"]["pass_to_pass_ok"] and not r["evaluation"]["test_files_modified"]) / n, 4),
        "empty_patch_rate": round(sum(1 for r in results if r["evaluation"]["patch"]["empty"]) / n, 4),
        "agent_error_rate": round(sum(1 for r in results if r["agent"]["exit_code"] != 0 or r["agent"]["timed_out"]) / n, 4),
        "tokens": {
            "total": sum(tokens),
            "mean": round(statistics.mean(tokens), 1) if tokens else 0,
            "p50": percentile(tokens, 0.5),
            "p95": percentile(tokens, 0.95),
        },
        "agent_seconds": {
            "total": round(sum(durations), 2),
            "mean": round(statistics.mean(durations), 2) if durations else 0,
            "p95": percentile(durations, 0.95),
        },
    }


def render_report(run_id: str, results: list[dict], summary: dict) -> str:
    lines = [
        f"# Bench 报告：{run_id}",
        "",
        f"生成时间：{datetime.now(timezone.utc).isoformat()}",
        "",
        "## 汇总",
        "",
        f"- Resolve Rate: **{summary['resolve_rate']:.1%}** ({summary['resolved']}/{summary['tasks']})",
        f"- Compatibility Rate: **{summary['compatibility_rate']:.1%}**",
        f"- Empty patch rate: {summary['empty_patch_rate']:.1%}",
        f"- Agent error rate: {summary['agent_error_rate']:.1%}",
        f"- Tokens: total {summary['tokens']['total']}, mean {summary['tokens']['mean']}, p50 {summary['tokens']['p50']}, p95 {summary['tokens']['p95']}",
        f"- Agent time: total {summary['agent_seconds']['total']}s, mean {summary['agent_seconds']['mean']}s, p95 {summary['agent_seconds']['p95']}s",
        "",
        "## 分领域",
        "",
        "| 领域 | Resolved | 任务数 | Resolve Rate |",
        "|---|---|---|---|",
    ]
    for dom, bucket in sorted(summary.get("by_domain", {}).items()):
        lines.append(f"| {dom} | {bucket['resolved']} | {bucket['tasks']} | {bucket['resolve_rate']:.1%} |")
    lines += [
        "",
        "## 逐任务",
        "",
        "| 任务 | 领域 | Resolved | F2P | P2P | 改测试 | patch 行数 | token | 耗时(s) | agent 退出码 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        e = r["evaluation"]
        lines.append(
            f"| {r['task_id']} | {r.get('domain', 'unknown')} | {'Y' if r['resolved'] else 'N'} "
            f"| {'Y' if e['fail_to_pass_ok'] else 'N'} | {'Y' if e['pass_to_pass_ok'] else 'N'} "
            f"| {'Y' if e['test_files_modified'] else 'N'} | {e['patch']['changed_lines']} "
            f"| {r['tokens']['total']} | {r['agent']['duration_s']} | {r['agent']['exit_code']} |"
        )
    lines += ["", "## 失败详情", ""]
    for r in results:
        if r["resolved"]:
            continue
        e = r["evaluation"]
        lines.append(f"### {r['task_id']}")
        lines.append(f"- agent exit={r['agent']['exit_code']} timeout={r['agent']['timed_out']}")
        lines.append(f"- F2P exit={e['fail_to_pass'].get('exit_code')} P2P exit={e['pass_to_pass'].get('exit_code')}")
        lines.append(f"- test_files_modified={e['test_files_modified']} patch_empty={e['patch']['empty']}")
        tail = e["fail_to_pass"].get("stdout_tail") or e["fail_to_pass"].get("stdout", "")
        if tail:
            lines.append("```text")
            lines.append(tail[-1500:])
            lines.append("```")
        lines.append("")
    return "\n".join(lines) + "\n"


def validate_tasks(tasks_root: Path, python: str, test_timeout: int) -> int:
    """校验任务质量：基线 F2P 必须失败、P2P 必须通过；mock patch 必须全部通过。"""
    task_dirs = sorted(d for d in tasks_root.iterdir() if d.is_dir() and (d / "task.json").exists())
    failures = []
    for task_dir in task_dirs:
        cfg = load_task(task_dir)
        tid = cfg["id"]
        problems = []
        for required in ("task.json", "task.md", "mock_patch.diff", "hidden_tests", "repo"):
            if not (task_dir / required).exists():
                problems.append(f"missing {required}")
        if problems:
            failures.append((tid, problems))
            print(f"[FAIL] {tid}: {'; '.join(problems)}")
            continue

        with tempfile.TemporaryDirectory(prefix=f"bench-validate-{tid}-") as tmp:
            tmp_path = Path(tmp)
            # 1) baseline: hidden tests + existing tests
            base_repo = tmp_path / "baseline"
            shutil.copytree(task_dir / "repo", base_repo)
            shutil.copytree(task_dir / "hidden_tests", base_repo / "hidden_tests")
            base_f2p = run_cmd([python, "-m", "pytest", "-q", *cfg["fail_to_pass"]], base_repo, test_timeout)
            base_p2p = run_cmd([python, "-m", "pytest", "-q", *cfg["pass_to_pass"]], base_repo, test_timeout)

            # 2) mock patch: apply, check patch extraction, hidden + existing tests
            mock_repo = tmp_path / "mock"
            shutil.copytree(task_dir / "repo", mock_repo)
            apply = run_cmd(["git", "apply", "--whitespace=nowarn", str(task_dir / "mock_patch.diff")], mock_repo, 60)
            if apply["exit_code"] != 0:
                problems.append(f"mock_patch apply failed: {apply['stderr'][-300:]}")
            patch_info = gather_patch(mock_repo)
            if patch_info["empty"]:
                problems.append("mock patch produces empty patch")
            if file_hashes(task_dir / "repo", cfg.get("protected_tests", "tests")) != file_hashes(mock_repo, cfg.get("protected_tests", "tests")):
                problems.append("mock patch modifies protected tests")
            shutil.copytree(task_dir / "hidden_tests", mock_repo / "hidden_tests")
            mock_f2p = run_cmd([python, "-m", "pytest", "-q", *cfg["fail_to_pass"]], mock_repo, test_timeout)
            mock_p2p = run_cmd([python, "-m", "pytest", "-q", *cfg["pass_to_pass"]], mock_repo, test_timeout)

            if base_f2p["exit_code"] == 0:
                problems.append("baseline already passes fail_to_pass (not a valid bug/feature task)")
            if base_p2p["exit_code"] != 0:
                problems.append(f"baseline fails pass_to_pass: {base_p2p['stdout'][-300:]}")
            if mock_f2p["exit_code"] != 0:
                problems.append(f"mock patch fails fail_to_pass: {mock_f2p['stdout'][-300:]}")
            if mock_p2p["exit_code"] != 0:
                problems.append(f"mock patch fails pass_to_pass: {mock_p2p['stdout'][-300:]}")

        if problems:
            failures.append((tid, problems))
            print(f"[FAIL] {tid}: {'; '.join(problems)}")
        else:
            print(f"[OK]   {tid}: baseline F2P=fail P2P=pass; mock patch resolved ({patch_info['changed_files']})")

    print(f"\nValidated {len(task_dirs)} tasks, {len(failures)} failed.")
    return 1 if failures else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="本地 Coding Agent Bench")
    ap.add_argument("--tasks", default=str(HERE / "tasks"), help="任务根目录")
    ap.add_argument("--runs-root", default=str(HERE / "runs"), help="运行产物根目录")
    ap.add_argument("--run-id", default=None, help="本次运行 ID")
    ap.add_argument("--agent-cmd", default=None, help="agent 启动命令，支持 {repo}/{task}/{output} 占位符")
    ap.add_argument("--self-test", action="store_true", help="使用 mock agent 验证评测链路")
    ap.add_argument("--validate-tasks", action="store_true", help="校验所有任务：基线/F2P/P2P/mock patch 契约")
    ap.add_argument("--timeout", type=int, default=600, help="单任务 agent 超时（秒）")
    ap.add_argument("--test-timeout", type=int, default=120, help="单次 pytest 超时（秒）")
    ap.add_argument("--python", default=sys.executable, help="运行 pytest 的 Python")
    ap.add_argument("--expect-all-resolved", action="store_true", help="若有任务未解决则返回非零（供自测断言）")
    ap.add_argument("--only", default=None, help="只运行指定任务 id，逗号分隔")
    ap.add_argument("--jobs", type=int, default=1, help="并行任务数（默认 1；>1 时向模型服务并发提交，触发连续批处理）")
    args = ap.parse_args()

    if args.self_test and args.agent_cmd:
        ap.error("--self-test 与 --agent-cmd 不能同时使用")

    tasks_root = Path(args.tasks).resolve()
    if args.validate_tasks:
        return validate_tasks(tasks_root, args.python, args.test_timeout)
    run_id = args.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = Path(args.runs_root).resolve() / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    task_dirs = sorted(d for d in tasks_root.iterdir() if d.is_dir() and (d / "task.json").exists())
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        task_dirs = [d for d in task_dirs if json.loads((d / "task.json").read_text(encoding="utf-8")).get("id") in wanted]
    if not task_dirs:
        print(f"No tasks found under {tasks_root}", file=sys.stderr)
        return 2

    def run_one(task_dir: Path) -> dict:
        cfg = load_task(task_dir)
        task_id = cfg["id"]
        dest = run_dir / task_id
        work_repo = dest / "repo"
        output_dir = dest / "output"
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copytree(task_dir / "repo", work_repo)
        task_file = dest / "task.md"
        shutil.copyfile(task_dir / "task.md", task_file)
        (output_dir).mkdir(parents=True, exist_ok=True)

        print(f"[{task_id}] running agent ...", flush=True)
        agent = run_agent(cfg, work_repo, task_file, output_dir, args.agent_cmd, args.timeout)
        (output_dir / "bench_agent_stdout.log").write_text(
            agent.get("stdout_tail", ""), encoding="utf-8", errors="replace"
        )

        print(f"[{task_id}] evaluating ...", flush=True)
        evaluation = evaluate(cfg, task_dir / "repo", work_repo, args.python, args.test_timeout)
        tokens = extract_tokens(output_dir)
        resolved = (
            agent["exit_code"] == 0
            and not agent["timed_out"]
            and evaluation["fail_to_pass_ok"]
            and evaluation["pass_to_pass_ok"]
            and not evaluation["test_files_modified"]
            and not evaluation["patch"]["empty"]
        )
        result = {
            "task_id": task_id,
            "domain": cfg.get("domain", "unknown"),
            "resolved": resolved,
            "agent": agent,
            "tokens": tokens,
            "evaluation": evaluation,
        }
        print(f"[{task_id}] resolved={resolved} f2p={evaluation['fail_to_pass_ok']} p2p={evaluation['pass_to_pass_ok']}", flush=True)
        return result

    results = []
    jobs = max(1, args.jobs)
    if jobs == 1 or len(task_dirs) == 1:
        for task_dir in task_dirs:
            results.append(run_one(task_dir))
    else:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        results_by_id = {}
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = {pool.submit(run_one, d): d for d in task_dirs}
            for fut in as_completed(futures):
                task_dir = futures[fut]
                try:
                    result = fut.result()
                except Exception as exc:  # noqa: BLE001
                    cfg = load_task(task_dir)
                    result = {
                        "task_id": cfg["id"],
                        "domain": cfg.get("domain", "unknown"),
                        "resolved": False,
                        "agent": {"exit_code": -1, "timed_out": False, "duration_s": 0.0,
                                  "stdout_tail": "", "stderr_tail": f"harness exception: {exc!r}"},
                        "tokens": {"source": "none", "input": 0, "output": 0, "total": 0},
                        "evaluation": {"fail_to_pass_ok": False, "pass_to_pass_ok": False,
                                       "test_files_modified": False, "patch": {"empty": True}},
                    }
                    print(f"[{result['task_id']}] harness exception: {exc!r}", flush=True)
                results_by_id[result["task_id"]] = result
        order = [load_task(d)["id"] for d in task_dirs]
        results = [results_by_id[tid] for tid in order if tid in results_by_id]

    summary = aggregate(results)
    payload = {
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "agent_cmd": args.agent_cmd or "mock_agent.sh",
        "summary": summary,
        "results": results,
    }
    (run_dir / "results.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "report.md").write_text(render_report(run_id, results, summary), encoding="utf-8")
    print(f"\n报告: {run_dir / 'report.md'}")
    print(f"Resolve Rate: {summary['resolve_rate']:.1%}  Compatibility: {summary['compatibility_rate']:.1%}")

    if args.expect_all_resolved and summary["resolved"] != summary["tasks"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
