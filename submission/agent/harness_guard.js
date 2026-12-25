// Harness guard for unattended benchmark runs (Pi extension, dependency-free).
//
// Mechanisms distilled from open-source coding-agent harnesses and papers:
// - mini-SWE-agent: wall-time/step limits, observation head/tail truncation,
//   old-context truncation (TruncateContext).
// - SWE-agent: max observation length with explicit head/tail warning and
//   command timeout guidance.
// - Pi (earendil-works/pi): extension lifecycle hooks (tool_call / tool_result /
//   context / message_end / message_update) enforce limits inside the native
//   loop without changing the agent protocol.
// - InfiniCoder: separate model self-report from acceptance; keep source edits
//   restricted and never let the model edit existing tests.
// - little-coder + pi-small-model-addons (Pi ecosystem, tuned for Qwen-class
//   local models, incl. observed Qwen3.8-27B loop/thrash failures):
//   write-vs-edit guard, read-before-edit guard, read-directory redirect,
//   window/cycle/mutation-aware repetition-loop abort, degenerate streamed-text
//   repetition abort.
// - SoL-Pi / pi-diet / transparent-compact-pi / pi-vcc / pi-output-parser:
//   preserve evidence via spill files with recoverable path, keep prose verbatim
//   while trimming old tool outputs transparently, repair malformed text tool
//   calls at message_end.
//
// Only node built-ins are imported so `pi --extension <path>` works even with
// `--no-extensions`.

import fs from "node:fs";
import path from "node:path";
import os from "node:os";

const envInt = (name, fallback) => {
  const raw = process.env[name];
  if (raw === undefined || raw === "") return fallback;
  const value = Number.parseInt(raw, 10);
  return Number.isFinite(value) && value >= 0 ? value : fallback;
};
const envFlag = (name, fallback) => {
  const raw = process.env[name];
  if (raw === undefined || raw === "") return fallback;
  return !["0", "false", "no", "off"].includes(raw.toLowerCase());
};

const START_MS = Date.now();
const WALL_BUDGET_SEC = envInt("HARNESS_TIME_BUDGET_SEC", 0);
const SOFT_RATIO = Math.min(0.95, Math.max(0.3, Number(process.env.HARNESS_SOFT_RATIO || 0.65)));
const HARD_RATIO = Math.min(0.98, Math.max(SOFT_RATIO + 0.05, Number(process.env.HARNESS_HARD_RATIO || 0.88)));
const MAX_TOOL_CALLS = envInt("HARNESS_MAX_TOOL_CALLS", 64);
const MAX_MODEL_TURNS = envInt("HARNESS_MAX_MODEL_TURNS", 60);
const MAX_OBS_CHARS = envInt("HARNESS_MAX_OBS_CHARS", 10000);
const OLD_OBS_CHARS = envInt("HARNESS_OLD_OBS_CHARS", 1200);
const KEEP_RECENT_TOOL_RESULTS = envInt("HARNESS_KEEP_RECENT_TOOLS", 4);
const PROTECT_TESTS = envFlag("HARNESS_PROTECT_TESTS", true);
const WRITE_GUARD = envFlag("HARNESS_WRITE_GUARD", true);
const READ_BEFORE_EDIT = envFlag("HARNESS_READ_BEFORE_EDIT", true);
const TEXT_LOOP_GUARD = envFlag("HARNESS_TEXT_LOOP", true);
const REPAIR_TOOL_CALLS = envFlag("HARNESS_REPAIR_TOOL_CALLS", true);
const MAX_BASH_TIMEOUT_SEC = envInt("HARNESS_MAX_BASH_TIMEOUT_SEC", 90);
const LOOP_THRESHOLD = Math.max(2, envInt("HARNESS_LOOP_THRESHOLD", 3));
const LOOP_WINDOW = Math.max(LOOP_THRESHOLD, envInt("HARNESS_LOOP_WINDOW", LOOP_THRESHOLD * 4));
const LOOP_STOP_AFTER = envInt("HARNESS_LOOP_STOP_AFTER", 3);
const TEXT_MIN_PERIOD = Math.max(16, envInt("HARNESS_TEXT_MIN_PERIOD", 64));
const TEXT_REPEATS = Math.max(2, envInt("HARNESS_TEXT_REPEATS", 3));
const LOG_PATH = process.env.HARNESS_LOG_PATH || "";
const OBS_DIR = process.env.HARNESS_OBS_DIR || "";
const REPO_ROOT = process.env.HARNESS_REPO_ROOT || "";

