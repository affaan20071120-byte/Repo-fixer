"""Tools exposed to Gemma 4, with patch-discipline guardrails."""
import difflib
import fnmatch
import json
import re
import subprocess
from pathlib import Path

from code_index import CodeIndex, SKIP_DIRS

MAX_OUT = 12_000
BLOCKED = [r"\bgit\s+push\b", r"\bgit\s+reset\s+--hard\b", r"\bgit\s+clean\b",
           r"\bgit\s+checkout\s+--\b", r"\brm\s+-rf\s+[/~]", r"\bsudo\b", r"\bmkfs\b",
           r"\bshutdown\b", r"\breboot\b", r":\(\)\s*\{"]
TEST_CMD = re.compile(r"\b(pytest|unittest|tox|nox|jest|vitest|mocha|go\s+test|cargo\s+test|"
                      r"mvn|gradle|gradlew|(npm|yarn|pnpm)\s+(run\s+)?test|make\s+test|rspec|"
                      r"phpunit|dotnet\s+test|ctest|manage\.py\s+test)\b")


def trunc(s: str, n: int = MAX_OUT) -> str:
    if len(s) <= n:
        return s
    half = n // 2
    return s[:half] + f"\n\n... [{len(s) - n} chars truncated] ...\n\n" + s[-half:]


class RepoTools:
    def __init__(self, root: str, client=None, use_embeddings=False, cmd_timeout=600):
        self.root = Path(root).expanduser().resolve()
        if not self.root.is_dir():
            raise ValueError(f"Repository not found: {self.root}")
        self.cmd_timeout = cmd_timeout
        self.originals: dict[str, str | None] = {}   # path -> original content (None = new file)
        self.edits_since_test = False
        self.tests_run = 0
        self.submitted = None
        print("[index] Building code index...")
        self.index = CodeIndex(self.root)
        self.index.build()
        print(f"[index] {len(self.index.symbols)} symbols indexed.")
        if use_embeddings and client:
            self.index.enable_embeddings(client)

    # ---------- helpers ----------
    def _safe(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        if p != self.root and self.root not in p.parents:
            raise ValueError(f"Path escapes repository: {rel}")
        return p

    def _remember(self, p: Path):
        rel = str(p.relative_to(self.root))
        if rel not in self.originals:
            self.originals[rel] = p.read_text(encoding="utf-8") if p.exists() else None
        self.edits_since_test = True

    def dispatch(self, name: str, args: dict) -> str:
        fn = getattr(self, name, None)
        if fn is None or name.startswith("_") or name == "dispatch":
            return f"ERROR: unknown tool '{name}'"
        try:
            return trunc(str(fn(**args)))
        except TypeError as e:
            return f"ERROR: bad arguments for {name}: {e}"
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e}"

    # ---------- exploration ----------
    def list_files(self, path: str = ".", max_depth: int = 2) -> str:
        base = self._safe(path)
        lines = []

        def walk(d: Path, depth: int):
            if depth > max_depth or len(lines) > 400:
                return
            for c in sorted(d.iterdir(), key=lambda x: (x.is_file(), x.name)):
                if c.name in SKIP_DIRS or (c.name.startswith(".") and c.name not in {".github"}):
                    continue
                lines.append("  " * depth + c.name + ("/" if c.is_dir() else ""))
                if c.is_dir():
                    walk(c, depth + 1)

        walk(base, 0)
        return "\n".join(lines) or "(empty)"

    def read_file(self, path: str, start_line: int = 1, end_line: int | None = None) -> str:
        p = self._safe(path)
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        start = max(1, int(start_line))
        end = min(len(lines), int(end_line) if end_line else start + 299, start + 399)
        body = "\n".join(f"{i:>5} | {lines[i - 1]}" for i in range(start, end + 1))
        more = f"\n... ({len(lines) - end} more lines)" if end < len(lines) else ""
        return f"{path} (lines {start}-{end} of {len(lines)})\n{body}{more}"

    def search_code(self, pattern: str, path: str = ".", file_glob: str | None = None,
                    max_results: int = 50) -> str:
        rx = re.compile(pattern)
        base = self._safe(path)
        hits = []
        for f in base.rglob("*"):
            rel_parts = f.relative_to(self.root).parts
            if any(p in SKIP_DIRS for p in rel_parts) or not f.is_file():
                continue
            if file_glob and not fnmatch.fnmatch(f.name, file_glob):
                continue
            try:
                if f.stat().st_size > 1_000_000:
                    continue
                for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                    if rx.search(line):
                        hits.append(f"{f.relative_to(self.root)}:{i}: {line.strip()[:200]}")
                        if len(hits) >= max_results:
                            return "\n".join(hits) + "\n... (more results truncated)"
            except (UnicodeDecodeError, OSError):
                continue
        return "\n".join(hits) or "No matches."

    def search_similar_code(self, query: str, top_k: int = 8) -> str:
        res = self.index.search(query, int(top_k))
        if not res:
            return "No semantically similar code found."
        out = [f"[{score:.3f}] {s.id} ({s.kind}) {s.loc()}\n    " +
               "\n    ".join(s.text.splitlines()[:4]) for s, score in res]
        note = "\n(Index reflects the repository before your edits.)" if self.originals else ""
        return "\n".join(out) + note

    def get_code_neighbors(self, symbol: str) -> str:
        r = self.index.neighbors(symbol)
        return json.dumps(r, indent=2) if r else f"Symbol not found: {symbol}. Try search_similar_code."

    def get_code_subgraph(self, symbols: list, depth: int = 1) -> str:
        return json.dumps(self.index.subgraph(list(symbols), min(int(depth), 3)), indent=2)

    # ---------- editing ----------
    def replace_in_file(self, path: str, old_str: str, new_str: str) -> str:
        p = self._safe(path)
        content = p.read_text(encoding="utf-8")
        count = content.count(old_str)
        if count == 0:
            return "ERROR: old_str not found. Re-read the file and copy the exact text (whitespace matters)."
        if count > 1:
            return f"ERROR: old_str matches {count} locations. Include more surrounding context."
        self._remember(p)
        p.write_text(content.replace(old_str, new_str, 1), encoding="utf-8")
        return f"Edited {path}. Remember to run relevant tests."

    def create_file(self, path: str, content: str) -> str:
        p = self._safe(path)
        if p.exists():
            return "ERROR: file exists. Use replace_in_file for targeted edits."
        self._remember(p)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"Created {path}."

    # ---------- execution ----------
    def run_command(self, command: str, timeout: int | None = None) -> str:
        for pat in BLOCKED:
            if re.search(pat, command):
                return f"ERROR: command blocked by safety policy ({pat})."
        try:
            r = subprocess.run(command, shell=True, cwd=self.root, capture_output=True, text=True,
                               timeout=int(timeout or self.cmd_timeout))
        except subprocess.TimeoutExpired:
            return "ERROR: command timed out. Run a narrower test selection."
        if TEST_CMD.search(command):
            self.tests_run += 1
            self.edits_since_test = False
        return f"$ {command}\n[exit code {r.returncode}]\n--- stdout ---\n{r.stdout}\n--- stderr ---\n{r.stderr}"

    # ---------- patch ----------
    def git_diff(self) -> str:
        if not self.originals:
            return "No changes made yet."
        chunks = []
        for rel, before in sorted(self.originals.items()):
            p = self.root / rel
            after = p.read_text(encoding="utf-8") if p.exists() else ""
            chunks.extend(difflib.unified_diff(
                (before or "").splitlines(keepends=True), after.splitlines(keepends=True),
                fromfile="/dev/null" if before is None else f"a/{rel}", tofile=f"b/{rel}"))
        return "".join(chunks) or "No effective changes (edits were reverted)."

    def submit_patch(self, summary: str, root_cause: str, validation: str) -> str:
        diff = self.git_diff()
        if not self.originals or diff.startswith("No"):
            return "ERROR: nothing to submit - no effective changes."
        if self.edits_since_test:
            return "ERROR: code changed since the last test run. Run the relevant tests before submitting."
        if self.tests_run == 0:
            return "ERROR: no tests have been run. Validate the fix before submitting."
        self.submitted = {"summary": summary, "root_cause": root_cause,
                          "validation": validation, "files": sorted(self.originals), "patch": diff}
        return "Patch submitted."


