"""Lightweight code intelligence: symbol extraction, semantic search, and call graph."""
import ast
import math
import re
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "env", "__pycache__", "dist", "build",
             ".tox", ".nox", ".mypy_cache", ".pytest_cache", "target", ".idea", ".vscode",
             ".next", "coverage", "site-packages"}
CODE_EXTS = {".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".scss", ".sass", ".vue", ".svelte", ".go", ".java", ".rb", ".rs", ".php",
             ".c", ".h", ".cpp", ".hpp", ".cc", ".cs", ".kt", ".swift", ".scala", ".xml", ".json"}
MAX_FILE_BYTES = 500_000

GENERIC_DEF = re.compile(
    r"^[ \t]*(?:export\s+)?(?:default\s+)?(?:(?:public|private|protected|static|async|final|"
    r"abstract|override|pub(?:\(crate\))?)\s+)*"
    r"(?:def|function|func|fn|class|interface|struct|impl|trait|enum)\s+"
    r"(?:\([^)]*\)\s*)?([A-Za-z_]\w*)", re.M)
CALL_RE = re.compile(r"\b([A-Za-z_]\w*)\s*\(")
NOT_CALLS = {"if", "for", "while", "switch", "catch", "return", "function", "func", "def",
             "sizeof", "typeof", "new", "super", "elif", "and", "or", "not", "in", "with"}
STOP = {"self", "the", "to", "of", "and", "is", "in", "it", "if", "for", "return", "none",
        "true", "false", "def", "class", "import", "from", "var", "let", "const", "this",
        "null", "nil", "function", "func", "fn", "pub", "public", "private", "static"}
AMBIGUOUS_FANOUT = 8  # skip name-based edges if a name has too many definitions


@dataclass
class Symbol:
    id: str
    name: str
    qualname: str
    kind: str
    path: str
    start: int
    end: int
    text: str
    calls: set = field(default_factory=set)

    def loc(self) -> str:
        return f"{self.path}:{self.start}-{self.end}"


def tokenize(text: str) -> list[str]:
    toks = []
    for word in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text):
        for part in word.split("_"):
            for t in re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+", part):
                t = t.lower()
                if len(t) > 1 and t not in STOP:
                    toks.append(t)
    return toks