const TEST_PATH_RE = /(^|\/)(tests?|__tests__)(\/|$)|(^|\/)test_[^/]*\.py$|_test\.(py|go)$|\.(test|spec)\.[cm]?[jt]sx?$/;
const MUTATING_TOOLS = new Set(["write", "edit", "multi_edit", "patch", "apply_patch", "create"]);
const MUTATING_BASH =
  /(^|[;&|]\s*)(rm|mv|cp|mkdir|rmdir|touch|ln|chmod|chown|tee|install|patch|make)\b|>>?\s*\S|\bsed\s+-i|\bgit\s+(add|commit|checkout|apply|reset|restore|rm|mv)\b|\b(npm|pnpm|yarn|bun|pip|pip3|uv|cargo|go|brew)\s+(i|install|add|remove|uninstall|build)\b|\bdocker\s+(build|run)\b/;
const INERT_SHELL = [
  /'[^']*'|"(?:[^"\\]|\\.)*"/g,
  /\d*>&\s*-?\d*/g,
  /(?:\d*|&)>>?\s*\/dev\/null\b/g,
];
const PROTECTED_SEGMENTS = ["/.git/", "/node_modules/"];
const KNOWN_TOOLS = new Set(["read", "bash", "edit", "write", "grep", "find", "ls"]);

let state = {};

function resetState() {
  state = {
    toolCalls: 0,
    modelTurns: 0,
    blocked: 0,
    budgetBlocked: 0,
    loopBlocked: 0,
    truncatedResults: 0,
    prunedResults: 0,
    spilledOutputs: 0,
    repairedCalls: 0,
    dirRedirects: 0,
    warnedSoft: false,
    loopWindow: [],
    readFiles: new Set(),
    deletedFiles: new Set(),
    spillPaths: new Map(),
    obsCounter: 0,
    textCheckedAt: 0,
    textAborted: false,
  };
}
resetState();

function elapsedSec() {
  return (Date.now() - START_MS) / 1000;
}
function overSoft() {
  if (WALL_BUDGET_SEC > 0 && elapsedSec() >= WALL_BUDGET_SEC * SOFT_RATIO) return true;
  return MAX_TOOL_CALLS > 0 && state.toolCalls >= Math.floor(MAX_TOOL_CALLS * 0.75);
}
function overHard() {
  if (WALL_BUDGET_SEC > 0 && elapsedSec() >= WALL_BUDGET_SEC * HARD_RATIO) return true;
  if (MAX_TOOL_CALLS > 0 && state.toolCalls >= MAX_TOOL_CALLS) return true;
  return MAX_MODEL_TURNS > 0 && state.modelTurns >= MAX_MODEL_TURNS;
}
function remainingSec() {
  if (WALL_BUDGET_SEC <= 0) return null;
  return Math.max(0, WALL_BUDGET_SEC - elapsedSec());
}
function budgetLine() {
  const rem = remainingSec();
  const remainingCalls = MAX_TOOL_CALLS > 0 ? Math.max(0, MAX_TOOL_CALLS - state.toolCalls) : null;
  const parts = [];
  if (rem !== null) parts.push(`${Math.round(rem)}s wall budget left`);
  if (remainingCalls !== null) parts.push(`${remainingCalls} tool calls left`);
  return parts.join(", ");
}
function logGuard(kind, detail) {
  const entry = { ts: new Date().toISOString(), elapsed_sec: Number(elapsedSec().toFixed(2)), kind, ...detail };
  const line = JSON.stringify(entry);
  console.error(`[harness] ${line}`);
  if (LOG_PATH) {
    try {
      fs.appendFileSync(LOG_PATH, line + "\n");
    } catch {
      // logging must never break the agent loop
    }
  }
}