def _obj(props: dict, required: list) -> dict:
    return {"type": "object", "properties": props, "required": required}


S = {"type": "string"}
I = {"type": "integer"}

TOOL_DECLARATIONS = [
    {"name": "list_files", "description": "List repository directory tree (skips vendored/build dirs).",
     "parameters": _obj({"path": S, "max_depth": I}, [])},
    {"name": "read_file", "description": "Read a file with line numbers. Use focused line ranges (max 400 lines).",
     "parameters": _obj({"path": S, "start_line": I, "end_line": I}, ["path"])},
    {"name": "search_code", "description": "Regex search over repository files. Returns file:line: text.",
     "parameters": _obj({"pattern": S, "path": S, "file_glob": {"type": "string", "description": "e.g. '*.py'"},
                         "max_results": I}, ["pattern"])},
    {"name": "search_similar_code", "description": "Semantic search for functions/classes related to a natural-language description or code snippet.",
     "parameters": _obj({"query": S, "top_k": I}, ["query"])},
    {"name": "get_code_neighbors", "description": "Callers, callees, parent class and sibling symbols for a symbol. Accepts 'name', 'Class.method', or 'path::qualname'.",
     "parameters": _obj({"symbol": S}, ["symbol"])},
    {"name": "get_code_subgraph", "description": "Call/inheritance subgraph around several symbols to understand interacting components.",
     "parameters": _obj({"symbols": {"type": "array", "items": S}, "depth": I}, ["symbols"])},
    {"name": "replace_in_file", "description": "Replace one exact, unique occurrence of old_str with new_str. Primary editing tool.",
     "parameters": _obj({"path": S, "old_str": S, "new_str": S}, ["path", "old_str", "new_str"])},
    {"name": "create_file", "description": "Create a NEW file (e.g. a regression test). Fails if the file exists.",
     "parameters": _obj({"path": S, "content": S}, ["path", "content"])},
    {"name": "run_command", "description": "Run a shell command in the repo root (tests, reproduction scripts, build). Returns exit code and output.",
     "parameters": _obj({"command": S, "timeout": I}, ["command"])},
    {"name": "git_diff", "description": "Show the unified diff of all changes made so far.",
     "parameters": _obj({}, [])},
    {"name": "submit_patch", "description": "Submit the final patch. Only after tests pass post-edit.",
     "parameters": _obj({"summary": S, "root_cause": S, "validation": {"type": "string", "description": "Which tests were run and their results"}},
                        ["summary", "root_cause", "validation"])},
]