class CodeIndex:
    def __init__(self, root: Path):
        self.root = root
        self.symbols: list[Symbol] = []
        self.by_id: dict[str, Symbol] = {}
        self.by_name: dict[str, list[Symbol]] = defaultdict(list)
        self.callers: dict[str, set] = defaultdict(set)
        self.idf: dict[str, float] = {}
        self.vecs: list[dict] = []
        self.emb: list[list[float]] | None = None
        self.embed_client = None
        self.embed_model = None

    # ---------- building ----------
    def iter_code_files(self):
        for p in self.root.rglob("*"):
            if any(part in SKIP_DIRS for part in p.relative_to(self.root).parts):
                continue
            if p.is_file() and p.suffix in CODE_EXTS and p.stat().st_size < MAX_FILE_BYTES:
                yield p

    def build(self):
        for f in self.iter_code_files():
            rel = str(f.relative_to(self.root))
            try:
                src = f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            syms = self._python_symbols(rel, src) if f.suffix == ".py" else None
            if syms is None:
                syms = self._generic_symbols(rel, src)
            self.symbols.extend(syms)

        for s in self.symbols:
            self.by_id[s.id] = s
            self.by_name[s.name].append(s)
        for s in self.symbols:
            for callee in self._callees(s):
                self.callers[callee.id].add(s.id)
        self._build_tfidf()

    def _python_symbols(self, rel, src):
        try:
            tree = ast.parse(src)
        except SyntaxError:
            return None
        lines = src.splitlines()
        out = []

        def visit(node, prefix, parent_kind):
            for child in ast.iter_child_nodes(node):
                if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    continue
                is_class = isinstance(child, ast.ClassDef)
                qual = f"{prefix}.{child.name}" if prefix else child.name
                kind = "class" if is_class else ("method" if parent_kind == "class" else "function")
                start = min([child.lineno] + [d.lineno for d in child.decorator_list])
                end = child.end_lineno or child.lineno
                calls = set()
                for n in ast.walk(child):
                    if isinstance(n, ast.Call):
                        if isinstance(n.func, ast.Name):
                            calls.add(n.func.id)
                        elif isinstance(n.func, ast.Attribute):
                            calls.add(n.func.attr)
                if is_class:  # inheritance edges
                    for b in child.bases:
                        if isinstance(b, ast.Name):
                            calls.add(b.id)
                        elif isinstance(b, ast.Attribute):
                            calls.add(b.attr)
                calls.discard(child.name)
                out.append(Symbol(f"{rel}::{qual}", child.name, qual, kind, rel, start, end,
                                  "\n".join(lines[start - 1:end]), calls))
                visit(child, qual, "class" if is_class else "function")

        visit(tree, "", "module")
        return out

    def _generic_symbols(self, rel, src):
        lines = src.splitlines()
        matches = [(src.count("\n", 0, m.start()) + 1, m.group(1)) for m in GENERIC_DEF.finditer(src)]
        out = []
        for i, (line, name) in enumerate(matches):
            end = matches[i + 1][0] - 1 if i + 1 < len(matches) else len(lines)
            text = "\n".join(lines[line - 1:end])
            calls = {c for c in CALL_RE.findall(text) if c not in NOT_CALLS and c != name}
            kind = "class" if re.search(r"\b(class|struct|interface|trait|enum|impl)\b",
                                        lines[line - 1]) else "function"
            out.append(Symbol(f"{rel}::{name}@{line}", name, name, kind, rel, line, end, text, calls))
        return out

    # ---------- semantic search ----------
    def _doc_tokens(self, s: Symbol):
        return tokenize(s.qualname) * 3 + tokenize(s.path) + tokenize(s.text[:6000])

    def _vec(self, tokens):
        tf = Counter(tokens)
        v = {t: (1 + math.log(c)) * self.idf.get(t, 0.0) for t, c in tf.items()}
        n = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / n for t, x in v.items()}

    def _build_tfidf(self):
        docs = [self._doc_tokens(s) for s in self.symbols]
        df = Counter(t for d in docs for t in set(d))
        N = max(len(docs), 1)
        self.idf = {t: math.log((N + 1) / (c + 1)) + 1 for t, c in df.items()}
        self.vecs = [self._vec(d) for d in docs]

    def enable_embeddings(self, client, model="gemini-embedding-001", max_symbols=3000):
        """Optional: dense embeddings via Gemini API for better semantic recall."""
        if len(self.symbols) > max_symbols:
            print(f"[index] {len(self.symbols)} symbols > {max_symbols}; using TF-IDF only.")
            return
        texts = [f"{s.kind} {s.qualname} in {s.path}\n{s.text[:2000]}" for s in self.symbols]
        vecs = []
        try:
            for i in range(0, len(texts), 100):
                r = client.models.embed_content(model=model, contents=texts[i:i + 100])
                vecs.extend(e.values for e in r.embeddings)
            self.emb = [self._norm(v) for v in vecs]
            self.embed_client, self.embed_model = client, model
            print(f"[index] Embedded {len(vecs)} symbols.")
        except Exception as e:
            print(f"[index] Embeddings unavailable ({e}); falling back to TF-IDF.")
            self.emb = None

    @staticmethod
    def _norm(v):
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def search(self, query: str, top_k: int = 8):
        q = self._vec(tokenize(query))
        scores = [sum(w * v.get(t, 0.0) for t, w in q.items()) for v in self.vecs]
        if self.emb:
            try:
                r = self.embed_client.models.embed_content(model=self.embed_model, contents=[query])
                qe = self._norm(r.embeddings[0].values)
                scores = [0.3 * s + 0.7 * sum(a * b for a, b in zip(qe, e))
                          for s, e in zip(scores, self.emb)]
            except Exception:
                pass
        ranked = sorted(range(len(self.symbols)), key=lambda i: scores[i], reverse=True)
        return [(self.symbols[i], scores[i]) for i in ranked[:top_k] if scores[i] > 0]

    # ---------- graph ----------
    def resolve(self, ref: str) -> list[Symbol]:
        if ref in self.by_id:
            return [self.by_id[ref]]
        if "::" in ref:
            path, qual = ref.split("::", 1)
            return [s for s in self.symbols if s.path == path and s.qualname == qual]
        return ([s for s in self.symbols if s.qualname == ref]
                or [s for s in self.symbols if s.qualname.endswith("." + ref) or s.name == ref])

    def _callees(self, s: Symbol):
        out = []
        for name in s.calls:
            targets = self.by_name.get(name, [])
            if 0 < len(targets) <= AMBIGUOUS_FANOUT:
                out.extend(t for t in targets if t.id != s.id)
        return out

    def neighbors(self, ref: str, limit: int = 15):
        matches = self.resolve(ref)
        if not matches:
            return None
        result = []
        for s in matches[:3]:
            parent = s.qualname.rsplit(".", 1)[0] if "." in s.qualname else None
            result.append({
                "symbol": s.id, "kind": s.kind, "location": s.loc(),
                "parent": parent,
                "callers": [f"{self.by_id[c].id} ({self.by_id[c].loc()})"
                            for c in sorted(self.callers.get(s.id, ()))][:limit],
                "callees": [f"{t.id} ({t.loc()})" for t in self._callees(s)][:limit],
                "unresolved_calls": sorted(n for n in s.calls if n not in self.by_name)[:limit],
                "same_file_symbols": [x.qualname for x in self.symbols
                                      if x.path == s.path and x.id != s.id][:limit],
            })
        return result

    def subgraph(self, refs: list[str], depth: int = 1, max_nodes: int = 40):
        seeds = [s for r in refs for s in self.resolve(r)[:3]]
        seen = {s.id for s in seeds}
        edges = set()
        queue = deque((s, 0) for s in seeds)
        while queue and len(seen) < max_nodes:
            s, d = queue.popleft()
            if d >= depth:
                continue
            nbrs = [(s.id, t.id) for t in self._callees(s)] + \
                   [(c, s.id) for c in self.callers.get(s.id, ())]
            for a, b in nbrs:
                edges.add((a, b))
                other = b if a == s.id else a
                if other not in seen and len(seen) < max_nodes:
                    seen.add(other)
                    queue.append((self.by_id[other], d + 1))
        return {
            "nodes": [f"{i} [{self.by_id[i].kind}] {self.by_id[i].loc()}" for i in sorted(seen)],
            "edges": [f"{a} -> {b}" for a, b in sorted(edges) if a in seen and b in seen],
            "note": "Edges are name-based call/inheritance links (heuristic); verify by reading code.",
        }