function headTail(text, limit, label, extra = "") {
  if (text.length <= limit) return text;
  const head = Math.floor(limit * 0.55);
  const tail = limit - head;
  const elided = text.length - head - tail;
  return (
    `<warning>\n${label}\n</warning>\n` +
    `<output_head>\n${text.slice(0, head)}\n</output_head>\n` +
    `<elided_chars>${elided} characters elided</elided_chars>\n` +
    `<output_tail>\n${text.slice(-tail)}</output_tail>` +
    (extra ? `\n${extra}` : "")
  );
}

function resolveToCwd(input, cwd) {
  if (typeof input !== "string" || !input) return "";
  let p = input.replace(/[\u00A0\u2000-\u200A\u202F\u205F\u3000]/g, " ");
  if (p.startsWith("@")) p = p.slice(1);
  if (p === "~") return os.homedir();
  if (p.startsWith("~/")) return path.join(os.homedir(), p.slice(2));
  if (p.startsWith("file://")) {
    try {
      return new URL(p).pathname;
    } catch {
      // fall through
    }
  }
  return path.isAbsolute(p) ? path.resolve(p) : path.resolve(cwd || process.cwd(), p);
}

function toolInputPath(input) {
  if (!input || typeof input !== "object") return "";
  if (typeof input.path === "string") return input.path;
  if (typeof input.file_path === "string") return input.file_path;
  return "";
}

function isTestPath(filePath, cwd) {
  if (!filePath) return false;
  const abs = resolveToCwd(filePath, cwd);
  let rel = abs;
  try {
    rel = path.relative(cwd || process.cwd(), abs).replaceAll(path.sep, "/");
  } catch {
    rel = abs.replaceAll(path.sep, "/");
  }
  return TEST_PATH_RE.test(rel);
}

function stableStringify(value) {
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return "[" + value.map(stableStringify).join(",") + "]";
  const keys = Object.keys(value).sort();
  return "{" + keys.map((k) => JSON.stringify(k) + ":" + stableStringify(value[k])).join(",") + "}";
}
function hashCall(name, input) {
  try {
    return `${name}::${stableStringify(input)}`;
  } catch {
    return `${name}::<unserializable>`;
  }
}
function strippedCommand(command) {
  return INERT_SHELL.reduce((s, re) => s.replace(re, " "), command);
}
function isMutatingCall(name, input) {
  if (MUTATING_TOOLS.has(String(name || "").toLowerCase())) return true;
  if (name !== "bash") return false;
  const command = input && typeof input.command === "string" ? input.command : "";
  return MUTATING_BASH.test(strippedCommand(command));
}

function saveSpill(fullText, toolName, toolCallId) {
  try {
    const dir = OBS_DIR || path.join(os.tmpdir(), "harness-observations");
    fs.mkdirSync(dir, { recursive: true });
    state.obsCounter += 1;
    const safeName = `${String(toolName || "tool").replace(/[^a-zA-Z0-9_.-]/g, "_")}_${String(state.obsCounter).padStart(4, "0")}.txt`;
    const filePath = path.join(dir, safeName);
    fs.writeFileSync(filePath, fullText, "utf8");
    if (toolCallId) state.spillPaths.set(toolCallId, filePath);
    state.spilledOutputs += 1;
    return filePath;
  } catch {
    return "";
  }
}

