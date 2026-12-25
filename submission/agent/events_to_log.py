#!/usr/bin/env python3
"""把 Pi 的 JSONL 事件流转成赛题要求的 agent.log / token_ledger.json / result.json。

用法: python events_to_log.py <output_dir> <repo_path>

退出码: 0 = 判定成功, 1 = 判定失败。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BAD_STOP_REASONS = {"error", "aborted", "length"}
VERIFICATION_RE = re.compile(r"VERIFICATION\s*:\s*(PASS|FAIL)", re.IGNORECASE)


def read_events(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def text_from_message(message: dict) -> str:
    content = message.get("content", [])
    if isinstance(content, str):
        return content
    parts = []
    for block in content if isinstance(content, list) else []:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text":
            parts.append(str(block.get("text", "")))
        elif block.get("type") == "thinking":
            parts.append(str(block.get("thinking", "")))
    return "\n".join(parts)


def compact(value, limit: int = 1200) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + f"...<truncated {len(text) - limit} chars>"


def changed_files(repo: Path) -> list[str]:
    """Modified tracked files plus untracked new files (same scope as bench patch extraction)."""
    files: set[str] = set()
    for argv in (
        ["git", "diff", "--name-only", "--no-color"],
        ["git", "ls-files", "--others", "--exclude-standard"],
    ):
        try:
            proc = subprocess.run(
                argv, cwd=str(repo), capture_output=True, text=True, timeout=30,
            )
            if proc.returncode == 0:
                files.update(line for line in proc.stdout.splitlines() if line.strip())
        except (OSError, subprocess.SubprocessError):
            pass
    return sorted(files)


def harness_summary(output_dir: Path) -> dict:
    counts: dict[str, int] = {}
    path = output_dir / "harness_guard.jsonl"
    if path.exists():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            kind = str(row.get("kind", "?"))
            counts[kind] = counts.get(kind, 0) + 1
    return counts


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: events_to_log.py <output_dir> <repo_path>", file=sys.stderr)
        return 2
    output_dir = Path(sys.argv[1])
    repo = Path(sys.argv[2])
    events = read_events(output_dir / "events.jsonl")

    log_lines: list[str] = [
        f"[HEADER] generated_at={datetime.now(timezone.utc).isoformat()} "
        f"source=trajectory.jsonl events={len(events)}"
    ]
    calls: list[dict] = []
    final_text = ""
    stopped_bad: list[str] = []
    aborted = False
    retry_failed = False
    tool_starts: dict[str, dict] = {}
    tool_count = 0
    assistant_turns = 0
    pending_usage: dict | None = None

    for idx, event in enumerate(events, 1):
        kind = event.get("type", "?")
        if kind == "message_start":
            msg = event.get("message", {})
            if msg.get("role") == "assistant":
                assistant_turns += 1
                pending_usage = None
                log_lines.append(f"[{idx:04d}] MODEL_CALL start turn={assistant_turns}")
        elif kind == "message_update":
            # 流式增量里 usage 可能全为 0，仅作为 message_end 缺失时的兜底。
            usage = event.get("usage")
            if usage and int(usage.get("totalTokens", 0)) > 0:
                pending_usage = {
                    "input": int(usage.get("input", 0)),
                    "output": int(usage.get("output", 0)),
                    "totalTokens": int(usage.get("totalTokens", 0)),
                    "_source": "message_update",
                }
        elif kind == "message_end":
            msg = event.get("message", {})
            if msg.get("role") == "assistant":
                final_text = text_from_message(msg)
                usage = msg.get("usage")
                if usage and int(usage.get("totalTokens", 0)) > 0:
                    calls.append({
                        "input": int(usage.get("input", 0)),
                        "output": int(usage.get("output", 0)),
                        "cacheRead": int(usage.get("cacheRead", 0)),
                        "reasoning": int(usage.get("reasoning", 0)),
                        "totalTokens": int(usage.get("totalTokens", 0)),
                        "_source": "message_end",
                    })
                elif pending_usage is not None:
                    calls.append(pending_usage)
                pending_usage = None
                stop = msg.get("stopReason", "")
                log_lines.append(f"[{idx:04d}] MODEL_CALL end stop={stop} text={compact(final_text, 400)}")
                if stop in BAD_STOP_REASONS:
                    stopped_bad.append(str(stop))
        elif kind == "tool_execution_start":
            call_id = event.get("toolCallId", "")
            tool_starts[call_id] = event
            tool_count += 1
            log_lines.append(
                f"[{idx:04d}] TOOL_CALL start id={call_id} tool={event.get('toolName')} args={compact(event.get('args', {}))}"
            )
        elif kind == "tool_execution_end":
            call_id = event.get("toolCallId", "")
            start = tool_starts.get(call_id, {})
            result = event.get("result", {})
            content = result.get("content", []) if isinstance(result, dict) else []
            result_text = ""
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "text":
                    result_text += str(block.get("text", ""))
            log_lines.append(
                f"[{idx:04d}] TOOL_CALL end id={call_id} tool={start.get('toolName', event.get('toolName'))} "
                f"is_error={event.get('isError')} duration_ms={event.get('durationMs')} result={compact(result_text)}"
            )
        elif kind == "auto_retry_end" and event.get("success") is False:
            retry_failed = True
            log_lines.append(f"[{idx:04d}] RETRY_FAILED error={compact(event.get('finalError', ''), 400)}")
        elif kind == "auto_retry_start":
            log_lines.append(f"[{idx:04d}] RETRY attempt={event.get('attempt')} error={compact(event.get('errorMessage', ''), 200)}")
        elif kind == "compaction_start":
            log_lines.append(f"[{idx:04d}] COMPACTION reason={event.get('reason')}")
        elif kind == "agent_end":
            log_lines.append(f"[{idx:04d}] AGENT_END will_retry={event.get('willRetry')}")
        elif kind == "agent_settled":
            aborted = bool(event.get("aborted"))
            log_lines.append(f"[{idx:04d}] AGENT_SETTLED aborted={aborted}")
        elif kind == "session":
            log_lines.append(f"[{idx:04d}] SESSION id={event.get('id')} cwd={event.get('cwd')}")

    match = None
    for match in VERIFICATION_RE.finditer(final_text):
        pass
    verdict = match.group(1).upper() if match else "MISSING"
    log_lines.append(f"[END] VERIFICATION={verdict} tool_calls={tool_count} model_turns={assistant_turns}")

    exit_code_raw = output_dir / "agent.exit_code"
    try:
        agent_exit = int(exit_code_raw.read_text(encoding="utf-8").strip()) if exit_code_raw.exists() else -1
    except ValueError:
        agent_exit = -1

    # Pi 的 message_end.usage.totalTokens 是会话累计值；input/output 是单次值。
    # 因此 input/output 求和，totalTokens 取最后一次累计值。
    last = calls[-1] if calls else {}
    input_sum = sum(int(c.get("input", 0)) for c in calls)
    output_sum = sum(int(c.get("output", 0)) for c in calls)
    totals = [int(c.get("totalTokens", 0)) for c in calls]
    session_total = max(totals) if totals else 0
    if session_total == 0:
        session_total = input_sum + output_sum
    token_ledger = {
        "source": "pi-events",
        "total": {
            # Pi 的 input/output 语义随 provider 而变；totalTokens 是会话累计口径，作为主指标。
            "input": int(last.get("input", 0)),
            "output": int(last.get("output", 0)),
            "totalTokens": session_total,
        },
        "per_call_input_sum": input_sum,
        "per_call_output_sum": output_sum,
        "calls": calls,
    }

    harness = harness_summary(output_dir)
    if harness:
        log_lines.append(
            "[HARNESS] " + " ".join(f"{k}={v}" for k, v in sorted(harness.items()))
        )

    files = changed_files(repo)
    reasons: list[str] = []
    if agent_exit != 0:
        reasons.append(f"agent_exit={agent_exit}")
    if aborted:
        reasons.append("aborted")
    if retry_failed:
        reasons.append("auto_retry_failed")
    if stopped_bad:
        reasons.append("bad_stop=" + ",".join(sorted(set(stopped_bad))))
    if verdict != "PASS":
        reasons.append(f"verification={verdict}")
    if not files:
        reasons.append("empty_patch")

    success = not reasons
    result = {
        "success": success,
        "reasons": reasons,
        "verification": verdict,
        "agent_exit_code": agent_exit,
        "changed_files": files,
        "tool_calls": tool_count,
        "model_turns": assistant_turns,
        "tokens": token_ledger["total"],
        "harness": harness,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "agent.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    (output_dir / "token_ledger.json").write_text(
        json.dumps(token_ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (output_dir / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"agent result: {'PASS' if success else 'FAIL'} ({', '.join(reasons) if reasons else 'ok'})", file=sys.stderr)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