function editRecipe(resolved) {
  return (
    `Write refused — ${resolved} already exists.\n` +
    "Write is for creating NEW files only. To change an existing file, use `edit` with an `edits` array:\n" +
    `  {"path": ${JSON.stringify(resolved)}, "edits": [{"oldText": "<exact current text>", "newText": "<replacement>"}]}\n` +
    "If you do not know the file's exact current content, Read it first (read-before-edit is enforced). " +
    "Do NOT retry write on this path."
  );
}

function editBeforeReadReason(resolved) {
  return (
    `File must be read first before edit — ${resolved} has not been read in this session.\n` +
    `Read ${resolved} first to get the exact current text for oldText (whitespace and indentation must match), ` +
    "then issue edit. Do NOT guess the file's contents."
  );
}

function normaliseText(text) {
  return text.replace(/\s+/g, " ").trim();
}
function repeatingSuffix(tail, repeats) {
  const n = tail.length;
  const maxPeriod = Math.floor(n / repeats);
  for (let p = 1; p <= maxPeriod; p += 1) {
    if (tail.charCodeAt(n - 1) !== tail.charCodeAt(n - 1 - p)) continue;
    const last = tail.slice(n - p);
    let matched = true;
    for (let r = 2; r <= repeats; r += 1) {
      if (tail.slice(n - r * p, n - (r - 1) * p) !== last) {
        matched = false;
        break;
      }
    }
    if (matched) return last;
  }
  return null;
}
function streamedText(message) {
  const content = message && message.content;
  if (!Array.isArray(content)) return "";
  let out = "";
  for (const block of content) {
    if (block && typeof block.text === "string") out += block.text;
    else if (block && typeof block.thinking === "string") out += block.thinking;
  }
  return out;
}

// --- Malformed text tool-call repair (pi-output-parser style) ----------------
function normaliseToolCall(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const obj = raw;
  const name =
    (typeof obj.name === "string" && obj.name) ||
    (typeof obj.tool === "string" && obj.tool) ||
    (typeof obj.tool_name === "string" && obj.tool_name) ||
    (obj.function && typeof obj.function === "object" && typeof obj.function.name === "string" && obj.function.name) ||
    null;
  if (!name) return null;
  let input = null;
  for (const key of ["parameters", "input", "arguments", "args", "tool_input"]) {
    const val = obj[key];
    if (val && typeof val === "object" && !Array.isArray(val)) {
      input = val;
      break;
    }
    if (typeof val === "string") {
      try {
        const parsed = JSON.parse(val);
        if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
          input = parsed;
          break;
        }
      } catch {
        // not JSON
      }
    }
  }
  if (!input && obj.function && typeof obj.function === "object" && typeof obj.function.arguments === "string") {
    try {
      const parsed = JSON.parse(obj.function.arguments);
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) input = parsed;
    } catch {
      // ignore
    }
  }
  return { name, input: input || {} };
}

function parseTextToolCall(text) {
  const trimmed = text.trim();
  const fenced = trimmed.match(/^```(?:tool|json|javascript|js)?\s*\n([\s\S]*?)\n?```\s*$/m);
  if (fenced) {
    try {
      const parsed = normaliseToolCall(JSON.parse(fenced[1].trim()));
      if (parsed) return parsed;
    } catch {
      // try other formats
    }
  }
  for (const tag of ["tool_call", "tool_use", "function_call"]) {
    const match = trimmed.match(new RegExp(`<${tag}[^>]*>([\\s\\S]*?)<\\/${tag}>`, "i"));
    if (match) {
      try {
        const parsed = normaliseToolCall(JSON.parse(match[1].trim()));
        if (parsed) return parsed;
      } catch {
        // try other formats
      }
    }
  }
  if (trimmed.startsWith("{")) {
    try {
      const parsed = normaliseToolCall(JSON.parse(trimmed));
      if (parsed) return parsed;
    } catch {
      // not bare JSON
    }
  }
  return null;
}

export default function harnessGuard(pi) {
  const knownTools = () => {
    const names = new Set(KNOWN_TOOLS);
    try {
      const all = typeof pi.getAllTools === "function" ? pi.getAllTools() : [];
      for (const t of Array.isArray(all) ? all : []) {
        if (t && typeof t.name === "string") names.add(t.name);
      }
    } catch {
      // keep static set
    }
    return names;
  };

  pi.on("session_start", async () => {
    resetState();
    logGuard("session_start", {
      wall_budget_sec: WALL_BUDGET_SEC || null,
      max_tool_calls: MAX_TOOL_CALLS,
      max_model_turns: MAX_MODEL_TURNS,
      max_obs_chars: MAX_OBS_CHARS,
      protect_tests: PROTECT_TESTS,
      write_guard: WRITE_GUARD,
      read_before_edit: READ_BEFORE_EDIT,
      loop_threshold: LOOP_THRESHOLD,
      text_loop_guard: TEXT_LOOP_GUARD,
      repair_tool_calls: REPAIR_TOOL_CALLS,
    });
  });

  pi.on("message_start", async () => {
    state.textCheckedAt = 0;
    state.textAborted = false;
  });

  // Degenerate streamed text/reasoning repetition abort (pi-small-model-addons
  // rule observed on Qwen3.8-27B): aborts a turn that repeats a >=64-char unit.
  pi.on("message_update", async (event, ctx) => {
    if (!TEXT_LOOP_GUARD || state.textAborted) return;
    const message = event && event.message;
    if (!message || message.role !== "assistant") return;
    const text = normaliseText(streamedText(message));
    const stride = Math.max(100, Math.min(300, TEXT_MIN_PERIOD * TEXT_REPEATS));
    if (text.length < state.textCheckedAt + stride) return;
    state.textCheckedAt = text.length;
    const tail = text.length > 6000 ? text.slice(text.length - 6000) : text;
    if (tail.length < TEXT_MIN_PERIOD * TEXT_REPEATS) return;
    const unit = repeatingSuffix(tail, TEXT_REPEATS);
    if (!unit || unit.length < TEXT_MIN_PERIOD) return;
    state.textAborted = true;
    logGuard("abort_text_loop", { unit_chars: unit.length, repeats: TEXT_REPEATS });
    try {
      if (ctx && typeof ctx.abort === "function") ctx.abort();
    } catch {
      // ignore
    }
  });

  pi.on("message_end", async (event, ctx) => {
    const msg = event && event.message;
    if (!msg || msg.role !== "assistant") return;
    state.modelTurns += 1;

    if (!REPAIR_TOOL_CALLS) return;
    const content = Array.isArray(msg.content) ? msg.content : [];
    if (content.some((b) => b && b.type === "toolCall")) return;
    if (["error", "aborted", "length"].includes(msg.stopReason)) return;
    const text = content.filter((b) => b && b.type === "text").map((b) => b.text || "").join("\n");
    if (!text.trim()) return;
    const candidate = parseTextToolCall(text);
    if (!candidate) return;
    const allowed = knownTools();
    const canonical = [...allowed].find((n) => n.toLowerCase() === candidate.name.toLowerCase());
    if (!canonical) return;
    const id = `repaired_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
    state.repairedCalls += 1;
    logGuard("repair_tool_call", { tool: canonical, raw_format_chars: candidate.name.length });
    return {
      message: {
        ...msg,
        stopReason: "toolUse",
        content: [
          ...content,
          { type: "toolCall", id, name: canonical, arguments: candidate.input || {} },
        ],
      },
    };
  });

  pi.on("tool_call", async (event, ctx) => {
    const toolName = event && event.toolName;
    const input = (event && event.input) || {};
    const cwd = (ctx && ctx.cwd) || process.cwd();

    // 1) Hard budget: block new tool execution so the model can emit its final
    // summary; after a few ignored blocks terminate the loop (Pi lever).
    if (overHard()) {
      state.blocked += 1;
      state.budgetBlocked += 1;
      const reason =
        `HARNESS BUDGET EXHAUSTED (${budgetLine()}). No more tool calls are allowed. ` +
        "Do not run commands or edit files. Reply now with a short summary of changes and tests, " +
        "ending with exactly one line: VERIFICATION: PASS or VERIFICATION: FAIL.";
      logGuard("block_budget", { tool: toolName, blocked_attempt: state.budgetBlocked, budget: budgetLine() });
      return { block: true, reason, terminate: state.budgetBlocked >= 3 };
    }

    state.toolCalls += 1;

    // 2) Bash command timeout clamping + deletion tracking.
    if (toolName === "bash" && input && typeof input.command === "string") {
      for (const m of input.command.matchAll(/\brm\s+(?:-[a-zA-Z]+\s+)*([^\s;&|<>]+)/g)) {
        state.deletedFiles.add(resolveToCwd(m[1], cwd));
      }
      const rem = remainingSec();
      let limit = MAX_BASH_TIMEOUT_SEC;
      if (rem !== null) limit = Math.max(1, Math.min(limit, Math.floor(rem)));
      if (limit > 0) {
        const requested = Number(input.timeout);
        if (!Number.isFinite(requested) || requested <= 0 || requested > limit) input.timeout = limit;
      }
    }

    // 3) Existing test protection (InfiniCoder source boundary).
    if (PROTECT_TESTS && (toolName === "edit" || toolName === "write")) {
      const rawPath = toolInputPath(input);
      if (rawPath && isTestPath(rawPath, cwd)) {
        const abs = resolveToCwd(rawPath, cwd);
        if (fs.existsSync(abs)) {
          state.blocked += 1;
          const reason =
            "HARNESS TEST GUARD: modifying existing test files is forbidden. " +
            "Fix the implementation source only; hidden acceptance tests run after the session.";
          logGuard("block_test_edit", { tool: toolName, path: abs });
          return { block: true, reason };
        }
      }
    }

    // 4) Write-vs-Edit guard (little-coder / pi-small-model-addons).
    if (WRITE_GUARD && toolName === "write") {
      const rawPath = toolInputPath(input);
      if (rawPath) {
        const abs = resolveToCwd(rawPath, cwd);
        if (PROTECTED_SEGMENTS.some((seg) => abs.includes(seg))) {
          state.blocked += 1;
          logGuard("block_protected_write", { path: abs });
          return { block: true, reason: `HARNESS WRITE GUARD: "${rawPath}" is in a protected directory (.git, node_modules).` };
        }
        if (state.deletedFiles.has(abs) || fs.existsSync(abs)) {
          state.blocked += 1;
          logGuard("block_write_existing", { path: abs });
          return { block: true, reason: editRecipe(abs) };
        }
      }
    }

    // 5) Read-before-edit guard (little-coder).
    if (READ_BEFORE_EDIT && toolName === "edit") {
      const rawPath = toolInputPath(input);
      if (rawPath) {
        const abs = resolveToCwd(rawPath, cwd);
        if (fs.existsSync(abs) && !state.readFiles.has(abs)) {
          state.blocked += 1;
          logGuard("block_edit_unread", { path: abs });
          return { block: true, reason: editBeforeReadReason(abs) };
        }
      }
    }

    // 6) Repetition / cycle loop guard, cleared only by a mutating call.
    const mutating = isMutatingCall(toolName, input);
    if (mutating) {
      state.loopWindow = [];
      state.loopBlocked = 0;
      return undefined;
    }

    const incoming = hashCall(toolName, input);
    const recent = state.loopWindow;
    const repeats = recent.filter((t) => t.hash === incoming).length;
    let reason = "";
    if (repeats + 1 >= LOOP_THRESHOLD) {
      reason =
        `this is attempt ${repeats + 1} at the identical call to "${toolName}" with the same arguments, ` +
        "and nothing in the workspace has changed between those attempts";
    } else {
      const seq = recent.map((t) => t.primary);
      for (let p = 2; p <= 4; p += 1) {
        if (seq.length < 2 * p) continue;
        const tail = seq.slice(seq.length - p);
        const prior = seq.slice(seq.length - 2 * p, seq.length - p);
        if (tail.join("\0") !== prior.join("\0")) continue;
        if (incoming !== seq[seq.length - p]) continue;
        reason = `the last ${2 * p} tool calls are a repeating cycle of ${p} and this call continues it without changing the workspace`;
        break;
      }
    }
    if (!reason) {
      state.loopWindow.push({ hash: incoming, primary: incoming, blocked: false });
      if (state.loopWindow.length > LOOP_WINDOW) state.loopWindow.shift();
      return undefined;
    }

    const blocks = state.loopBlocked + 1;
    state.loopBlocked = blocks;
    state.blocked += 1;
    state.loopWindow.push({ hash: incoming, primary: incoming, blocked: true });
    if (state.loopWindow.length > LOOP_WINDOW) state.loopWindow.shift();
    if (LOOP_STOP_AFTER > 0 && blocks >= LOOP_STOP_AFTER) {
      logGuard("loop_stop", { tool: toolName, blocks });
      try {
        if (ctx && typeof ctx.abort === "function" && blocks > LOOP_STOP_AFTER) ctx.abort();
      } catch {
        // ignore
      }
      return {
        block: true,
        terminate: true,
        reason:
          `HARNESS LOOP STOP: ${reason}. Blocked ${blocks} times since the workspace last changed; ` +
          "ending the run instead of letting it spin.",
      };
    }
    logGuard("block_loop", { tool: toolName, blocks, reason });
    return {
      block: true,
      reason:
        `HARNESS LOOP GUARD: ${reason}. Repeating it will not change the result. ` +
        "Interleaving a read-only command does not re-arm it. Change your approach: inspect the last result, " +
        "fix the code, try different arguments, or finish with your summary and VERIFICATION line.",
    };
  });

  pi.on("tool_result", async (event, ctx) => {
    const toolName = event && event.toolName;
    const input = (event && event.input) || {};
    const cwd = (ctx && ctx.cwd) || process.cwd();
    const isError = Boolean(event && event.isError);

    // Read-directory redirect: turn EISDIR into the listing the model wanted.
    if (toolName === "read" && input && typeof input.path === "string") {
      const abs = resolveToCwd(input.path, cwd);
      try {
        if (fs.statSync(abs).isDirectory()) {
          let names = [];
          try {
            names = fs.readdirSync(abs, { withFileTypes: true }).map((e) => {
              let isDir = e.isDirectory();
              if (e.isSymbolicLink()) {
                try {
                  isDir = fs.statSync(path.join(abs, e.name)).isDirectory();
                } catch {
                  isDir = false;
                }
              }
              return isDir ? `${e.name}/` : e.name;
            });
          } catch (err) {
            return {
              content: [{ type: "text", text: `read failed: "${input.path}" is a directory and listing failed (${err && err.message ? err.message : err}). Use ls/bash on it instead.` }],
              isError: true,
            };
          }
          names.sort((a, b) => a.localeCompare(b));
          const limit = envInt("HARNESS_READ_DIR_LIMIT", 200);
          const shown = names.slice(0, limit);
          const more = names.length - shown.length;
          state.dirRedirects += 1;
          logGuard("read_dir_redirect", { path: abs, entries: names.length });
          return {
            content: [
              {
                type: "text",
                text:
                  `"${input.path}" is a directory, not a file, so read does not apply to it. ` +
                  "Its contents are listed below — no extra tool call is needed. Use ls for directories next time.\n\n" +
                  (shown.length ? shown.join("\n") : "(empty directory)") +
                  (more > 0 ? `\n... (${more} more entries not shown)` : ""),
              },
            ],
            isError: false,
          };
        }
      } catch {
        // missing path: leave Pi's own error untouched
      }
    }

    // Track known files for read-before-edit.
    if ((toolName === "read" || toolName === "edit" || toolName === "write") && !isError) {
      const rawPath = toolInputPath(input);
      if (rawPath) state.readFiles.add(resolveToCwd(rawPath, cwd));
    }

    if (!Array.isArray(event && event.content)) return undefined;

    let changed = false;
    const newContent = event.content.map((block) => {
      if (!block || block.type !== "text" || typeof block.text !== "string") return block;
      let text = block.text;
      let blockChanged = false;
      if (text.length > MAX_OBS_CHARS) {
        const spill = saveSpill(text, toolName, event.toolCallId);
        const extra = spill
          ? `The complete original output was saved to: ${spill}\nUse read with offset/limit (or head/tail/sed) to inspect any elided part.`
          : "Use head/tail/sed or redirect the output to a file if you need the full text.";
        text = headTail(
          text,
          MAX_OBS_CHARS,
          `The output of your last tool call was too long (${block.text.length} chars > ${MAX_OBS_CHARS}). ` +
            "Use head/tail/sed or a more selective grep/read range.",
          extra
        );
        blockChanged = true;
        state.truncatedResults += 1;
      }
      if (overSoft() && !overHard()) {
        text += `\n[harness budget] ${budgetLine()}. Converge now: finish edits, run at most one final verification, then reply with your summary and VERIFICATION line.`;
        blockChanged = true;
      }
      if (!blockChanged) return block;
      changed = true;
      return { ...block, text };
    });

    if (!changed) return undefined;
    if (!state.warnedSoft && overSoft()) {
      state.warnedSoft = true;
      logGuard("soft_budget_warning", { budget: budgetLine() });
    }
    return { content: newContent };
  });

  // Transparent old-observation trimming (mini-SWE-agent TruncateContext +
  // transparent-compact-pi principle): keep user/assistant prose verbatim,
  // trim only old oversized tool results and point back to the spill file so
  // evidence stays recoverable.
  pi.on("context", async (event) => {
    if (!event || !Array.isArray(event.messages)) return undefined;
    if (KEEP_RECENT_TOOL_RESULTS <= 0 || OLD_OBS_CHARS <= 0) return undefined;

    const toolIndices = [];
    for (let i = 0; i < event.messages.length; i += 1) {
      if (event.messages[i] && event.messages[i].role === "toolResult") toolIndices.push(i);
    }
    if (toolIndices.length <= KEEP_RECENT_TOOL_RESULTS) return undefined;

    const pruneSet = new Set(toolIndices.slice(0, toolIndices.length - KEEP_RECENT_TOOL_RESULTS));
    let changed = false;
    const messages = event.messages.map((msg, idx) => {
      if (!pruneSet.has(idx) || !Array.isArray(msg.content)) return msg;
      let msgChanged = false;
      const content = msg.content.map((block) => {
        if (!block || block.type !== "text" || typeof block.text !== "string") return block;
        if (block.text.length <= OLD_OBS_CHARS) return block;
        msgChanged = true;
        state.prunedResults += 1;
        const spill = state.spillPaths.get(msg.toolCallId);
        const head = Math.floor(OLD_OBS_CHARS * 0.65);
        const tail = Math.floor(OLD_OBS_CHARS * 0.35);
        return {
          ...block,
          text:
            block.text.slice(0, head) +
            `\n...[harness: older tool output compacted (${block.text.length} chars total; prose/edits kept verbatim)` +
            (spill ? `; full output saved at ${spill}, use read offset/limit to page it` : "; re-read or redirect output to a file if needed") +
            "]...\n" +
            block.text.slice(-tail),
        };
      });
      if (!msgChanged) return msg;
      changed = true;
      return { ...msg, content };
    });

    return changed ? { messages } : undefined;
  });
}
