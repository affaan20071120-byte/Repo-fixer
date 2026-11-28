#!/usr/bin/env python3
"""
RepoFixer v26 - describe what you want in any language. Whatever you ask for starts from scratch:
the old code in the file is removed and replaced by the complete new program (a backup is kept on Apply).
The only exception is fix, debug, error or not working: then the working code stays and only the broken
lines change. You can also pick the mode yourself in the menu:
  replace - removes the old code and writes the complete new program (the default for everything)
  fix     - fix, debug, error, not working: working code stays, only the broken lines change
  project - a new file, website, app or several files: new files are created, selected files stay unchanged
  explain - a question, chosen in the menu only: nothing is changed
Speed: Fastest, Balanced or Best quality in the menu. A progress panel shows each step and tells you
when the code is ready.
Clean up removes waste lines (code that does nothing for the program) and lists each one.
Run: python repofixer.py
Clear the hidden memory: python repofixer.py --forget
List the Gemini models your key can use: python repofixer.py --models
"""
import ast
import difflib
import getpass
import hashlib
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Timer

VERSION = "v26"
MODEL = "auto"               # "auto" = the strongest model your key can use. Or type one, e.g. "gemini-2.5-pro"
PORT = 8080
MAX_INPUT_CHARS = 400_000
MAX_FILE_BYTES = 200_000
MAX_ROUNDS = 2               # one first answer and at most one repair round: keeps the wait short
TIME_BUDGET = 600
TEST_TIMEOUT = 180
PROGRAM_SECONDS = 10
COPY_LIMIT = 30_000_000
MAX_COPY_FILE = 5_000_000
LINK_TIMEOUT = 4             # seconds to wait for each link check
STREAM_TIMEOUT = 300         # seconds to wait for Gemini before giving up
MAX_SHOTS = 4
MAX_SHOT_CHARS = 8_000_000
SHOT_TYPES = ("image/png", "image/jpeg", "image/webp")
BACKUP_DIR_NAME = ".repofixer_backup"
IMAGES_DIR_NAME = "images"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "RepoFixer/26.0 (local tool)"
IMAGE_TYPES = ("image/jpeg", "image/png", "image/gif", "image/webp")
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp"}
HIDDEN_DIR = os.path.join(os.path.expanduser("~"), ".repofixer")
MEMORY_FILE = os.path.join(HIDDEN_DIR, "memory.json")
MEMORY_LIMIT = 20
MEMORY_SHOWN = 10

# Speed. "thinking" is how many tokens Gemini may spend thinking before it answers (-1 = as long as it
# needs, 0 = not at all). Smaller numbers answer sooner. "prefer" sets the model order: "fast" tries
# Flash models first. Change these numbers to tune the speed.
SPEED_PROFILES = {
    "fast": {"thinking": 0, "prefer": "fast"},
    "balanced": {"thinking": 2048, "prefer": "auto"},
    "best": {"thinking": -1, "prefer": "auto"},
}
DEFAULT_SPEED = "balanced"

INTENTS = ("replace", "fix", "project", "explain")
INTENT_LABELS = {
    "replace": "Replace: old code removed, new program written",
    "fix": "Fix: working code kept, broken lines repaired",
    "project": "New file or project: selected files unchanged",
    "explain": "Question only: no changes made",
}
INTENT_NOTES = {
    "replace": "The old code in the file is removed and replaced by the new program. A backup of the old file is kept when you click Apply.",
    "fix": "Working code is kept. Only the broken lines change. Nothing that works is deleted.",
    "project": "New files are created in the same folder. Your selected files stay the same unless the project needs them.",
    "explain": "Your code is not changed. The answer is in the summary and steps.",
}
INTENT_MEANING = {
    "replace": ("the old program in the target file is discarded. Return the COMPLETE new program in rewrites for "
                "the target file. No old line stays unless the new program needs it."),
    "fix": ("keep every working line, function and class. Change only the broken lines, with edits. Use rewrites "
            "only when small edits cannot repair the file, and then keep all working code."),
    "project": ("create the new files in creates (section N). Leave the selected files unchanged "
                "unless the project needs them."),
    "explain": ("make NO changes at all. Return empty edits, rewrites and creates. Answer the question "
                "in summary and steps."),
}

SUPPORTED_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".htm", ".css", ".scss",
    ".java", ".go", ".rb", ".php", ".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".cs",
    ".rs", ".kt", ".swift", ".sh", ".pl", ".lua", ".ps1", ".bat", ".json", ".yml", ".yaml",
    ".toml", ".ini", ".cfg", ".md", ".txt", ".sql", ".xml", ".vue", ".svelte",
}
SPECIAL_NAMES = {"Dockerfile", "Makefile", "requirements.txt", "package.json"}
SKIP_DIRS = {"node_modules", "__pycache__", "venv", "env", "dist", "build",
             "target", "bin", "obj", "coverage"}

COMMENT_SYNTAX = {
    ".py": ("# ", None, None), ".rb": ("# ", None, None), ".sh": ("# ", None, None),
    ".pl": ("# ", None, None), ".yml": ("# ", None, None), ".yaml": ("# ", None, None),
    ".toml": ("# ", None, None), ".ini": ("; ", None, None), ".cfg": ("# ", None, None),
    ".ps1": ("# ", None, None), ".bat": ("REM ", None, None), ".lua": ("-- ", None, None),
    ".sql": ("-- ", None, None), ".js": ("// ", None, None), ".jsx": ("// ", None, None),
    ".ts": ("// ", None, None), ".tsx": ("// ", None, None), ".java": ("// ", None, None),
    ".go": ("// ", None, None), ".php": ("// ", None, None), ".c": ("// ", None, None),
    ".h": ("// ", None, None), ".cpp": ("// ", None, None), ".cc": ("// ", None, None),
    ".cxx": ("// ", None, None), ".hpp": ("// ", None, None), ".cs": ("// ", None, None),
    ".rs": ("// ", None, None), ".kt": ("// ", None, None), ".swift": ("// ", None, None),
    ".css": (None, "/* ", " */"), ".scss": ("// ", None, None),
    ".html": (None, "<!-- ", " -->"), ".htm": (None, "<!-- ", " -->"),
    ".xml": (None, "<!-- ", " -->"), ".vue": (None, "<!-- ", " -->"),
    ".svelte": (None, "<!-- ", " -->"), ".md": (None, "<!-- ", " -->"),
    ".txt": (None, None, None), ".json": (None, None, None),
}

CATEGORY = {
    "code": {".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rb", ".php", ".c", ".h", ".cpp",
             ".cc", ".cxx", ".hpp", ".cs", ".rs", ".kt", ".swift", ".pl", ".lua"},
    "markup": {".html", ".htm", ".xml", ".vue", ".svelte"},
    "style": {".css", ".scss"},
    "config": {".json", ".yml", ".yaml", ".toml", ".ini", ".cfg"},
    "sql": {".sql"},
    "shell": {".sh", ".ps1", ".bat"},
    "text": {".md", ".txt"},
}

COMPILERS = {
    ".c": ["gcc", "-fsyntax-only", "-x", "c"],
    ".h": ["gcc", "-fsyntax-only", "-x", "c"],
    ".cpp": ["g++", "-fsyntax-only", "-x", "c++"],
    ".cc": ["g++", "-fsyntax-only", "-x", "c++"],
    ".cxx": ["g++", "-fsyntax-only", "-x", "c++"],
    ".hpp": ["g++", "-fsyntax-only", "-x", "c++"],
    ".java": ["javac", "-d"],
    ".js": ["node", "--check"],
    ".go": ["gofmt", "-e"],
    ".php": ["php", "-l"],
    ".rb": ["ruby", "-c"],
    ".sh": ["bash", "-n"],
    ".pl": ["perl", "-c"],
    ".lua": ["luac", "-p"],
}

HINTS = {
    "gcc": "install MinGW-w64 (Windows) or build-essential (Linux)",
    "g++": "install MinGW-w64 (Windows) or build-essential (Linux)",
    "javac": "install a JDK, such as Eclipse Temurin",
    "node": "install Node.js from nodejs.org",
    "go": "install Go from go.dev",
    "gofmt": "installed together with Go",
    "php": "install PHP from php.net",
    "ruby": "install Ruby (rubyinstaller.org on Windows)",
    "bash": "install Git for Windows (includes bash) or use WSL",
    "perl": "install Strawberry Perl (Windows) or perl (Linux)",
    "luac": "install Lua from lua.org",
    "cargo": "install Rust from rustup.rs",
    "mvn": "install Apache Maven",
    "gradle": "install Gradle, or include a gradlew wrapper in the project",
    "dotnet": "install the .NET SDK from dot.net",
    "python": "install Python from python.org",
    "docker": "install Docker Desktop (needed only for the Docker option)",
}

PY_PIP_NAMES = {"cv2": "opencv-python", "PIL": "pillow", "sklearn": "scikit-learn", "yaml": "pyyaml",
                "bs4": "beautifulsoup4", "dotenv": "python-dotenv", "Crypto": "pycryptodome",
                "serial": "pyserial", "jwt": "pyjwt", "dateutil": "python-dateutil"}
NODE_BUILTINS = {"fs", "path", "http", "https", "os", "url", "util", "events", "stream", "crypto",
                 "child_process", "net", "tls", "zlib", "readline", "buffer", "querystring", "assert"}
GO_STDLIB_HINT = re.compile(r"^(fmt|os|io|net|http|strings|strconv|time|math|sort|errors|context|sync|encoding|"
                            r"bufio|bytes|regexp|path|flag|log|testing|reflect|unicode|runtime|crypto)(/|$)")
RUBY_STDLIB = {"json", "net/http", "uri", "set", "time", "date", "fileutils", "open3", "optparse", "logger",
               "erb", "yaml", "csv", "securerandom", "digest", "base64", "socket", "timeout", "tempfile",
               "pathname", "English", "benchmark", "stringio", "forwardable", "singleton", "observer"}
PHP_NAMESPACE_STD = ("App\\", "Illuminate\\")
C_LIKE_EXTS = {".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".java", ".cs", ".go", ".rs", ".kt",
               ".swift", ".php", ".js", ".jsx", ".ts", ".tsx"}

TOKEN_RE = re.compile(r"\{\{FIND_IMAGE:\s*(.+?)\s*\}\}")
PLACEHOLDER_RE = re.compile(r"YOUR_[A-Z0-9_]+|placeholder\.com|example\.com/[^\s\"']*image", re.IGNORECASE)
BAD_LINK_RE = re.compile(r"google\.[a-z.]+/(search|imgres)|bing\.com/search|duckduckgo\.com/\?q=", re.IGNORECASE)
LINK_RE = re.compile(r"""(?:href|src)\s*=\s*["'](https?://[^"'\s>]+)["']""", re.IGNORECASE)
INSTRUCTION_WORDS = re.compile(
    r"\b(make|add|change|remove|delete|fix|use|put|set|create|replace|update|show|hide|"
    r"move|rename|todo|fixme|should|must|need to)\b", re.IGNORECASE)
NEW_FILE_RE = re.compile(
    r"\b(new file|separate file|create (a |the )?(new )?file|make (a |the )?(new )?file|"
    r"generate (a |the )?(new )?file)\b", re.IGNORECASE)
HIGH_LEVEL_RE = re.compile(
    r"\b(advanced|high[- ]level|complicated|complex|production|robust|professional|"
    r"object[- ]oriented|oop)\b", re.IGNORECASE)
SIMPLE_HINT_RE = re.compile(
    r"\b(simple|simply|basic|beginner|easy|school|no functions?|without functions?|no def|without def)\b",
    re.IGNORECASE)
ADVANCED_RE = re.compile(
    r"\b(functions?|def|methods?|classes|class|api|endpoints?|database|sql|validate|validation|secure|"
    r"security|library|module|try|except|exception|error handling|handle errors?|handle exceptions?|"
    r"logging|unit tests?|decorators?|async|threads?|framework|flask|django|react|server|web app|"
    r"refactor|architecture)\b", re.IGNORECASE)

# The only words that keep the working code. Anything else starts from scratch.
FIX_RE = re.compile(
    r"\b(fix|fixes|fixed|fixing|fx|debug|debugs|debugged|debugging|dbug|debgu|"
    r"errors?|erorr|eror|errr|bugs?|broken|crash|crashes|crashing|traceback|repair|repairs|"
    r"nothing happens|not\s+(?:working|wrking|workin|work)|"
    r"(?:doe?s|do)\s?(?:n'?t|not)\s+(?:work|run)|won'?t\s+(?:work|run))\b",
    re.IGNORECASE)
# Website, app and several-file words create new files, but only when several files are selected
# and the request does not name one of them.
PROJECT_RE = re.compile(
    r"\b(project|websites?|web ?apps?|several files|multiple files|many files|full app|complete app|whole app)\b",
    re.IGNORECASE)
DEF_NAME_RE = re.compile(
    r"(?m)^[ \t]*(?:async[ \t]+)?(?:def|function|func|fn|class|struct|interface)[ \t]+([A-Za-z_][A-Za-z0-9_]*)")

FILE_MENTION_RE = re.compile(r"(?<![\w/\\])([\w\-]+)\s*\.\s*([a-zA-Z]{1,5})\b")

FAIL_PATTERNS = {
    "pytest": [r"(?m)^(?:FAILED|ERROR) (\S+)"],
    "npm": [r"(?m)^\s*(?:✕|×)\s+(.+?)(?:\s+\(\d+\s*ms\))?\s*$", r"(?m)^FAIL (\S+)"],
    "go": [r"--- FAIL: (\S+)", r"(?m)^FAIL\s+(\S+)"],
    "cargo": [r"test (\S+) \.\.\. FAILED"],
    "maven": [r"(?m)^\[ERROR\]\s+(\w+\([\w.$]+\))"],
    "gradle": [r"(?m)^(\S+ > .+?) FAILED$"],
    "dotnet": [r"(?m)^\s*Failed (\S+)"],
}

PENDING = {}
PENDING_LOCK = threading.Lock()
JOBS = {}
JOBS_LOCK = threading.Lock()
MEMORY_LOCK = threading.Lock()
DIALOG_LOCK = threading.Lock()
IMAGE_CACHE = {}
CACHE_LOCK = threading.Lock()
CHECK_CACHE = {}
CALLS = {"n": 0, "model": ""}
_PYTEST_OK = None


# ---------------------------------------------------------------- hidden conversation memory

def load_memory():
    with MEMORY_LOCK:
        try:
            with open(MEMORY_FILE, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []


def save_memory(entries):
    with MEMORY_LOCK:
        os.makedirs(HIDDEN_DIR, exist_ok=True)
        if os.name == "nt":
            subprocess.run(["attrib", "+h", HIDDEN_DIR], capture_output=True)
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(entries[-MEMORY_LIMIT:], f, ensure_ascii=False, indent=1)


def forget_memory():
    with MEMORY_LOCK:
        try:
            os.remove(MEMORY_FILE)
        except FileNotFoundError:
            pass


def memory_block():
    entries = load_memory()[-MEMORY_SHOWN:]
    if not entries:
        return ""
    lines = ["EARLIER REQUESTS IN THIS CONVERSATION (background only. Use them only to understand references "
             "such as 'change it', 'also', 'the same', 'that one', 'add a loop'. Do not redo them):"]
    for e in entries:
        lines.append(f"- asked: {e.get('request', '')} | meaning: {e.get('meaning', '')} | "
                     f"files: {e.get('files', '')} | result: {e.get('summary', '')}")
    return "\n".join(lines)


def remember_request(user_text, understood, file_names, summary):
    entries = load_memory()
    entries.append({
        "time": datetime.now().isoformat(timespec="seconds"),
        "request": short(user_text, 300),
        "meaning": short("; ".join(u.get("meaning", "") for u in understood if isinstance(u, dict)), 300),
        "files": ", ".join(file_names)[:200] or "none",
        "summary": short(summary, 200),
    })
    save_memory(entries)


# ---------------------------------------------------------------- code level

def effective_level(choice, user_text):
    """Explicit choices win. In Auto, high-level words give Advanced, basic words give Simple."""
    if choice in ("simple", "advanced"):
        return choice
    text = user_text or ""
    if HIGH_LEVEL_RE.search(text):
        return "advanced"
    if SIMPLE_HINT_RE.search(text):
        return "simple"
    if ADVANCED_RE.search(text):
        return "advanced"
    return "simple"


def style_violations(path, text, before, level):
    """In Simple mode, report NEW functions, classes and error-handling blocks. Existing code is ignored."""
    if level != "simple":
        return []
    ext = ext_of(path)
    before = before or ""
    before_lines = {l.strip() for l in before.split("\n") if l.strip()}
    found = []

    if ext == ".py":
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return []
        try:
            old_names = {n.name for n in ast.walk(ast.parse(before))
                         if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
        except SyntaxError:
            old_names = set()
        lines = text.split("\n")
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name not in old_names:
                found.append(f"adds a function '{node.name}' (line {node.lineno})")
            elif isinstance(node, ast.ClassDef) and node.name not in old_names:
                found.append(f"adds a class '{node.name}' (line {node.lineno})")
            elif isinstance(node, ast.Try):
                if lines[node.lineno - 1].strip() not in before_lines:
                    found.append(f"adds try/except (line {node.lineno})")
        return found

    patterns = [
        (r"\b(def|function|func|fn|sub)\s+\w+", "adds a function"),
        (r"\bclass\s+\w+", "adds a class"),
        (r"\b(try|catch|except|rescue)\b", "adds error-handling blocks"),
    ]
    if ext in (".js", ".jsx", ".ts", ".tsx"):
        patterns.append((r"=>", "adds an arrow function"))
    method = re.compile(r"^\s*(?:[\w<>\[\]\*&:]+\s+)+\w+\s*\([^;]*\)\s*\{?\s*$")
    keywords = {"if", "else", "for", "while", "switch", "return", "catch", "new", "do"}

    for i, line in enumerate(text.split("\n"), 1):
        s = line.strip()
        if not s or s in before_lines or s.startswith(("#", "//", "/*", "*", "<!--")):
            continue
        hit = None
        for pat, label in patterns:
            if re.search(pat, s):
                hit = label
                break
        if not hit and ext in C_LIKE_EXTS and method.match(s) and s.split()[0] not in keywords:
            if not re.search(r"\bmain\s*\(", s):
                hit = "adds a function or method"
        if hit:
            found.append(f"{hit} (line {i})")
    return found


# ---------------------------------------------------------------- intent: what the request means

def decide_intent(user_text, target_path, target_code, named):
    """Reads the words the user used. Fix, debug, error or not working keeps the working code.
    Anything else starts from scratch. Returns (intent, reason)."""
    text = (user_text or "").strip()
    if FIX_RE.search(text):
        return "fix", "you asked to fix, debug or repair an error, so working code stays and only the broken lines change"
    if NEW_FILE_RE.search(text):
        return "project", "you asked for a new file, so the selected files stay unchanged"
    if target_path is None and not named and PROJECT_RE.search(text):
        return "project", "you asked for a website, app or several files, so new files are created"
    return "replace", "you asked for something new, so the old code in the file is removed and replaced"


def def_names(text):
    return set(DEF_NAME_RE.findall(text or ""))


def lines_lost(old, new):
    """How many meaningful lines of the old text no longer appear in the new text."""
    new_lines = {l.strip() for l in (new or "").split("\n")}
    old_lines = [l.strip() for l in (old or "").split("\n") if len(l.strip()) > 3]
    lost = [l for l in old_lines if l not in new_lines]
    return len(lost), len(old_lines)


def intent_block(intent, reason, source):
    return (f"INTENT ({source}, follow it exactly): {intent.upper()}. Reason: {reason}.\n"
            f"What this means: {INTENT_MEANING[intent]}")


def intent_feedback(intent, working, original, created, replaced, target_path, root):
    """Checks the model's changes against the intent. Returns problems to fix in the next round."""
    fb = []
    if intent == "replace":
        ok = (target_path in replaced) if target_path else bool(replaced)
        if not ok:
            where = rel(root, target_path) if target_path else "the selected file the request is about"
            fb.append(f"INTENT is REPLACE: the user asked for new code, so the old program must be removed. "
                      f"Put the COMPLETE new program for {where} in \"rewrites\". Do not use \"edits\" for it.")
        return fb
    if intent == "fix":
        for p in working:
            if p in created or p not in original or working[p] == original[p]:
                continue
            lost = sorted(def_names(original[p]) - def_names(working[p]))
            if lost:
                fb.append(f"{rel(root, p)}: the change removed {', '.join(lost)}. The user did not ask to remove "
                          "existing functions or classes. Restore them exactly as they were.")
            if check_file(p, original[p], root)[0] != "failed":
                gone, total = lines_lost(original[p], working[p])
                if total and gone * 2 > total:
                    fb.append(f"{rel(root, p)}: this fix removed {gone} of {total} lines of working code. Keep the "
                              "working code and change only the broken lines with edits.")
    return fb


# ---------------------------------------------------------------- file selection

def pick_paths(mode):
    import tkinter as tk
    from tkinter import filedialog

    with DIALOG_LOCK:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            if mode == "folder":
                chosen = filedialog.askdirectory(parent=root, title="Choose project folder")
                return [chosen] if chosen else []
            if mode == "images":
                return list(filedialog.askopenfilenames(
                    parent=root, title="Choose images (optional)",
                    filetypes=[("Images", "*.png *.jpg *.jpeg *.gif *.webp *.svg *.bmp")]))
            return list(filedialog.askopenfilenames(parent=root, title="Choose files to fix"))
        finally:
            root.destroy()


def files_in_folder(folder):
    found = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for name in filenames:
            ext = os.path.splitext(name)[1].lower()
            if ext not in SUPPORTED_EXTENSIONS and name not in SPECIAL_NAMES:
                continue
            full = os.path.realpath(os.path.join(dirpath, name))
            if os.path.isfile(full) and os.path.getsize(full) <= MAX_FILE_BYTES:
                found.append(full)
    return sorted(found)


def browse(mode):
    if mode == "images":
        imgs = [os.path.realpath(p) for p in pick_paths("images")
                if os.path.splitext(p)[1].lower() in IMAGE_EXTS]
        return {"files": sorted(set(imgs))}
    files = []
    for p in pick_paths(mode):
        p = os.path.realpath(p)
        if os.path.isdir(p):
            files.extend(files_in_folder(p))
        elif os.path.isfile(p):
            files.append(p)
    return {"files": sorted(set(files))}


def ext_of(path):
    return os.path.splitext(path)[1].lower()


def category_of(path):
    ext = ext_of(path)
    for name, exts in CATEGORY.items():
        if ext in exts:
            return name
    return "other"


def comment_for(path):
    return COMMENT_SYNTAX.get(ext_of(path), ("// ", None, None))


def find_notes(path, text):
    line_prefix, bopen, bclose = comment_for(path)
    found = []
    if bopen and bclose:
        pattern = re.compile(re.escape(bopen.strip()) + r"(.*?)" + re.escape(bclose.strip()), re.S)
        for m in pattern.finditer(text):
            found.append((text[:m.start()].count("\n") + 1, m.group(1).strip()))
    elif line_prefix:
        marker = re.escape(line_prefix.strip())
        for i, line in enumerate(text.split("\n"), 1):
            m = re.match(r"\s*" + marker + r"\s?(.*)$", line)
            if m:
                found.append((i, m.group(1).strip()))
    return [(ln, body) for ln, body in found
            if len(body.split()) >= 3 and INSTRUCTION_WORDS.search(body)]


def mentioned_targets(text, files):
    norm = re.sub(r"\s*\.\s*", ".", text.lower())
    out = []
    for p in files:
        name = os.path.basename(p).lower()
        if re.search(r"(?<![\w\-])" + re.escape(name) + r"(?![\w\-])", norm):
            out.append(p)
    return out


def unselected_mentions(text, files):
    selected = {os.path.basename(p).lower() for p in files}
    known = {e.lstrip(".") for e in SUPPORTED_EXTENSIONS}
    found = []
    for m in FILE_MENTION_RE.finditer(text):
        name = (m.group(1) + "." + m.group(2)).lower()
        if m.group(2).lower() in known and name not in selected and name not in found:
            found.append(name)
    return found


def wants_new_file(text):
    return bool(NEW_FILE_RE.search(text))


def target_text(user_text, files, root):
    matches = mentioned_targets(user_text, files)
    if matches:
        names = ", ".join(rel(root, p) for p in matches)
        return (f"TARGET FILE(S) named in the request: {names}. The code goes INTO these files. "
                "A file name in the request is an address, never code text.")
    if len(files) == 1:
        return (f"TARGET FILE: {rel(root, files[0])} (the only selected file). The code goes INTO it. "
                "A file name in the request is an address, never code text.")
    return ("TARGET: no file was named and several are selected. Pick the most suitable selected file. "
            "The code goes INTO it.")


# ---------------------------------------------------------------- images

def _open(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(req, timeout=timeout)


def link_is_image(url):
    try:
        with _open(url, 10) as r:
            return (r.headers.get("Content-Type") or "").lower().startswith("image/")
    except Exception:
        return False


def find_image(query):
    key = query.strip().lower()
    with CACHE_LOCK:
        if key in IMAGE_CACHE:
            return IMAGE_CACHE[key]
    found = None
    try:
        params = urllib.parse.urlencode({
            "action": "query", "format": "json", "generator": "search",
            "gsrnamespace": 6, "gsrsearch": query, "gsrlimit": 8,
            "prop": "imageinfo", "iiprop": "url|mime", "iiurlwidth": 800,
        })
        with _open(COMMONS_API + "?" + params, 15) as r:
            data = json.loads(r.read().decode("utf-8"))
        pages = ((data.get("query") or {}).get("pages") or {}).values()
        for page in sorted(pages, key=lambda p: p.get("index", 0)):
            info = (page.get("imageinfo") or [{}])[0]
            if info.get("mime") not in IMAGE_TYPES:
                continue
            candidate = info.get("thumburl") or info.get("url")
            if candidate and link_is_image(candidate):
                found = candidate
                break
    except Exception:
        found = None
    with CACHE_LOCK:
        IMAGE_CACHE[key] = found
    return found


def prefetch(queries):
    todo = list(dict.fromkeys(q for q in queries if q))
    if todo:
        with ThreadPoolExecutor(max_workers=6) as ex:
            list(ex.map(find_image, todo))


def collect_queries(obj):
    found = []

    def walk(x):
        if isinstance(x, str):
            found.extend(q.strip() for q in TOKEN_RE.findall(x))
        elif isinstance(x, list):
            for i in x:
                walk(i)
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)

    walk(obj.get("edits") or [])
    walk(obj.get("rewrites") or [])
    walk(obj.get("creates") or [])
    return list(dict.fromkeys(found))


def resolve_tokens(text):
    missing = []

    def repl(m):
        url = find_image(m.group(1))
        if url:
            return url
        missing.append(m.group(1))
        return m.group(0)

    return TOKEN_RE.sub(repl, text), missing


def build_images(items, root):
    images, copies = [], []
    for item in items:
        if item.get("type") == "file":
            src = os.path.realpath(str(item.get("path", "")))
            if not os.path.isfile(src) or os.path.splitext(src)[1].lower() not in IMAGE_EXTS:
                continue
            name = os.path.basename(src)
            rel_src = f"{IMAGES_DIR_NAME}/{name}"
            images.append({"label": name, "src": rel_src})
            copies.append({"src": src, "dst": os.path.join(root, IMAGES_DIR_NAME, name), "display": rel_src})
        elif item.get("type") == "url":
            url = str(item.get("url", "")).strip()
            if url.startswith(("http://", "https://")):
                images.append({"label": url, "src": url})
    return images, copies


def valid_shot(s):
    return (isinstance(s, dict) and s.get("mime") in SHOT_TYPES
            and isinstance(s.get("data"), str) and 0 < len(s["data"]) <= MAX_SHOT_CHARS)


def make_parts(prompt, shots):
    parts = [{"text": prompt}]
    for s in shots:
        parts.append({"inlineData": {"mimeType": s["mime"], "data": s["data"]}})
    return parts


# ---------------------------------------------------------------- prompts

LANGUAGE_GUIDE = """
COMMENT SYNTAX BY FILE TYPE (use exactly these for every comment you write):
  Python, Ruby, Shell, PowerShell, Perl, YAML, TOML, .cfg: #
  JavaScript, TypeScript, Java, C, C++, C#, Go, PHP, Rust, Kotlin, Swift, SCSS: //
  CSS: /* ... */            HTML, XML, Vue, Svelte, Markdown: <!-- ... -->
  SQL, Lua: --              INI: ;              Batch (.bat): REM
  JSON: no comments at all. Plain text (.txt): no comments.

SYNTAX KNOWLEDGE (fix broken structure and say what was broken):
  - Brackets must balance; quotes must close; HTML/XML tags must close in order.
  - Python: indentation is part of the syntax. JavaScript: statements must be complete.
  - C-like languages: every function body needs its braces; every include or import must be valid.
  - SQL: keep statement terminators and balanced parentheses.

NOTES WRITTEN IN CODE:
  A comment written in plain English (or any language) that asks for a change is an INSTRUCTION.
  Carry it out, then remove or update that comment, and list it under "notes_done".
  Comments that only explain code are kept as they are.

LANGUAGE AND TYPOS:
  The user may write in any language and with typos. Understand the meaning, correct spelling,
  and state the corrected meaning in "understood". Keep identifiers and literal text as written.
"""

RULES = """
HOW TO WORK (follow these steps in order)

A. UNDERSTAND THE EXACT RESULT FIRST.
   Read the instruction word by word. Quoted text is literal.
   - "make the link name King of the worlds Allah" means the visible link text is exactly: King of the worlds Allah
   - Obvious typos are corrected in your understanding and you say so.
   - "should be a link, not a button" means the <button> element must be gone and an <a> element must exist.
   - "open in a new tab" means target="_blank" rel="noopener" in HTML, or the equivalent in other languages.
   - "open Allah" with no address means a real page: https://en.wikipedia.org/wiki/Allah
   - NEVER use Google, Bing or DuckDuckGo search URLs.
   - Never ask for something you can decide yourself.

B. WRITING CODE. The INTENT block decides what happens to the existing code. Follow it exactly.
   - REPLACE (the default): the user asked for something new. The old code is removed. Return the complete
     new program in "rewrites" for the target file. Do not keep any old line unless the new program needs it.
   - FIX: repair only what is broken. Every working line, function and class stays exactly as it is.
   - PROJECT: create the new files in "creates". The selected files stay unchanged.
   - EXPLAIN: change nothing. Return empty "edits", "rewrites" and "creates". Answer in "summary" and "steps".
   - A file name in the request is an address. Never copy a file name into the code as text.
   - Use EARLIER REQUESTS only to understand references ("change it", "the same for").
   - Write exactly what was asked, no extra features.

C. NEW FILES.
   - If NEW FILES ALLOWED says NO, return nothing in "creates".
   - If it says ONLY FOR PROJECT, use "creates" only when the intent is PROJECT (section N).
   - If it says YES, create only the file the user asked for.

D0. CODE LEVEL. The modes block says CODE LEVEL: SIMPLE or ADVANCED. Obey it for every language.
   - SIMPLE means the basic fundamentals of the language, written the way a 10th or 11th grade student
     writes them:
       * NEW code must NOT contain: function or method definitions (def, function, func, fn, or a C-style
         "type name(...) {" block), class definitions, try/except, try/catch, lambda, arrow functions,
         decorators, logging or input validation.
       * Use only: variables, assignment (for example i = i + 1), input and print, if / elif / else,
         for and while loops (nested loops are fine), lists, arithmetic and string operations.
       * Do NOT wrap the new code in a function and do NOT return values. Print results instead.
       * Examples of the expected style in Python:
           i = 0
           while i < 10:
               i = i + 1
               print(i)

           word = input("Enter a word: ")
           if word == word[::-1]:
               print("Palindrome")
           else:
               print("Not a palindrome")
       * The same plain style applies in every language (C, Java, JavaScript, and others): plain
         statements inside the main program, no helper functions, no classes.
   - ADVANCED means the user asked for high-level or complicated code. Functions, classes, try/except,
     validation and clear error messages are allowed and expected where they help.
   - EXISTING code: for FIX, keep every function, class and try block the user already wrote, unless the
     user asked to change it. For REPLACE, the old code is removed and does not count as existing code.
     Only the code you add must follow the CODE LEVEL.
   - Never mix the two styles inside the new code.

D. EXPLANATION DEPTH. Follow the EXPLANATION DEPTH setting in the modes block.
   - SIMPLE: every explanation field is one short sentence (under 12 words). No teaching.
   - DETAILED: teach step by step in plain words. For each step say what it does, why it is needed, and what
     each important line does. Under 60 words per step.

E. MISSING PACKAGES. If the code you write needs a package that is not part of the standard library, name it
   in "steps" with a one-line note, for example: "needs the requests package". Do not explain installation.

F. SPEC. For every request, write one spec item:
   - "must_contain": exact strings the FINAL file must contain (copy them exactly as written).
   - "must_not_contain": exact strings the FINAL file must no longer contain.
   Never put {{FIND_IMAGE}} tokens in these lists.

G. EDITS AND REWRITES.
   - "edits": each edit replaces exact text.
     * "old" is copied EXACTLY from the CURRENT file, including spaces, indentation, quotes and line breaks.
     * "old" must occur exactly once. Include enough surrounding text to make it unique.
     * "new" is the replacement. Use "" to delete. To delete a whole line, include its newline in "old".
     * A blank target file: use "old": "" and "new" set to the complete content.
     * Change only what the request needs.
   - "rewrites": replaces the WHOLE content of one file that is already in the working set (a selected file,
     or a file created earlier in this project). Put the complete new file content in "content". Never put a
     partial snippet in "rewrites".

H. PURPOSE. For every edit, rewrite or new code block, "purpose" is at most 12 words saying what it does for the user.

I. CLEANUP MODE (ON). Remove waste lines. A WASTE LINE is a line or block that does nothing for what the
   program is for:
   - a counter, total or loop that nothing in the program needs (for example a loop that adds up numbers or
     prints counts while the program is about something else)
   - a variable that is assigned but never used
   - a leftover experiment or test print that is not part of the program's job
   - a duplicate line, or code after return, exit or break that can never run
   - commented-out old code, random letter strings, keyboard mashing, stray words that are not code or comments
   Test each line: if removing it would not change what the program is for, it is waste. Remove it and list
   it in "removals" with the reason in plain words.
   Under FIX, a function or class that nothing calls yet is NOT waste. Never delete it, and clean up only the
   broken lines.
   Never remove: code the request needs, comments that explain code, visible text the user wrote on purpose,
   or unfinished notes (carry those out instead).

J. EXPLAIN COMMENTS (ON). Put one short comment above each changed region, using the COMMENT SYNTAX
   for that file type. Never add comments to JSON.

K. PICTURES (only when asked): use AVAILABLE IMAGES src values exactly if given, otherwise write
   {{FIND_IMAGE:short English words}} as the src. Never invent addresses.

L. MAKE THE FILE RUN. Every file you write must be complete and valid in its language. If a file was
   broken before, repair the structure and list the repair under "removals" or "steps".

M. INTENT. The modes block contains an INTENT block. Follow its meaning exactly:
   - REPLACE: the old program in the target file is discarded. Return the COMPLETE new program in "rewrites"
     for the target file. Do not use "edits" for it.
   - FIX: keep every working line, function and class. Change only the broken lines, with "edits". Use
     "rewrites" only when small edits cannot repair the file, and then keep all working code.
   - PROJECT: create the new files in "creates" (section N).
   - EXPLAIN: make no changes at all. Answer the question in "summary" and "steps".
   Never ask about the intent.

N. PROJECTS (intent PROJECT only).
   - Plan the files first in "steps": one step per file, saying what it does.
   - Return every file in "creates" with its relative path (subfolders are fine). Use at most 8 files.
   - Each file must be complete and runnable. No TODO stubs, no "..." and no placeholder text.
   - Put the program start in one clear entry file (main.py, index.html, app.js, Main.java and so on).
   - Follow the CODE LEVEL for every file: SIMPLE means plain statements with no functions or classes;
     ADVANCED means organised functions and classes.
   - Name any package the project needs in "steps". The install command is shown to the user automatically.
   - Leave the selected files unchanged unless the project really needs them to change.

O. SELF CHECK (do this before you return the JSON). Review your own answer the way a strict senior reviewer would:
   - every must_contain and must_not_contain string really is in or out of the final file
   - the CODE LEVEL is obeyed in every new line
   - the INTENT is obeyed, and no working function or class was deleted under FIX
   - the new code would run: names are defined before use, brackets close, imports exist
   - nothing was added that the user did not ask for
   Put 2 to 5 short results in "self_check", for example "Requirement met: palindrome check prints the result"
   or "Simple level: no def used". If a check fails, fix the code before you return.

OUTPUT. Return ONLY this JSON object. No markdown fences. No text outside it.
{
  "understood": [{"request": "the user's words, short", "meaning": "the exact final result, plain words"}],
  "spec": [{"request": "short", "file": "relative path", "must_contain": [], "must_not_contain": []}],
  "notes_done": [{"file": "relative path", "note": "the note text", "done": "what was done"}],
  "questions": [],
  "error_analysis": null or {"type": "", "where": "", "meaning": "", "cause": "", "fix": ""},
  "summary": "one or two short sentences",
  "self_check": ["short result of each check in section O"],
  "steps": [{"title": "short", "file": "relative path", "problem": "", "fix": "", "why": ""}],
  "removals": [{"file": "relative path", "what": "", "why": ""}],
  "edits": [{"path": "relative path", "old": "exact existing text", "new": "replacement", "purpose": ""}],
  "rewrites": [{"path": "relative path of a selected or project file", "content": "the COMPLETE new file content", "purpose": ""}],
  "creates": [{"path": "relative path", "content": "full file content", "purpose": ""}]
}
"""

DEPTH_TEXT = {
    "auto": ("EXPLANATION DEPTH: AUTO. Choose SIMPLE for short plain requests. Choose DETAILED only when the "
             "request is complicated and the user asks for an explanation or the logic needs teaching. "
             "When unsure, choose SIMPLE."),
    "simple": "EXPLANATION DEPTH: SIMPLE. Keep every explanation short. No teaching, no background.",
    "detailed": "EXPLANATION DEPTH: DETAILED. Teach step by step in plain words, as a patient teacher would.",
}


def images_block(images):
    if not images:
        return ("AVAILABLE IMAGES: none given. If the user asks for a picture, use the "
                "{{FIND_IMAGE:...}} token as described in the rules.")
    lines = ["AVAILABLE IMAGES (use the src value exactly, when the user asks for pictures):"]
    lines += [f"- {img['label']}: src = {img['src']}" for img in images]
    return "\n".join(lines)


def modes_block(cleanup, explain, allow_create, depth, level):
    if allow_create:
        create_text = "YES (the user asked for a new file)"
    else:
        create_text = "ONLY FOR PROJECT (section N). Otherwise NO."
    return (f"CODE LEVEL: {level.upper()}\n"
            f"CLEANUP MODE: {'ON' if cleanup else 'OFF'}\n"
            f"EXPLAIN COMMENTS: {'ON' if explain else 'OFF'}\n"
            f"NEW FILES ALLOWED: {create_text}\n"
            f"{DEPTH_TEXT.get(depth, DEPTH_TEXT['auto'])}")


def error_block(error_text, shot_count):
    if not error_text and not shot_count:
        return "USER-REPORTED ERROR: none given."
    lines = ["USER-REPORTED ERROR:", error_text if error_text else "(no text typed; see the screenshot(s))"]
    if shot_count:
        lines.append(f"{shot_count} screenshot(s) attached. Read them for the error message, line number, or broken page.")
    return "\n".join(lines)


def files_block(files):
    out = ["FILES (line endings normalized to LF):"]
    for path, content in files:
        out.append(f"\n### FILE: {path}\n{content}\n### END OF FILE: {path}")
    return "\n".join(out)


def build_prompt(instruction, error_text, shot_count, images, files, cleanup, explain,
                 allow_create, target, memory, depth, level, intent_text):
    parts = [
        "You are RepoFixer, a careful and patient software teacher. You understand any language, typos, and "
        "plain-English notes in code comments. You do exactly what the user asks, completely, and nothing more. "
        "Before you answer, work out the exact result the user wants, check your code against every requirement, "
        "and fix anything that would not run or would break working code.",
        "", "USER INSTRUCTION:", instruction, "",
        target, "",
        intent_text, "",
    ]
    if memory:
        parts += [memory, ""]
    parts += [
        error_block(error_text, shot_count), "",
        images_block(images), "",
        modes_block(cleanup, explain, allow_create, depth, level), "",
        LANGUAGE_GUIDE, "",
        files_block(files),
        RULES,
    ]
    return "\n".join(parts)


def build_repair_prompt(instruction, images, files, feedback, cleanup, explain, allow_create, target,
                        depth, level, intent_text):
    return "\n".join([
        "You are RepoFixer. Your previous attempt did not meet the requirements below. Fix only these problems, in one pass.",
        "", "USER INSTRUCTION (still the goal):", instruction, "",
        target, "",
        intent_text, "",
        images_block(images), "",
        modes_block(cleanup, explain, allow_create, depth, level), "",
        LANGUAGE_GUIDE, "",
        "PROBLEMS FROM THE LAST ATTEMPT (these checks ran on the real files, so they are accurate):",
        *[f"- {line}" for line in feedback],
        "",
        "Keep the INTENT above. Changes that already worked are APPLIED. Do not repeat them. Copy every 'old' text",
        "exactly from the CURRENT FILES below. Return the spec again.", "",
        files_block(files),
        RULES,
    ])


# ---------------------------------------------------------------- Gemini: strongest model first, streamed, with fallback

FALLBACK_MODELS = ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite"]
MODEL_LIST_CACHE = {}   # api key -> (time, model names). Kept in memory only.
EXHAUSTED = {}          # model name -> time it ran out of quota or failed
NOT_CHAT_WORDS = ("embedding", "tts", "image", "audio", "live", "robotics", "computer-use", "aqa",
                  "veo", "imagen")


class ModelUnavailable(Exception):
    """This model cannot answer right now (quota used up, not available for this key, or overloaded)."""


def redact(text, key):
    s = str(text)
    if key:
        s = s.replace(key, "***")
    return s


def quota_message(detail):
    return ("None of the Gemini models your key can use is available right now. This is not a code error. "
            "Wait for the free quota to reset (usually midnight Pacific time), enable billing in Google AI Studio, "
            "or create a key in another Google project. Google said: " + detail)


def model_rank(name):
    """Higher means stronger: newer version first, then pro, then flash, lite last."""
    n = name.lower()
    score = 0
    m = re.search(r"gemini-(\d+)(?:\.(\d+))?", n)
    if m:
        score += int(m.group(1)) * 1000 + int(m.group(2) or 0) * 100
    if "pro" in n:
        score += 50
    elif "flash" in n:
        score += 30
    if "lite" in n:
        score -= 20
    if "preview" in n or "exp" in n:
        score -= 5
    return score


def is_new_model(model):
    """Gemini 2.5 and newer accept long output and thinking settings. Older models do not."""
    return re.search(r"gemini-(2\.5|[3-9])", model) is not None


def available_models(api_key):
    """Ask Google which Gemini text models this key can use, strongest first."""
    now = time.time()
    hit = MODEL_LIST_CACHE.get(api_key)
    if hit and now - hit[0] < 1800:
        return hit[1]
    url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key=" + urllib.parse.quote(api_key)
    names = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8"))
        for m in data.get("models", []):
            name = str(m.get("name", "")).replace("models/", "")
            if not name.startswith("gemini-"):
                continue
            if "generateContent" not in (m.get("supportedGenerationMethods") or []):
                continue
            if any(w in name.lower() for w in NOT_CHAT_WORDS):
                continue
            names.append(name)
    except Exception:
        names = []
    names.sort(key=model_rank, reverse=True)
    if names:
        MODEL_LIST_CACHE[api_key] = (now, names)
    return names


def model_order(api_key, prefer="auto"):
    """The models to try, in order. An explicit MODEL goes first. "fast" puts Flash models first."""
    ranked = available_models(api_key) or list(FALLBACK_MODELS)
    if prefer == "fast":
        flash = [m for m in ranked if "flash" in m.lower() and "lite" not in m.lower()]
        lite = [m for m in ranked if "lite" in m.lower()]
        rest = [m for m in ranked if m not in flash and m not in lite]
        ranked = flash + lite + rest
    order = []
    if MODEL and MODEL.lower() != "auto":
        order.append(MODEL)
    order += [m for m in ranked if m not in order]
    now = time.time()
    fresh = [m for m in order if now - EXHAUSTED.get(m, 0) > 3600]
    return fresh or order[:1]


def speed_profile(speed):
    return SPEED_PROFILES.get(str(speed or "").lower(), SPEED_PROFILES[DEFAULT_SPEED])


def thinking_for(model, thinking):
    """The thinking setting this model accepts. Older models get none."""
    if not is_new_model(model):
        return None
    if thinking == 0 and "pro" in model.lower():
        return 128    # Pro models cannot switch thinking off; 128 is their smallest setting
    return thinking


def call_gemini(api_key, parts, say=None, speed=DEFAULT_SPEED):
    if isinstance(parts, str):
        parts = [{"text": parts}]
    profile = speed_profile(speed)
    last = "no model answered"
    for model in model_order(api_key, profile["prefer"]):
        try:
            text = _call_one_model(api_key, model, parts, say, profile["thinking"])
        except ModelUnavailable as e:
            EXHAUSTED[model] = time.time()
            last = str(e)
            if say:
                say(f"{model} is busy or out of quota, trying the next model", "think")
            continue
        CALLS["model"] = model
        return text
    raise RuntimeError(quota_message(last))


def _read_stream(req, say=None):
    """Reads the streamed answer piece by piece, so the progress panel can show the text as it is written."""
    pieces, total, last_report, announced = [], 0, 0.0, False
    block_reason, finish = None, None
    with urllib.request.urlopen(req, timeout=STREAM_TIMEOUT) as r:
        for raw in r:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if not payload:
                continue
            try:
                chunk = json.loads(payload)
            except ValueError:
                continue
            block_reason = (chunk.get("promptFeedback") or {}).get("blockReason") or block_reason
            for cand in chunk.get("candidates") or []:
                finish = cand.get("finishReason") or finish
                for part in (cand.get("content") or {}).get("parts") or []:
                    if part.get("thought"):
                        continue
                    piece = part.get("text") or ""
                    if not piece:
                        continue
                    pieces.append(piece)
                    total += len(piece)
                    now = time.time()
                    if say and (not announced or now - last_report > 0.4):
                        say("Writing the code now" if not announced else None, "write", total)
                        announced = True
                        last_report = now
    text = "".join(pieces)
    if say:
        say(None, "write", total)
    if not text.strip():
        if block_reason:
            raise RuntimeError(f"Gemini returned no answer (blocked: {block_reason}).")
        raise RuntimeError(f"Gemini returned an empty answer (finish reason: {finish}).")
    return text


def _call_one_model(api_key, model, parts, say=None, thinking=2048):
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/{model}"
           f":streamGenerateContent?alt=sse&key={urllib.parse.quote(api_key)}")
    gen = {"temperature": 0.1,
           "maxOutputTokens": 65536 if is_new_model(model) else 8192,
           "responseMimeType": "application/json"}
    budget = thinking_for(model, thinking)
    if budget is not None:
        gen["thinkingConfig"] = {"thinkingBudget": budget}
    if say:
        say("Gemini is thinking about your request", "think")
    for attempt in range(4):
        body = json.dumps({"contents": [{"role": "user", "parts": parts}],
                           "generationConfig": gen}).encode("utf-8")
        CALLS["n"] += 1
        req = urllib.request.Request(url, data=body, method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            return _read_stream(req, say)
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")
            try:
                msg = json.loads(msg)["error"]["message"]
            except Exception:
                pass
            msg = redact(msg, api_key)
            low = msg.lower()
            if e.code == 400 and "thinkingConfig" in gen and "thinking" in low:
                del gen["thinkingConfig"]   # this model does not accept the thinking setting
                continue
            if e.code == 429:
                if ("per minute" in low or "perminute" in low) and attempt < 3:
                    if say:
                        say("Gemini asked us to slow down, waiting a moment", "think")
                    time.sleep(20 * (attempt + 1))
                    continue
                raise ModelUnavailable(msg)
            if e.code == 404:
                raise ModelUnavailable(f"model '{model}' is not available for this key")
            if e.code == 400:
                raise ModelUnavailable(f"model '{model}' rejected the request: {msg}")
            if e.code in (500, 503):
                if attempt < 3:
                    time.sleep(3 * 2 ** attempt)
                    continue
                raise ModelUnavailable(f"model '{model}' is overloaded: {msg}")
            if e.code == 401:
                raise RuntimeError(f"Gemini error (401) the API key was rejected. {msg}".strip())
            if e.code == 403:
                raise RuntimeError(f"Gemini error (403) access was denied; check the key and billing. {msg}".strip())
            raise RuntimeError(f"Gemini error ({e.code}) {msg}".strip())
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if attempt < 3:
                time.sleep(2 * 2 ** attempt)
                continue
            raise RuntimeError("Network problem reaching Gemini after retries: " + redact(e, api_key))
    raise RuntimeError("Gemini did not answer after several tries. Click Analyze again.")


def parse_model_json(text):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                pass
    raise RuntimeError("The model did not return valid JSON. Click Analyze again.")


def direct_replace(api_key, instruction, rel_path, old_code, level, say=None, speed=DEFAULT_SPEED):
    """One focused call that writes the complete new program for one file. Used when the main answer did
    not replace the old code, so the old code is never half-changed."""
    lines = [
        "You are RepoFixer. The user asked for NEW code. The old program in the file below is replaced by the "
        "complete new program you write.",
        "Write exactly what the user asked for, complete and runnable in the file's language. Do not keep old "
        "lines unless the new program needs them.",
        "",
        "USER REQUEST:",
        instruction,
        "",
        f"FILE: {rel_path}",
        "OLD FILE (for reference only):",
        old_code[:60000],
        "",
        f"CODE LEVEL: {level.upper()}",
    ]
    if level == "simple":
        lines += [
            "SIMPLE means basic statements only, written the way a 10th or 11th grade student writes them:",
            "no function or method definitions, no classes, no try/except, no lambda, no decorators, no helper functions.",
            "Use variables, input and print, if/elif/else, for and while loops (nested loops are fine), lists and arithmetic.",
        ]
    else:
        lines.append("ADVANCED means organised functions and classes are allowed where they help.")
    lines += [
        "Remove every line that does nothing for the program. Put one short comment above the program, "
        "in the file's comment syntax.",
        "",
        LANGUAGE_GUIDE,
        "",
        'Return ONLY this JSON, no markdown fences: {"content": "the COMPLETE new file text", '
        '"summary": "one short sentence"}',
    ]
    data = parse_model_json(call_gemini(api_key, "\n".join(lines), say, speed))
    return str(data.get("content") or ""), str(data.get("summary") or "")


# ---------------------------------------------------------------- missing packages, every language

def _project_has(root, *names):
    return any(os.path.exists(os.path.join(root, n)) for n in names)


def _local_module(root, name):
    return (os.path.exists(os.path.join(root, name + ".py"))
            or os.path.isdir(os.path.join(root, name)))


def missing_python_packages(text, root):
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                names.add(a.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    out = []
    for n in sorted(names):
        if _local_module(root, n):
            continue
        try:
            found = importlib.util.find_spec(n) is not None
        except (ImportError, ValueError):
            found = False
        if not found:
            out.append("pip install " + PY_PIP_NAMES.get(n, n))
    return out


def missing_js_packages(text, root):
    names = set()
    for m in re.finditer(r"""(?:require\(\s*|from\s+|import\s+)['"]([^'"]+)['"]""", text):
        spec = m.group(1)
        if spec.startswith((".", "/")) or spec in NODE_BUILTINS or spec.startswith("node:"):
            continue
        parts = spec.split("/")
        names.add("/".join(parts[:2]) if spec.startswith("@") and len(parts) > 1 else parts[0])
    if not names:
        return []
    installed = set()
    pkg_json = os.path.join(root, "package.json")
    if os.path.isfile(pkg_json):
        try:
            with open(pkg_json, encoding="utf-8") as f:
                data = json.load(f)
            for key in ("dependencies", "devDependencies"):
                installed.update((data.get(key) or {}).keys())
        except (OSError, ValueError):
            pass
    return ["npm install " + n for n in sorted(names)
            if n not in installed and not os.path.isdir(os.path.join(root, "node_modules", n))]


def missing_go_packages(text, root):
    if _project_has(root, "go.mod"):
        return []
    out = []
    for m in re.finditer(r'"([\w.\-]+\.[\w.\-]+/[^"\s]+)"', text):
        mod = m.group(1)
        if GO_STDLIB_HINT.match(mod):
            continue
        out.append("go get " + mod)
    return list(dict.fromkeys(out))


def missing_rust_crates(text, root):
    if _project_has(root, "Cargo.toml"):
        return []
    out = []
    for m in re.finditer(r"^\s*(?:use|extern crate)\s+([a-zA-Z_][\w]*)", text, re.M):
        name = m.group(1)
        if name in {"std", "core", "alloc", "self", "super", "crate"}:
            continue
        out.append("cargo add " + name.replace("_", "-"))
    return list(dict.fromkeys(out))


def missing_ruby_gems(text, root):
    out = []
    for m in re.finditer(r"""^\s*require\s+['"]([^'"]+)['"]""", text, re.M):
        name = m.group(1)
        if name in RUBY_STDLIB or _local_module(root, name) or name.startswith("."):
            continue
        out.append("gem install " + name.split("/")[0])
    return list(dict.fromkeys(out))


def missing_php_packages(text, root):
    if not _project_has(root, "composer.json"):
        return []
    out = []
    for m in re.finditer(r"^\s*use\s+([A-Za-z0-9_\\]+)\\[A-Za-z0-9_]+;", text, re.M):
        ns = m.group(1)
        if ns.startswith(PHP_NAMESPACE_STD):
            continue
        out.append("composer require " + ns.replace("\\", "/").lower())
    return list(dict.fromkeys(out))


def missing_java_hint(text, root):
    if _project_has(root, "pom.xml", "build.gradle", "build.gradle.kts"):
        return []
    hits = [m.group(1) for m in re.finditer(r"^\s*import\s+((?:org|com|io|net)\.[\w.]+);", text, re.M)]
    if not hits:
        return []
    return ["Java: add the library for " + ", ".join(sorted(set(hits))[:3]) +
            " to pom.xml (Maven) or build.gradle (Gradle), then rebuild"]


def missing_packages_for(path, text, root):
    ext = ext_of(path)
    if ext == ".py":
        return missing_python_packages(text, root)
    if ext in (".js", ".jsx", ".ts", ".tsx"):
        return missing_js_packages(text, root)
    if ext == ".go":
        return missing_go_packages(text, root)
    if ext == ".rs":
        return missing_rust_crates(text, root)
    if ext == ".rb":
        return missing_ruby_gems(text, root)
    if ext == ".php":
        return missing_php_packages(text, root)
    if ext == ".java":
        return missing_java_hint(text, root)
    return []


# ---------------------------------------------------------------- syntax checks

def bracket_check(text):
    pairs = {")": "(", "]": "[", "}": "{"}
    stack = []
    in_str = None
    i, n = 0, len(text)
    line = 1
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            if in_str in ('"', "'"):
                in_str = None
        if in_str:
            if c == "\\":
                i += 2
                continue
            if c == in_str:
                in_str = None
        else:
            if text.startswith("//", i):
                j = text.find("\n", i)
                i = n if j == -1 else j
                continue
            if text.startswith("/*", i):
                j = text.find("*/", i + 2)
                if j == -1:
                    return "unclosed /* comment"
                line += text[i:j].count("\n")
                i = j + 2
                continue
            if c in "\"'`":
                in_str = c
            elif c in "([{":
                stack.append((c, line))
            elif c in ")]}":
                if not stack or stack[-1][0] != pairs[c]:
                    return f"unmatched '{c}' at line {line}"
                stack.pop()
        i += 1
    if in_str:
        return "a string or quote is never closed"
    if stack:
        c, ln = stack[-1]
        return f"'{c}' opened at line {ln} is never closed"
    return None


def tag_check(text):
    void = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source",
            "track", "wbr", "!doctype", "param"}
    stack = []
    for m in re.finditer(r"<(/?)([a-zA-Z][a-zA-Z0-9-]*)[^>]*?(/?)>", text):
        closing, name, selfclose = m.group(1), m.group(2).lower(), m.group(3)
        if name in void or selfclose:
            continue
        if closing:
            if not stack or stack[-1] != name:
                return f"closing tag </{name}> does not match the open tag <{stack[-1] if stack else ''}>"
            stack.pop()
        else:
            stack.append(name)
    if stack:
        return f"tag <{stack[-1]}> is never closed"
    return None


def compile_check(path, text, root):
    ext = ext_of(path)
    base = COMPILERS.get(ext)
    if not base:
        return None, None
    tool = base[0]
    if shutil.which(tool) is None:
        return "none", f"{tool} is not installed, so the real compiler did not run. {HINTS.get(tool, '')}".strip()
    name = os.path.basename(path)
    tmp = tempfile.mkdtemp(prefix="repofixer_")
    try:
        tpath = os.path.join(tmp, name)
        with open(tpath, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        cmd = list(base)
        if ext == ".java":
            cmd += [tmp, "-cp", root, "-sourcepath", root]
        if ext in (".c", ".h", ".cpp", ".cc", ".cxx", ".hpp"):
            cmd += ["-I", root, "-I", os.path.dirname(path)]
        cmd.append(tpath)
        r = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=60)
        out = ((r.stderr or "") + "\n" + (r.stdout or "")).replace(tpath, name)
        if ext == ".js" and "Cannot use import statement" in out:
            return "none", "uses module syntax (import/export), so the real compiler did not run"
        if r.returncode == 0:
            return "passed", f"checked with {tool}"
        lines = [l.strip() for l in out.splitlines() if l.strip()][:3]
        return "failed", f"{tool} reported: " + " | ".join(lines)
    except subprocess.TimeoutExpired:
        return "none", f"{tool} took too long"
    except OSError as e:
        return "none", f"could not run {tool}: {e}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _check_file(path, text, root):
    ext = ext_of(path)
    if ext == ".py":
        try:
            ast.parse(text)
            return "passed", "checked with the Python parser"
        except SyntaxError as e:
            return "failed", f"syntax error at line {e.lineno}: {e.msg}"
        except Exception as e:
            return "failed", f"parse error: {e}"
    if ext == ".json":
        try:
            json.loads(text)
            return "passed", "checked as JSON"
        except json.JSONDecodeError as e:
            return "failed", f"JSON error at line {e.lineno}: {e.msg}"
    if ext in (".html", ".htm", ".xml", ".vue", ".svelte"):
        err = tag_check(text)
        if err:
            return "failed", "tag problem: " + err
    status, msg = compile_check(path, text, root)
    if status is not None and status != "none":
        return status, msg
    if ext in COMPILERS or ext in (".css", ".scss", ".ts", ".tsx", ".jsx", ".cs", ".rs", ".kt", ".swift"):
        err = bracket_check(text)
        if err:
            return "failed", "bracket problem (built-in check): " + err
        if status == "none":
            return "none", msg + " A built-in bracket and quote check ran and passed."
        return "passed", "built-in bracket and quote check passed"
    return (status or "none"), (msg or "no built-in checker for this file type")


def check_file(path, text, root):
    """Same checks as _check_file, but each file and text is checked only once per run. Faster on big changes."""
    key = (path, root, hashlib.sha1((text or "").encode("utf-8", "replace")).hexdigest())
    if key not in CHECK_CACHE:
        if len(CHECK_CACHE) > 500:
            CHECK_CACHE.clear()
        CHECK_CACHE[key] = _check_file(path, text, root)
    return CHECK_CACHE[key]


def blocking_errors(working, original, created, root):
    out = {}
    for p, text in working.items():
        status, msg = check_file(p, text, root)
        if status != "failed":
            continue
        if p in created:
            out[p] = msg
            continue
        before, _ = check_file(p, original.get(p, ""), root)
        if before != "failed":
            out[p] = msg
    return out


def py_parses(text):
    try:
        ast.parse(text)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- project test runners

def pytest_available():
    global _PYTEST_OK
    if _PYTEST_OK is None:
        try:
            r = subprocess.run([sys.executable, "-c", "import pytest"], capture_output=True, timeout=30)
            _PYTEST_OK = r.returncode == 0
        except Exception:
            _PYTEST_OK = False
    return _PYTEST_OK


def has_python_tests(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for n in filenames:
            if n.endswith(".py") and (n.startswith("test_") or n.endswith("_test.py")):
                return True
    return False


def project_test_specs(root):
    specs, notes = [], []
    names = set(os.listdir(root)) if os.path.isdir(root) else set()

    def has(*n):
        return any(x in names for x in n)

    if has_python_tests(root):
        if pytest_available():
            specs.append({"id": "pytest", "label": "pytest", "native_only": True,
                          "image": "python:3.12-slim", "parse": "pytest", "ignore_rc": (5,),
                          "steps": [{"cmd": ["python", "-m", "pytest", "-q", "--tb=short", "-rfE",
                                             "-p", "no:cacheprovider"], "label": "pytest"}]})
        else:
            notes.append("Python tests exist but pytest is not installed. Run in terminal: pip install pytest")

    if has("package.json"):
        try:
            scripts = (json.loads(read_text(os.path.join(root, "package.json"))).get("scripts") or {})
        except Exception:
            scripts = {}
        script = str(scripts.get("test", ""))
        if script and "no test specified" not in script:
            specs.append({"id": "npm", "label": "npm test", "image": "node:20-slim", "parse": "npm",
                          "steps": [{"cmd": ["npm", "test", "--silent"], "label": "npm test"}]})
    if has("go.mod"):
        specs.append({"id": "go", "label": "go test", "image": "golang:1.22", "parse": "go",
                      "steps": [{"cmd": ["go", "test", "./..."], "label": "go test"}]})
    if has("Cargo.toml"):
        specs.append({"id": "cargo", "label": "cargo test", "image": "rust:1.78", "parse": "cargo",
                      "steps": [{"cmd": ["cargo", "test"], "label": "cargo test"}]})
    if has("pom.xml"):
        specs.append({"id": "maven", "label": "mvn test", "image": "maven:3.9-eclipse-temurin-17", "parse": "maven",
                      "steps": [{"cmd": ["mvn", "-q", "test"], "label": "mvn test"}]})
    gtool = None
    if os.name == "nt" and has("gradlew.bat"):
        gtool = "./gradlew.bat"
    elif os.name != "nt" and has("gradlew"):
        gtool = "./gradlew"
    elif has("build.gradle", "build.gradle.kts"):
        gtool = "gradle"
    if gtool:
        specs.append({"id": "gradle", "label": "gradle test", "image": "gradle:8-jdk17", "parse": "gradle",
                      "steps": [{"cmd": [gtool, "test"], "label": "gradle test"}]})
    if any(n.endswith((".csproj", ".sln")) for n in names):
        specs.append({"id": "dotnet", "label": "dotnet test", "image": "mcr.microsoft.com/dotnet/sdk:8.0",
                      "parse": "dotnet", "steps": [{"cmd": ["dotnet", "test"], "label": "dotnet test"}]})
    return specs, notes


PROGRAM_EXTS = {".py", ".js", ".go", ".java", ".c", ".cpp", ".cc", ".cxx", ".rb", ".php", ".pl", ".sh"}


def program_recipe(rel_path, use_docker):
    ext = ext_of(rel_path)
    if ext not in PROGRAM_EXTS:
        return None
    stem = os.path.splitext(os.path.basename(rel_path))[0]
    sfx = "" if (use_docker or os.name != "nt") else ".exe"

    def run(cmd):
        return {"cmd": cmd, "label": "run", "timeout": PROGRAM_SECONDS, "timeout_ok": True}

    def build(cmd, label="compile"):
        return {"cmd": cmd, "label": label, "timeout": 120}

    table = {
        ".py": ("python:3.12-slim", [run(["python", rel_path])]),
        ".js": ("node:20-slim", [run(["node", rel_path])]),
        ".rb": ("ruby:3.3-slim", [run(["ruby", rel_path])]),
        ".php": ("php:8.3-cli", [run(["php", rel_path])]),
        ".pl": ("perl:5.38", [run(["perl", rel_path])]),
        ".sh": ("bash:latest", [run(["bash", rel_path])]),
        ".go": ("golang:1.22", [build(["go", "build", "-o", "prog" + sfx, rel_path], "build"),
                                run(["./prog" + sfx])]),
        ".c": ("gcc:13", [build(["gcc", rel_path, "-o", "prog" + sfx, "-lm"]), run(["./prog" + sfx])]),
        ".cpp": ("gcc:13", [build(["g++", rel_path, "-o", "prog" + sfx]), run(["./prog" + sfx])]),
        ".cc": ("gcc:13", [build(["g++", rel_path, "-o", "prog" + sfx]), run(["./prog" + sfx])]),
        ".cxx": ("gcc:13", [build(["g++", rel_path, "-o", "prog" + sfx]), run(["./prog" + sfx])]),
        ".java": ("eclipse-temurin:17", [build(["javac", rel_path]),
                                         run(["java", "-cp", os.path.dirname(rel_path) or ".", stem])]),
    }
    image, steps = table[ext]
    return {"id": "program", "label": f"your program ({rel_path})", "image": image,
            "parse": "", "steps": steps, "entry": rel_path}


def pick_entry(files, root, use_docker):
    recipes = [r for r in (program_recipe(rel(root, p), use_docker) for p in files) if r]
    if not recipes:
        return None
    preferred = [r for r in recipes if re.match(r"(?i)(main|app|index|__main__)\.", os.path.basename(r["entry"]))]
    return (preferred or recipes)[0]


# ---------------------------------------------------------------- running checks on a temporary copy

def copy_tree(src, dst):
    total = 0
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for name in filenames:
            s = os.path.join(dirpath, name)
            if os.path.islink(s):
                continue
            try:
                size = os.path.getsize(s)
            except OSError:
                continue
            if size > MAX_COPY_FILE or total + size > COPY_LIMIT:
                continue
            total += size
            d = os.path.join(dst, os.path.relpath(s, src))
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copy2(s, d)


def parse_failures(key, out):
    names = set()
    for pat in FAIL_PATTERNS.get(key, []):
        names.update(m.strip() for m in re.findall(pat, out))
    return names


def run_steps(spec, dst, use_docker):
    last_out = ""
    for step in spec["steps"]:
        cmd = list(step["cmd"])
        timeout = step.get("timeout", TEST_TIMEOUT)
        env = dict(os.environ, CI="1")
        if use_docker:
            if shutil.which("docker") is None:
                return {"ran": False, "failing": set(), "tail": "", "note": "Docker is not installed. " + HINTS["docker"]}
            if cmd[0].startswith("./gradlew"):
                cmd[0] = "gradle"
            full = ["docker", "run", "--rm", "--network", "none", "--memory", "768m", "--cpus", "1",
                    "-e", "CI=1", "-v", f"{dst}:/work", "-w", "/work", spec["image"]] + cmd
        else:
            tool = cmd[0]
            if tool == "python":
                tool = sys.executable
            if tool.startswith("./"):
                full_tool = os.path.join(dst, tool[2:])
                if not os.path.isfile(full_tool):
                    return {"ran": False, "failing": set(), "tail": "", "note": f"{tool} was not found in the project"}
            else:
                full_tool = shutil.which(tool)
                if not full_tool:
                    return {"ran": False, "failing": set(), "tail": "",
                            "note": f"{cmd[0]} is not installed. {HINTS.get(cmd[0], '')}".strip()}
            full = [full_tool] + cmd[1:]
        try:
            r = subprocess.run(full, cwd=dst, capture_output=True, text=True, timeout=timeout,
                               stdin=subprocess.DEVNULL, env=env)
        except subprocess.TimeoutExpired:
            if step.get("timeout_ok"):
                return {"ran": True, "failing": set(), "tail": "",
                        "note": f"still running after {timeout} seconds, which counts as started"}
            return {"ran": True, "failing": {f"<{step['label']} timed out>"},
                    "tail": f"{step['label']} ran longer than {timeout} seconds", "note": ""}
        except OSError as e:
            return {"ran": False, "failing": set(), "tail": "", "note": f"could not run {cmd[0]}: {e}"}
        out = ((r.stdout or "") + "\n" + (r.stderr or "")).strip()
        last_out = out
        if r.returncode in spec.get("ignore_rc", ()):
            return {"ran": False, "failing": set(), "tail": "", "note": "no tests were collected"}
        if r.returncode != 0:
            names = parse_failures(spec.get("parse", ""), out) or {f"<{step['label']} exit code {r.returncode}>"}
            return {"ran": True, "failing": names, "tail": out[-2500:], "note": ""}
    return {"ran": True, "failing": set(), "tail": last_out[-800:], "note": ""}


def run_checks(root, overrides, specs, use_docker):
    results = {}
    if not specs:
        return results
    tmp = tempfile.mkdtemp(prefix="repofixer_checks_")
    try:
        dst = os.path.join(tmp, "project")
        os.makedirs(dst)
        copy_tree(root, dst)
        for p, text in overrides.items():
            target = os.path.join(dst, os.path.relpath(p, root))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="") as f:
                f.write(text)
        for s in specs:
            results[s["id"]] = run_steps(s, dst, use_docker and not s.get("native_only", False))
        return results
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- unused Python code

def other_python_texts(root, selected, limit=3000):
    out, count = {}, 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for name in filenames:
            if not name.endswith(".py"):
                continue
            full = os.path.realpath(os.path.join(dirpath, name))
            if full in selected:
                continue
            count += 1
            if count > limit:
                return out
            try:
                if os.path.getsize(full) <= 2_000_000:
                    out[full] = read_text(full)
            except Exception:
                pass
    return out


def collect_used_names(texts):
    used = set()
    for text in texts:
        try:
            tree = ast.parse(text)
        except Exception:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                used.add(node.id)
            elif isinstance(node, ast.Attribute):
                used.add(node.attr)
            elif isinstance(node, ast.alias):
                used.add(node.name.split(".")[-1])
                if node.asname:
                    used.add(node.asname)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                used.add(node.value)
    return used


def remove_unused_python(text, used):
    try:
        tree = ast.parse(text)
    except Exception:
        return text, []
    lines = text.split("\n")
    spans, names = [], []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if node.name in used or node.name == "main" or node.name.startswith("__") or node.decorator_list:
            continue
        spans.append((node.lineno - 1, node.end_lineno))
        names.append(node.name)
    if not spans:
        return text, []
    for start, end in sorted(spans, reverse=True):
        del lines[start:end]
    out = re.sub(r"\n{4,}", "\n\n\n", "\n".join(lines))
    if not py_parses(out):
        return text, []
    return out, names


def check_link(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=LINK_TIMEOUT) as r:
            return None if r.status < 400 else f"the server answered with status {r.status}"
    except urllib.error.HTTPError as e:
        return f"the server answered with status {e.code}"
    except Exception as e:
        return f"could not reach it ({e})"


# ---------------------------------------------------------------- helpers

def read_text(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def resolve(root, raw):
    rel_path = str(raw or "").replace("\\", "/").strip().lstrip("/")
    if not rel_path:
        return None
    target = os.path.realpath(os.path.join(root, rel_path))
    try:
        if os.path.commonpath([root, target]) != root:
            return None
    except ValueError:
        return None
    return target


def rel(root, p):
    return os.path.relpath(p, root).replace(os.sep, "/")


def short(text, n=110):
    t = " ".join(str(text).strip().split())
    return t if len(t) <= n else t[:n] + "..."


def apply_edits(data, working, created, root, selected, reasons, purposes, notes, allow_create):
    problems = []

    for e in data.get("edits") or []:
        target = resolve(root, e.get("path"))
        if target is None or target not in working:
            notes.append(f"Skipped an edit to '{e.get('path')}': that file is not one of your selected files.")
            continue
        old = e.get("old") or ""
        new, missing = resolve_tokens(e.get("new") or "")
        new = new.replace("\r\n", "\n")
        if missing:
            notes.append(f"No picture was found for '{missing[0]}', so that edit was skipped in {rel(root, target)}.")
            continue
        if PLACEHOLDER_RE.search(new):
            problems.append((target, "The new text contained a placeholder. Use {{FIND_IMAGE:words}} for pictures."))
            continue
        if BAD_LINK_RE.search(new):
            problems.append((target, "The new text used a search-engine link. Use a real content page, "
                                     "such as https://en.wikipedia.org/wiki/Title."))
            continue
        cur = working[target]
        if not old:
            if cur.strip() == "" and new.strip():
                working[target] = new
            else:
                problems.append((target, "An empty 'old' text is only allowed for a blank file."))
                continue
        else:
            count = cur.count(old)
            if count == 1:
                working[target] = cur.replace(old, new, 1)
            elif count == 0:
                problems.append((target, "This text was not found in the file, so the edit was not made: " + short(old)))
                continue
            else:
                problems.append((target, f"This text appears {count} times. Include more surrounding lines "
                                         "to make it unique: " + short(old)))
                continue
        purpose = str(e.get("purpose") or "").strip()
        if purpose:
            purposes.append({"file": rel(root, target), "text": purpose})

    for c in data.get("creates") or []:
        target = resolve(root, c.get("path"))
        if target is None:
            notes.append(f"Skipped a new file '{c.get('path')}': it is outside the project folder.")
            continue
        existing_blank = target in working and target not in created and working[target].strip() == ""
        if target in working and not existing_blank:
            notes.append(f"{c.get('path')} already exists, so it was not created over.")
            continue
        if not allow_create and not existing_blank:
            notes.append(f"Did not create '{c.get('path')}'. New files are created only when you ask for a new file "
                         "or when the request is a project.")
            continue
        content, missing = resolve_tokens(c.get("content") or "")
        if missing:
            content = TOKEN_RE.sub("", content)
            notes.append(f"No picture was found for '{missing[0]}', so that image was left out of {c.get('path')}.")
        working[target] = content.replace("\r\n", "\n")
        created.add(target)
        purpose = str(c.get("purpose") or "").strip()
        if purpose:
            purposes.append({"file": rel(root, target), "text": purpose})

    return problems


def apply_rewrites(data, working, root, replaced, purposes, notes):
    """Replace the WHOLE content of files already in the working set. Returns (problems, rewritten targets)."""
    problems, done = [], set()
    for rw in data.get("rewrites") or []:
        target = resolve(root, rw.get("path"))
        if target is None or target not in working:
            notes.append(f"Skipped a rewrite of '{rw.get('path')}': that file is not one of your selected files.")
            continue
        content, missing = resolve_tokens(rw.get("content") or "")
        if missing:
            problems.append((target, f"No picture was found for '{missing[0]}'. Rewrite the file without that image token."))
            continue
        if PLACEHOLDER_RE.search(content):
            problems.append((target, "The rewritten file contained a placeholder. Write the real content."))
            continue
        if BAD_LINK_RE.search(content):
            problems.append((target, "The rewritten file used a search-engine link. Use a real content page."))
            continue
        if not content.strip():
            problems.append((target, "A rewrite must contain the complete new file content, not an empty file."))
            continue
        working[target] = content.replace("\r\n", "\n")
        replaced.add(target)
        done.add(target)
        purpose = str(rw.get("purpose") or "").strip()
        if purpose:
            purposes.append({"file": rel(root, target), "text": purpose})
    return problems, done


def spec_check(spec_items, working, root):
    results = []
    for item in spec_items or []:
        if not isinstance(item, dict):
            continue
        req = str(item.get("request") or "").strip() or "(request)"
        target = resolve(root, item.get("file") or item.get("path"))
        if target is None or target not in working:
            results.append({"request": req, "file": str(item.get("file") or ""), "passed": False,
                            "why": "the file was not one of the selected files"})
            continue
        text = working[target]
        missing = [str(s) for s in (item.get("must_contain") or []) if str(s) and str(s) not in text]
        present = [str(s) for s in (item.get("must_not_contain") or []) if str(s) and str(s) in text]
        parts = []
        if missing:
            parts.append("still missing: " + "; ".join(short(m, 70) for m in missing[:3]))
        if present:
            parts.append("still present: " + "; ".join(short(p, 70) for p in present[:3]))
        results.append({"request": req, "file": rel(root, target), "passed": not missing and not present,
                        "why": ". ".join(parts) if parts else "met"})
    return results


def changed_map(working, original, created):
    return {p: working[p] for p in working if p in created or working[p] != original.get(p)}


def understood_list(raw):
    out = []
    for u in raw or []:
        if isinstance(u, dict):
            out.append({"request": str(u.get("request", "")), "meaning": str(u.get("meaning", ""))})
        else:
            out.append({"request": "", "meaning": str(u)})
    return out


# ---------------------------------------------------------------- analysis

def analyze(req, emit=None):
    say = emit or (lambda msg=None, stage=None, chars=None: None)
    api_key = (req.get("apiKey") or "").strip()
    user_text = (req.get("instruction") or "").strip() or \
        "Read these files, find any errors, make them work, carry out any notes written in comments, and clean up unused and meaningless code."
    error_text = (req.get("errorText") or "").strip()
    shots = [s for s in (req.get("screenshots") or []) if valid_shot(s)][:MAX_SHOTS]
    files = [os.path.realpath(p) for p in (req.get("files") or [])]
    cleanup = bool(req.get("cleanup", True))
    explain = bool(req.get("explain", True))
    run_tests_wanted = bool(req.get("runTests", True))
    run_program = bool(req.get("runProgram", False))
    use_docker = bool(req.get("useDocker", False))
    use_memory = bool(req.get("useMemory", True))
    depth = str(req.get("depth") or "auto").lower()
    if depth not in DEPTH_TEXT:
        depth = "auto"
    speed = str(req.get("speed") or DEFAULT_SPEED).lower()
    if speed not in SPEED_PROFILES:
        speed = DEFAULT_SPEED
    level_choice = str(req.get("level") or "auto").lower()
    level = effective_level(level_choice, user_text + " " + error_text)

    if not api_key:
        raise ValueError("Enter your Gemini API key.")
    if not files:
        raise ValueError("Browse and choose at least one file first.")
    for p in files:
        if not os.path.isfile(p):
            raise ValueError(f"File not found: {p}")

    say("Reading your files", "read")
    CALLS["n"] = 0
    CALLS["model"] = ""
    selected = set(files)
    root = os.path.realpath(os.path.commonpath([os.path.dirname(p) for p in files]))
    deadline = time.time() + TIME_BUDGET
    allow_create = wants_new_file(user_text)

    original, crlf = {}, {}
    for p in files:
        try:
            text = read_text(p)
        except UnicodeDecodeError:
            raise ValueError(f"Not a text file, cannot edit: {p}")
        crlf[p] = "\r\n" in text
        original[p] = text.replace("\r\n", "\n")
    if sum(len(v) for v in original.values()) > MAX_INPUT_CHARS:
        raise ValueError("Too much code for one analysis. Select fewer files.")

    named = mentioned_targets(user_text, files)
    if len(named) == 1:
        target_path = named[0]
    elif not named and len(files) == 1:
        target_path = files[0]
    else:
        target_path = None
    target_code = original.get(target_path, "") if target_path else ""

    # The menu wins when it is not set to Auto. Otherwise RepoFixer reads the words: fix words keep the
    # working code, anything else starts from scratch.
    picked = str(req.get("intent") or "auto").strip().lower()
    if picked in INTENTS:
        forced_intent, forced_reason = picked, "you chose it in the menu"
    else:
        forced_intent, forced_reason = decide_intent(user_text, target_path, target_code, bool(named))
        forced_reason += " (decided by RepoFixer's rules)"

    notes, log = [], []
    log.append(f"Intent: {INTENT_LABELS[forced_intent]}. {forced_reason}")
    log.append(f"Speed setting: {speed}. Gemini thinks for at most "
               f"{SPEED_PROFILES[speed]['thinking'] if SPEED_PROFILES[speed]['thinking'] >= 0 else 'as long as it needs'} "
               f"tokens before it writes.")
    if level_choice in ("simple", "advanced"):
        level_reason = "you chose it"
    elif level == "advanced":
        level_reason = "your request asks for high-level, complicated or function-based code"
    else:
        level_reason = "your request asks for basic code"
    log.append(f"Code level used: {level} ({level_reason}). Only the new code is checked against this level.")
    for name in unselected_mentions(user_text, files):
        notes.append(f"You named '{name}' but did not select it. Browse it and select it, "
                     "or say 'new file' if you want RepoFixer to create it.")

    instruction = user_text
    note_lines = []
    for p in files:
        for line_no, body in find_notes(p, original[p]):
            note_lines.append(f"- {rel(root, p)} line {line_no}: \"{body}\"")
    if note_lines:
        instruction += ("\n\nNOTES FOUND IN THE CODE (each is an instruction written in a comment. Carry each one out, "
                        "then remove or update that comment, and list it under notes_done):\n" + "\n".join(note_lines))
        log.append(f"Found {len(note_lines)} plain-English note(s) inside the code comments.")

    images, copies = build_images(req.get("images") or [], root)
    target = target_text(user_text, files, root)
    memory = memory_block() if use_memory else ""
    if memory:
        log.append("Used earlier requests from this conversation as background.")

    working = dict(original)
    created = set()
    replaced = set()
    reasons, purposes, removals = {}, [], []
    meta = {"understood": [], "summary": "", "steps": [], "questions": [], "error": None, "notes_done": []}
    spec_items = []
    final_problems = []
    unresolved = []
    chosen_intent, chosen_reason = forced_intent, forced_reason
    replace_file = target_path

    specs = []
    if run_tests_wanted:
        found, test_notes = project_test_specs(root)
        specs += found
        log += test_notes
        if not found and not test_notes:
            log.append("No test command was found in this project, so no tests were run.")
    if run_program:
        entry = pick_entry(files, root, use_docker)
        if entry:
            specs.append(entry)
        else:
            log.append("Run program: none of the selected files is a runnable program type.")

    baseline = {}
    if specs:
        say("Recording the test baseline", "read")
        baseline = run_checks(root, {}, specs, use_docker)
    active = []
    for s in specs:
        b = baseline.get(s["id"], {"ran": False, "note": "not run", "failing": set()})
        if b["ran"]:
            active.append(s)
            n = len(b["failing"])
            log.append(f"{s['label']}: {n} failing before any change (baseline)." if n
                       else f"{s['label']}: passing before any change (baseline).")
            if b.get("note"):
                log.append(f"{s['label']}: {b['note']}.")
        else:
            log.append(f"{s['label']} not run: {b.get('note') or 'unavailable'}.")

    def now_files():
        names = list(files) + [p for p in sorted(created) if p not in selected]
        return [(rel(root, p), working[p]) for p in names]

    def prior(p):
        return "" if p in replaced else original.get(p, "")

    def style_feedback():
        fb = []
        for p in changed_map(working, original, created):
            for v in style_violations(p, working[p], prior(p), level):
                fb.append(f"{rel(root, p)}: {v}. The code level is SIMPLE, so write plain statements "
                          "with no functions, classes or try blocks.")
        return fb

    def checks_feedback(label):
        if not active:
            return []
        changes = changed_map(working, original, created)
        if not changes:
            return []
        say("Running your tests on a temporary copy", "check")
        res = run_checks(root, changes, active, use_docker)
        fb = []
        for s in active:
            r = res.get(s["id"], {"ran": False, "note": "not run", "failing": set(), "tail": ""})
            if not r["ran"]:
                log.append(f"{label}: {s['label']} could not run ({r.get('note') or 'unavailable'}).")
                continue
            new = sorted(r["failing"] - baseline[s["id"]]["failing"])
            if not new:
                log.append(f"{label}: {s['label']} shows no new problems.")
                continue
            log.append(f"{label}: {s['label']} reports {len(new)} new problem(s).")
            fb += [f"{s['label']} newly failing: {t}" for t in new]
            fb.append(f"{s['label']} output (end):\n{r['tail']}")
        return fb

    first_intent_text = intent_block(forced_intent, forced_reason, "set by RepoFixer")
    prompt = build_prompt(instruction, error_text, len(shots), images, now_files(), cleanup, explain,
                          allow_create, target, memory, depth, level, first_intent_text)
    parts = make_parts(prompt, shots)
    rounds_used = 0

    for rnd in range(1, MAX_ROUNDS + 1):
        if time.time() > deadline:
            unresolved.append("The time budget ran out before the work was finished.")
            break
        rounds_used = rnd
        say(f"Deciding what you mean and writing the code (round {rnd} of {MAX_ROUNDS})", "think")
        data = parse_model_json(call_gemini(api_key, parts, say, speed))

        if rnd == 1:
            meta["understood"] = understood_list(data.get("understood"))
            meta["summary"] = str(data.get("summary", ""))
            meta["steps"] = data.get("steps") or []
            meta["error"] = data.get("error_analysis") or None
            meta["questions"] = [str(q).strip() for q in (data.get("questions") or []) if str(q).strip()]
            spec_items = list(data.get("spec") or [])
        else:
            spec_items = list(data.get("spec") or []) or spec_items
            meta["steps"] += data.get("steps") or []

        if chosen_intent == "explain":
            # A question never changes the files: discard anything the model proposed and stop.
            working.clear()
            working.update(original)
            created.clear()
            replaced.clear()
            final_problems = []
            spec_items = []
            log.append("Question only: no code was changed.")
            break

        meta["notes_done"] += data.get("notes_done") or []
        removals += data.get("removals") or []
        for check in data.get("self_check") or []:
            if str(check).strip():
                log.append(f"Self-check (round {rnd}): {short(check, 180)}")

        prefetch(collect_queries(data))
        allow_now = allow_create or chosen_intent == "project"
        problems = apply_edits(data, working, created, root, selected, reasons, purposes, notes, allow_now)
        rw_problems, rw_done = apply_rewrites(data, working, root, replaced, purposes, notes)
        problems = [(t, m) for t, m in problems if t not in rw_done] + rw_problems
        final_problems = problems
        say("Checking syntax, code level, intent and requirements", "check")
        blocking = blocking_errors(working, original, created, root)
        spec_res = spec_check(spec_items, working, root)
        failed_spec = [r for r in spec_res if not r["passed"]]
        level_fb = style_feedback()
        intent_fb = intent_feedback(chosen_intent, working, original, created, replaced, target_path, root)

        feedback = [f"{rel(root, p)}: {m}" for p, m in problems]
        feedback += [f"Requirement not met ({r['request']}): {r['why']}" for r in failed_spec]
        feedback += [f"{rel(root, p)}: {m}. Repair the structure so the whole file is valid." for p, m in blocking.items()]
        feedback += level_fb
        feedback += intent_fb
        log.append(f"Round {rnd}: {len(data.get('edits') or [])} edit(s), {len(data.get('rewrites') or [])} rewrite(s), "
                   f"{len(problems)} problem(s) with the changes, {len(failed_spec)} requirement(s) not met, "
                   f"{len(blocking)} syntax problem(s), {len(level_fb)} code-level problem(s), "
                   f"{len(intent_fb)} intent problem(s).")
        if chosen_intent == "replace" and replace_file and replace_file not in replaced:
            # The main answer did not write the complete new program. The dedicated step below does it.
            break
        if not feedback:
            feedback = checks_feedback(f"Round {rnd}")
        if not feedback:
            log.append("Every requirement is met and no new test or syntax problem was found.")
            break
        if rnd < MAX_ROUNDS:
            parts = make_parts(build_repair_prompt(
                instruction, images, now_files(), feedback, cleanup, explain, allow_create, target, depth, level,
                intent_block(chosen_intent, chosen_reason, "chosen for this request")), shots)
            continue
        unresolved += feedback
        break

    if chosen_intent == "replace" and replace_file and replace_file not in replaced:
        say("Writing the complete new program, because the old code must be replaced", "write")
        try:
            content, summary = direct_replace(api_key, user_text, rel(root, replace_file),
                                              original[replace_file], level, say, speed)
            if content.strip():
                working[replace_file] = content.replace("\r\n", "\n")
                replaced.add(replace_file)
                final_problems = [(t, m) for t, m in final_problems if t != replace_file]
                purposes.append({"file": rel(root, replace_file),
                                 "text": summary or "complete new program written"})
                log.append("Replace: the complete new program was written in a dedicated step.")
            else:
                log.append("Replace: the dedicated step returned an empty program.")
        except Exception as e:
            log.append(f"Replace step could not finish: {short(e, 160)}")
        if replace_file not in replaced:
            # Never leave a half-replaced file: keep the old code exactly as it was.
            working[replace_file] = original[replace_file]
            final_problems = [(t, m) for t, m in final_problems if t != replace_file]
            unresolved.append("The old code was kept, because the complete new program could not be written. "
                              "Click Analyze again.")

    cleanup_notes = []
    if cleanup and chosen_intent in ("replace", "project"):
        say("Looking for unused code in the new files", "check")
        new_py = [p for p in working if p.endswith(".py") and (p in created or p in replaced)]
        if new_py:
            usage = other_python_texts(root, selected)
            for p in working:
                if p.endswith(".py"):
                    usage[p] = working[p]
            used = collect_used_names(usage.values())
            candidate = dict(working)
            cand_removals = []
            for p in new_py:
                new_text, names = remove_unused_python(working[p], used)
                if names and py_parses(new_text):
                    candidate[p] = new_text
                    for n in names:
                        cand_removals.append({"file": rel(root, p), "what": n,
                                              "why": "unused, nothing in the project uses it"})
            if cand_removals:
                keep = True
                if active:
                    res = run_checks(root, changed_map(candidate, original, created), active, use_docker)
                    for s in active:
                        r = res.get(s["id"], {"ran": False, "failing": set()})
                        if r["ran"] and (r["failing"] - baseline[s["id"]]["failing"]):
                            keep = False
                    if not keep:
                        cleanup_notes.append("Removing unused code caused a new check failure, so it was kept.")
                if keep:
                    working.update(candidate)
                    removals += cand_removals

    if cleanup:
        log.append(f"Clean up: {len(removals)} removal(s) listed (waste lines, unused code or meaningless text).")

    say("Looking for packages you need to install", "check")
    install_cmds = []
    for p in working:
        if not working[p]:
            continue
        for cmd in missing_packages_for(p, working[p], root):
            if cmd not in install_cmds:
                install_cmds.append(cmd)
    for cmd in install_cmds:
        if cmd.startswith(("pip ", "npm ", "go ", "cargo ", "gem ", "composer ")):
            notes.append(f"Run this in your terminal: {cmd}")
        else:
            notes.append(cmd)

    for p in sorted(replaced):
        if p in original and p not in created:
            notes.append(f"{rel(root, p)} was rewritten. Its old version is kept in the backup folder when you click Apply.")
            if chosen_intent == "replace":
                removals.append({"file": rel(root, p), "what": "the previous program in this file",
                                 "why": "you asked for something new, so it replaced the old program"})

    notes += cleanup_notes
    notes.insert(0, f"Gemini calls used in this Analyze: {CALLS['n']}.")
    if unresolved:
        notes.insert(1, "Still open: " + " | ".join(short(x, 200) for x in unresolved[:4]))

    say("Final checks", "check")
    final_spec = spec_check(spec_items, working, root)
    blocking = blocking_errors(working, original, created, root)

    # Links are checked all at the same time, so a slow site does not hold up the others.
    link_jobs = []
    for p in working:
        base = set() if p in created else set(LINK_RE.findall(original.get(p, "")))
        for u in dict.fromkeys(LINK_RE.findall(working[p])):
            if u not in base:
                link_jobs.append((p, u))
    link_jobs = link_jobs[:6]
    link_msgs = {}
    if link_jobs:
        say("Checking the links in your code", "check")
        with ThreadPoolExecutor(max_workers=6) as ex:
            issues = list(ex.map(check_link, [u for _, u in link_jobs]))
        for (p, u), issue in zip(link_jobs, issues):
            if issue:
                link_msgs.setdefault(p, []).append(f"Link may not open ({short(u, 80)}): {issue}.")

    planned = []
    for p in working:
        is_new = p in created
        changed = True if is_new else working[p] != original[p]
        msgs = [m for pp, m in final_problems if pp == p]
        status_now, check_msg = check_file(p, working[p], root)
        if p in blocking:
            msgs.append(f"Not written, because the change would break it: {blocking[p]}.")
        elif status_now == "failed" and not is_new:
            msgs.append(f"This file already had a problem before ({check_msg}). RepoFixer did not make it worse.")
        msgs += [f"Code level {level}: {v}" for v in style_violations(p, working[p], prior(p), level)]
        msgs += link_msgs.get(p, [])
        if not changed and not msgs:
            continue

        content = working[p]
        if not is_new and crlf.get(p):
            content = content.replace("\n", "\r\n")

        if is_new:
            diff = [f"+{line}" for line in working[p].split("\n")]
        elif changed:
            diff = list(difflib.unified_diff(original[p].split("\n"), working[p].split("\n"),
                                             "before", "after", n=3, lineterm=""))[2:]
        else:
            diff = []

        planned.append({
            "path": p, "display": rel(root, p),
            "kind": "create" if is_new else "modify",
            "changed": changed,
            "original": None if is_new else original[p],
            "content": content,
            "messages": msgs,
            "check": status_now,
            "checkNote": f"{category_of(p)} file: {check_msg}",
            "diff": diff,
            "writable": changed and p not in blocking,
        })

    final_intent = chosen_intent or "replace"
    if use_memory:
        try:
            changed_names = [c["display"] for c in planned if c["changed"]]
            remember_request(user_text, meta["understood"], changed_names,
                             f"[{final_intent}] " + (meta["summary"] or "analysed, not yet applied"))
        except OSError:
            pass

    token = uuid.uuid4().hex
    with PENDING_LOCK:
        PENDING[token] = {"root": root, "changes": planned, "copies": copies}

    return {
        "token": token,
        "root": root,
        "filesRead": len(files),
        "imagesAttached": len(images),
        "screenshotsRead": len(shots),
        "roundsUsed": rounds_used,
        "geminiCalls": CALLS["n"],
        "intent": final_intent,
        "intentLabel": INTENT_LABELS.get(final_intent, ""),
        "intentReason": chosen_reason,
        "intentNote": INTENT_NOTES.get(final_intent, ""),
        "understood": meta["understood"],
        "error": meta["error"],
        "questions": meta["questions"],
        "notesDone": meta["notes_done"],
        "notes": notes,
        "log": log,
        "summary": meta["summary"],
        "steps": meta["steps"],
        "purposes": purposes,
        "removals": removals,
        "spec": final_spec,
        "copies": [c["display"] for c in copies],
        "changes": [{
            "display": c["display"], "kind": c["kind"], "changed": c["changed"],
            "writable": c["writable"], "messages": c["messages"],
            "check": c["check"], "checkNote": c["checkNote"], "diff": c["diff"], "content": c["content"],
        } for c in planned],
    }


# ---------------------------------------------------------------- background jobs

def run_job(job_id, req):
    def emit(msg=None, stage=None, chars=None):
        with JOBS_LOCK:
            job = JOBS[job_id]
            if stage:
                job["stage"] = stage
            if chars is not None:
                job["chars"] = chars
            if msg:
                job["progress"].append(msg)
                del job["progress"][:-40]

    try:
        result = analyze(req, emit)
        with JOBS_LOCK:
            JOBS[job_id].update(state="done", result=result, stage="finish")
    except Exception as e:
        with JOBS_LOCK:
            JOBS[job_id].update(state="error", stage="error",
                                error=redact(e, req.get("apiKey", "")) or "Analysis failed.")


def start_job(req):
    job_id = uuid.uuid4().hex
    with JOBS_LOCK:
        for old in list(JOBS)[:-8]:
            JOBS.pop(old, None)
        JOBS[job_id] = {"state": "running", "stage": "read", "chars": 0, "progress": ["Starting"],
                        "result": None, "error": None, "started": time.time()}
    key = str(req.get("apiKey") or "").strip()
    if key:
        # Fetch the list of models while the files are being read, so the first call starts sooner.
        threading.Thread(target=available_models, args=(key,), daemon=True).start()
    threading.Thread(target=run_job, args=(job_id, req), daemon=True).start()
    return job_id


def job_status(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return None
        out = {"state": job["state"], "stage": job.get("stage", ""), "chars": job.get("chars", 0),
               "progress": list(job["progress"]), "started": job.get("started", 0)}
        if job["state"] == "done":
            out["result"] = job["result"]
        if job["state"] == "error":
            out["error"] = job["error"]
        return out


# ---------------------------------------------------------------- apply (instant, no AI call)

def apply(req):
    token = req.get("token")
    with PENDING_LOCK:
        plan = PENDING.pop(token, None)
    if plan is None:
        raise ValueError("This analysis was already applied or expired. Click Analyze again.")

    root = plan["root"]
    backup_dir = os.path.join(root, BACKUP_DIR_NAME, datetime.now().strftime("%Y%m%d-%H%M%S"))
    used_backup = False
    results = []

    for c in plan["copies"]:
        res = {"path": c["display"], "status": "", "messages": []}
        try:
            if os.path.exists(c["dst"]):
                res["status"] = "no change needed"
            else:
                os.makedirs(os.path.dirname(c["dst"]), exist_ok=True)
                shutil.copy2(c["src"], c["dst"])
                res["status"] = "copied"
        except OSError as e:
            res["status"] = f"failed: {e}"
        results.append(res)

    for ch in plan["changes"]:
        res = {"path": ch["display"], "status": "", "messages": ch["messages"]}
        if not ch["changed"]:
            res["status"] = "no change needed"
        elif not ch["writable"]:
            res["status"] = "skipped"
        else:
            target = ch["path"]
            try:
                if ch["kind"] == "modify":
                    if not os.path.isfile(target):
                        raise ValueError("the file no longer exists")
                    if read_text(target).replace("\r\n", "\n") != ch["original"]:
                        raise ValueError("the file changed after analysis; click Analyze again")
                    backup_path = os.path.join(backup_dir, rel(root, target))
                    os.makedirs(os.path.dirname(backup_path), exist_ok=True)
                    shutil.copy2(target, backup_path)
                    used_backup = True
                    res["status"] = "updated"
                else:
                    if os.path.exists(target):
                        raise ValueError("the file already exists")
                    res["status"] = "created"
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "w", encoding="utf-8", newline="") as f:
                    f.write(ch["content"])
            except (OSError, ValueError) as e:
                res["status"] = f"failed: {e}"
        results.append(res)

    return {"results": results, "backup": backup_dir if used_backup else None}


# ---------------------------------------------------------------- frontend

HTML_CONTENT = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>RepoFixer __VERSION__</title>
<style>
  :root {
    --bg0:#03050c; --bg1:#0a1030; --bg2:#121a44; --bg3:#1c1250;
    --glass:rgba(255,255,255,0.055); --glass-strong:rgba(255,255,255,0.09);
    --border:rgba(255,255,255,0.11); --border-strong:rgba(255,255,255,0.20);
    --accent:#7c8cff; --accent2:#a78bfa; --accent3:#22d3ee;
    --text:#eef1fb; --muted:#9aa3c7; --ok:#34d399; --warn:#fbbf24; --bad:#f87171;
  }
  * { box-sizing:border-box; margin:0; padding:0; }
  html { background:var(--bg0); }
  body {
    font-family:"Segoe UI",system-ui,-apple-system,sans-serif; color:var(--text); min-height:100vh; padding:32px 18px;
    position:relative; overflow-x:hidden;
    background:
      radial-gradient(1200px 700px at 8% -12%, #6366f152, transparent 62%),
      radial-gradient(900px 640px at 98% -4%, #06b6d445, transparent 60%),
      radial-gradient(1000px 780px at 55% 118%, #a855f746, transparent 62%),
      radial-gradient(700px 480px at 40% 45%, #3b82f618, transparent 70%),
      linear-gradient(165deg, var(--bg0) 0%, var(--bg1) 42%, var(--bg2) 74%, var(--bg3) 100%);
    background-attachment:fixed;
  }
  .bg-orb { position:fixed; border-radius:50%; filter:blur(70px); pointer-events:none; z-index:0; opacity:.5;
    animation:drift 28s ease-in-out infinite alternate; }
  .bg-orb.o1 { width:560px; height:560px; background:#6366f1; top:-200px; left:-150px; }
  .bg-orb.o2 { width:480px; height:480px; background:#22d3ee; top:34%; right:-170px; opacity:.35; animation-duration:34s; animation-delay:-8s; }
  .bg-orb.o3 { width:540px; height:540px; background:#c084fc; bottom:-240px; left:32%; opacity:.32; animation-duration:40s; animation-delay:-14s; }
  @keyframes drift { from { transform:translate3d(0,0,0) scale(1); } to { transform:translate3d(45px,-35px,0) scale(1.08); } }
  body::before {
    content:""; position:fixed; inset:0; pointer-events:none; z-index:0;
    background-image:radial-gradient(rgba(255,255,255,.07) 1px, transparent 1px);
    background-size:26px 26px;
    -webkit-mask-image:radial-gradient(ellipse at 50% 30%, #000 25%, transparent 80%);
            mask-image:radial-gradient(ellipse at 50% 30%, #000 25%, transparent 80%);
  }
  @media (prefers-reduced-motion: reduce) { .bg-orb { animation:none; } }
  .wrap { max-width:1400px; margin:0 auto; display:flex; flex-direction:column; gap:20px; position:relative; z-index:1; }
  header { display:flex; align-items:center; justify-content:space-between; gap:14px; flex-wrap:wrap;
    padding:14px 18px; border-radius:18px;
    background:linear-gradient(180deg,rgba(255,255,255,.085),rgba(255,255,255,.03));
    border:1px solid var(--border); backdrop-filter:blur(16px) saturate(140%);
    box-shadow:0 20px 50px #00000050, inset 0 1px 0 #ffffff1a; }
  .brand { display:flex; align-items:center; gap:14px; }
  .logo { width:44px; height:44px; border-radius:14px; display:grid; place-items:center; font-weight:800; letter-spacing:.5px; color:#fff;
    background:linear-gradient(135deg,var(--accent),var(--accent2) 55%,var(--accent3)); box-shadow:0 10px 30px #7c8cff66, inset 0 1px 0 #ffffff55; }
  h1 { font-size:22px; font-weight:700; letter-spacing:.2px; }
  .sub { color:var(--muted); font-size:13px; margin-top:3px; }
  .pill { font-size:12px; color:#cdd3f0; border:1px solid var(--border-strong); border-radius:999px; padding:7px 14px;
    background:linear-gradient(135deg,#7c8cff1f,#22d3ee14); }
  .card { background:linear-gradient(180deg,rgba(255,255,255,.085),rgba(255,255,255,.03)); border:1px solid var(--border);
    border-radius:20px; padding:22px; backdrop-filter:blur(16px) saturate(140%);
    box-shadow:0 24px 60px #00000055, inset 0 1px 0 #ffffff1a; }
  .setup { display:grid; grid-template-columns:minmax(0,1.1fr) minmax(0,1fr); gap:26px; }
  @media (max-width:900px) { .setup { grid-template-columns:1fr; } }
  .card h2 { font-size:11px; text-transform:uppercase; letter-spacing:1.4px; color:var(--muted); margin-bottom:16px;
    display:flex; align-items:center; gap:10px; }
  .card h2::after { content:""; flex:1; height:1px; background:linear-gradient(90deg,var(--border-strong),transparent); }
  label { display:block; font-size:12px; color:#b9c0dd; margin:16px 0 7px; letter-spacing:.2px; }
  label:first-of-type { margin-top:0; }
  input[type=password], textarea, select { width:100%; padding:12px 14px; border-radius:12px; background:rgba(4,8,20,.72); color:var(--text);
    border:1px solid var(--border); font:inherit; font-size:14px; transition:border-color .2s, box-shadow .2s; }
  textarea { resize:vertical; min-height:96px; line-height:1.55; }
  input:focus, textarea:focus, select:focus { outline:none; border-color:var(--accent); box-shadow:0 0 0 4px #7c8cff26; }
  .hint { font-size:12px; color:var(--muted); margin-top:7px; line-height:1.55; }
  .check-row { display:flex; align-items:flex-start; gap:10px; font-size:13px; color:#b9c0dd; margin-top:11px; cursor:pointer; line-height:1.55; }
  .check-row input { accent-color:var(--accent); width:17px; height:17px; margin-top:2px; }
  .btn { padding:10px 17px; border:1px solid var(--border-strong); border-radius:12px; cursor:pointer; font-weight:600; font-size:13px;
    color:var(--text); background:var(--glass-strong); transition:transform .15s, border-color .2s, box-shadow .2s; }
  .btn:hover { border-color:var(--accent); transform:translateY(-1px); }
  .btn:active { transform:translateY(0); }
  .btn:disabled { opacity:.42; cursor:not-allowed; transform:none; }
  .btn.primary { color:#fff; border:none; background:linear-gradient(135deg,var(--accent),var(--accent2));
    box-shadow:0 10px 26px #7c8cff55, inset 0 1px 0 #ffffff40; }
  .btn.ok { color:#03130c; border:none; background:linear-gradient(135deg,#6ee7b7,#10b981);
    box-shadow:0 10px 26px #34d39955, inset 0 1px 0 #ffffff60; }
  .btn.ok.ready { animation:readyPulse 1.2s ease-in-out 4; }
  @keyframes readyPulse { 0%,100% { transform:scale(1); } 50% { transform:scale(1.06); box-shadow:0 0 0 10px #34d39926, 0 10px 26px #34d39988; } }
  .toolbar { display:flex; gap:9px; flex-wrap:wrap; }
  .files { display:flex; flex-direction:column; gap:7px; margin-top:12px; max-height:170px; overflow-y:auto; }
  .file { display:flex; align-items:center; justify-content:space-between; gap:10px; padding:8px 11px; border-radius:10px;
    background:rgba(4,8,20,.72); border:1px solid var(--border); font-family:Consolas,monospace; font-size:12px; color:#cfd6ff; }
  .file span { word-break:break-all; }
  .file button { background:none; border:none; color:var(--bad); cursor:pointer; font-size:17px; line-height:1; }
  .empty { color:var(--muted); font-size:13px; padding:9px 0; }
  .shots { display:flex; gap:9px; flex-wrap:wrap; margin-top:11px; }
  .shot { position:relative; width:124px; border:1px solid var(--border); border-radius:10px; overflow:hidden; background:rgba(4,8,20,.72); }
  .shot img { display:block; width:100%; height:82px; object-fit:cover; }
  .shot button { position:absolute; top:5px; right:5px; background:#000b; color:#fff; border:none; border-radius:7px; padding:2px 8px; cursor:pointer; }
  .shot small { display:block; padding:5px 7px; font-size:10px; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .paste-zone { margin-top:11px; padding:13px; border:1px dashed #7c8cff99; border-radius:12px; font-size:12px; color:#b9c0dd;
    text-align:center; background:linear-gradient(135deg,#7c8cff0d,#22d3ee08); }
  .row { display:flex; align-items:center; justify-content:space-between; gap:12px; margin-top:18px; flex-wrap:wrap; }
  .status { font-size:13px; color:var(--muted); min-height:20px; display:flex; align-items:center; line-height:1.5; }
  .status.err { color:#fca5a5; } .status.ok { color:var(--ok); }
  .spinner { display:none; width:15px; height:15px; min-width:15px; border-radius:50%; margin-right:9px; border:2px solid #ffffff20;
    border-top-color:var(--accent3); animation:spin .8s linear infinite; }
  .busy .spinner { display:inline-block; } @keyframes spin { to { transform:rotate(360deg); } }

  /* progress panel */
  .progress { transition:border-color .4s, box-shadow .4s; }
  .progress.working { border-color:#7c8cff55; }
  .progress.finished { border-color:#34d39966; box-shadow:0 0 0 1px #34d39933, 0 24px 60px #00000055, 0 0 46px #34d39930; }
  .progress.failed { border-color:#f8717166; }
  .p-head { display:flex; justify-content:space-between; align-items:center; gap:12px; margin-bottom:14px; flex-wrap:wrap; }
  .p-title { font-size:15px; font-weight:700; }
  .progress.finished .p-title { color:#a7f3d0; }
  .progress.failed .p-title { color:#fca5a5; }
  .p-time { font-family:Consolas,monospace; font-size:13px; color:var(--muted); }
  .p-steps { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:8px; }
  .p-step { display:flex; align-items:center; gap:8px; font-size:12px; color:var(--muted); padding:9px 10px; border-radius:12px;
    background:rgba(4,8,20,.6); border:1px solid var(--border); transition:all .3s; min-width:0; }
  .p-dot { width:14px; height:14px; min-width:14px; border-radius:50%; border:2px solid #ffffff30; box-sizing:border-box; transition:all .3s; }
  .p-step.active { color:#fff; border-color:#7c8cff88; }
  .p-step.active .p-dot { border-color:var(--accent3); border-top-color:transparent; animation:spin .8s linear infinite; }
  .p-step.done { color:#a7f3d0; border-color:#34d39955; }
  .p-step.done .p-dot { background:var(--ok); border-color:var(--ok); animation:none; }
  .progress.failed .p-step.done .p-dot { background:var(--bad); border-color:var(--bad); }
  .p-bar { height:10px; margin-top:16px; border-radius:999px; background:rgba(4,8,20,.8); border:1px solid var(--border); overflow:hidden; }
  .p-fill { height:100%; width:0%; border-radius:999px; background:linear-gradient(90deg,var(--accent),var(--accent3),var(--accent));
    background-size:200% 100%; transition:width .6s ease; }
  .progress.working .p-fill { animation:shimmer 1.4s linear infinite; }
  .progress.finished .p-fill { background:linear-gradient(90deg,#6ee7b7,#10b981); animation:none; }
  .progress.failed .p-fill { background:var(--bad); animation:none; }
  @keyframes shimmer { from { background-position:200% 0; } to { background-position:-200% 0; } }
  .p-detail { font-size:12px; color:var(--muted); margin-top:11px; line-height:1.55; word-break:break-word; }

  /* toast */
  .toast { position:fixed; right:22px; bottom:22px; z-index:50; max-width:380px; padding:14px 16px; border-radius:14px;
    background:linear-gradient(135deg,#064e3b,#065f46); border:1px solid #34d39966; color:#d1fae5; font-size:13px; line-height:1.5;
    box-shadow:0 20px 50px #00000080; transform:translateY(20px); opacity:0; transition:all .35s ease; pointer-events:none; }
  .toast.show { transform:translateY(0); opacity:1; }

  .cols { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr) minmax(0,1.35fr); gap:18px; align-items:start; }
  @media (max-width:1100px) { .cols { grid-template-columns:1fr; } }
  @media (max-width:700px) { .p-steps { grid-template-columns:repeat(2,minmax(0,1fr)); } }
  .col { background:linear-gradient(180deg,rgba(255,255,255,.085),rgba(255,255,255,.03)); border:1px solid var(--border); border-radius:20px;
    padding:20px; min-width:0; backdrop-filter:blur(16px) saturate(140%); box-shadow:0 24px 60px #00000055;
    position:relative; overflow:hidden; }
  .col::before { content:""; position:absolute; left:0; right:0; top:0; height:3px; }
  .col.c-problem::before { background:linear-gradient(90deg,var(--bad),#fb7185); }
  .col.c-fix::before { background:linear-gradient(90deg,var(--accent),var(--accent2)); }
  .col.c-result::before { background:linear-gradient(90deg,var(--ok),var(--accent3)); }
  .col h3 { font-size:12px; text-transform:uppercase; letter-spacing:1.3px; color:#d6dbf5; margin-bottom:5px; }
  .col .colsub { font-size:12px; color:var(--muted); margin-bottom:14px; line-height:1.55; }
  .sec-title { font-size:10.5px; text-transform:uppercase; letter-spacing:1.2px; color:var(--muted); margin:16px 0 9px; }
  .sec-title:first-of-type { margin-top:0; }
  .intent { font-size:13px; line-height:1.6; padding:12px 14px; border-radius:14px; margin-bottom:13px;
    border:1px solid #7c8cff40; background:linear-gradient(135deg,#7c8cff1c,#22d3ee0d); color:#e3e7fb; }
  .intent b { display:block; color:#fff; font-size:10.5px; text-transform:uppercase; letter-spacing:.8px; margin-bottom:4px; }
  .intent .intent-note { color:var(--muted); font-size:12px; margin-top:6px; }
  .errbox { border:1px solid #f8717150; background:linear-gradient(135deg,#f8717116,#f8717108); border-radius:14px; padding:15px; }
  .errbox .et { color:#fca5a5; font-weight:700; font-size:15px; margin-bottom:10px; }
  .errbox .er { font-size:13px; line-height:1.6; margin-top:9px; }
  .errbox .er b { display:block; color:#f1f3ff; font-size:10.5px; text-transform:uppercase; letter-spacing:.7px; margin-bottom:3px; }
  .req { border:1px solid var(--border); border-radius:12px; padding:11px 13px; margin-bottom:9px; background:rgba(4,8,20,.6); }
  .req .rq { font-size:12px; color:var(--muted); }
  .req .rm { font-size:13px; line-height:1.55; color:var(--text); margin-top:5px; }
  .questions { border:1px solid #fbbf2455; background:linear-gradient(135deg,#fbbf2414,#fbbf2406); border-radius:14px; padding:13px; margin-bottom:13px; }
  .questions .qtitle { color:var(--warn); font-weight:700; font-size:13px; margin-bottom:7px; }
  .questions .qitem { font-size:13px; line-height:1.55; padding:3px 0; }
  .summary { font-size:13px; line-height:1.65; color:#dfe4fa; }
  .step { border-left:3px solid var(--accent); padding:11px 13px; margin-bottom:11px; background:rgba(4,8,20,.6); border-radius:0 12px 12px 0; }
  .step-title { font-weight:600; font-size:14px; }
  .step-file { font-family:Consolas,monospace; font-size:11px; color:var(--muted); margin-top:3px; word-break:break-all; }
  .step-row { font-size:13px; line-height:1.6; color:#cdd3ec; margin-top:6px; }
  .step-row b { color:#f1f3ff; }
  .purpose { font-size:13px; line-height:1.55; color:#cdd3ec; padding:8px 11px; border-radius:10px; background:#7c8cff17; margin-bottom:7px; }
  .purpose small { display:block; color:var(--muted); font-family:Consolas,monospace; font-size:11px; margin-top:2px; }
  .note-done { font-size:13px; line-height:1.55; color:#cdd3ec; padding:8px 11px; border-radius:10px; background:#34d39917; margin-bottom:7px; }
  .note-done small { display:block; color:var(--muted); font-family:Consolas,monospace; font-size:11px; margin-top:2px; }
  .removal { font-size:13px; color:#fecaca; padding:8px 11px; border-radius:10px; background:#f8717116; margin-bottom:7px; line-height:1.55; word-break:break-word; }
  .removal small { color:var(--muted); display:block; margin-top:2px; }
  .spec { font-size:13px; line-height:1.55; padding:9px 11px; border-radius:10px; margin-bottom:7px; }
  .spec.pass { background:#34d39915; color:#a7f3d0; border:1px solid #34d39922; }
  .spec.fail { background:#f8717115; color:#fecaca; border:1px solid #f8717122; }
  .spec small { display:block; color:var(--muted); font-size:12px; margin-top:3px; }
  .logbox { font-family:Consolas,monospace; font-size:12px; color:#b4bfff; background:rgba(3,6,16,.85); border:1px solid var(--border); border-radius:12px; padding:12px; }
  .logbox div { padding:3px 0; }
  .notes { font-size:12px; color:var(--muted); line-height:1.6; margin-top:12px; } .notes div { padding:2px 0; }
  .change { border:1px solid var(--border); border-radius:14px; padding:13px; margin-bottom:13px; background:rgba(4,8,20,.6); }
  .change-head { display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; }
  .badges { display:flex; gap:6px; flex-wrap:wrap; }
  .path { font-family:Consolas,monospace; font-size:13px; color:#d3dafd; word-break:break-all; }
  .badge { font-size:10.5px; font-weight:700; padding:4px 10px; border-radius:999px; text-transform:uppercase; letter-spacing:.6px; white-space:nowrap; }
  .b-new { background:#34d39922; color:#6ee7b7; } .b-mod { background:#fbbf2422; color:#fcd34d; }
  .b-same, .b-none { background:#8e97b822; color:var(--muted); } .b-err { background:#f8717122; color:#fca5a5; } .b-ok { background:#34d39922; color:#6ee7b7; }
  .checknote { font-size:12px; color:var(--muted); margin-top:7px; }
  .errtxt { font-size:13px; color:#fecaca; margin-top:8px; line-height:1.55; }
  .diff { margin-top:11px; border-radius:10px; background:rgba(3,6,16,.9); border:1px solid var(--border); font-family:Consolas,monospace; font-size:12px; line-height:1.55; max-height:300px; overflow:auto; }
  .diff .ln { white-space:pre; padding:0 11px; }
  .diff .add { background:#0e2e22; color:#8ef5c4; } .diff .del { background:#3a1620; color:#fdaaaa; }
  .diff .hunk { color:#9ec5ff; background:#101a36; } .diff .ctx { color:#8e97b8; }
  .preview-title { font-size:12px; color:var(--muted); margin:13px 0 7px; }
  .preview { width:100%; height:260px; border:1px solid var(--border); border-radius:10px; background:#fff; }
  .applybar { display:flex; align-items:center; justify-content:space-between; gap:12px; margin-top:16px; flex-wrap:wrap; }
  .meta { font-size:12px; color:var(--muted); line-height:1.7; word-break:break-all; }
  .hidden { display:none !important; }
  .result-card { margin-top:0; }
</style>
</head>
<body>
<div class="bg-orb o1"></div>
<div class="bg-orb o2"></div>
<div class="bg-orb o3"></div>
<div class="wrap">
  <header>
    <div class="brand">
      <div class="logo">RF</div>
      <div>
        <h1>RepoFixer</h1>
        <div class="sub">Tell it what you want in any language. Whatever you ask for starts from scratch and replaces the old code. Only fix, debug, error or not working keeps the working code and repairs the broken lines.</div>
      </div>
    </div>
    <div class="pill">Model: __MODEL__ · __VERSION__</div>
  </header>

  <section class="card setup">
    <div>
      <h2>1. Setup</h2>
      <label for="apiKey">Gemini API key</label>
      <input type="password" id="apiKey" placeholder="Paste your key from aistudio.google.com/apikey">

      <label>Files to fix (any supported text or code file)</label>
      <div class="toolbar">
        <button class="btn primary" id="browseFiles">Browse files</button>
        <button class="btn" id="browseFolder">Browse folder</button>
        <button class="btn" id="clearFiles">Clear list</button>
      </div>
      <div class="files" id="fileList"></div>
      <div class="empty" id="fileEmpty">No files yet. Add as many as you need, one browse at a time.</div>

      <label>Error (optional): type it, paste it, or paste a screenshot</label>
      <textarea id="errorText" rows="3"></textarea>
      <div class="paste-zone">Copy a screenshot (Win+Shift+S), click anywhere on this page, and press Ctrl+V.</div>
      <div class="toolbar" style="margin-top:11px">
        <button class="btn" id="attachShot">Attach screenshot</button>
        <button class="btn" id="clearShots">Clear screenshots</button>
      </div>
      <input type="file" id="shotInput" accept="image/png,image/jpeg,image/webp" multiple style="display:none">
      <div class="shots" id="shotList"></div>

      <label>Images (optional)</label>
      <div class="toolbar">
        <button class="btn" id="browseImages">Browse images</button>
        <button class="btn" id="clearImages">Clear images</button>
      </div>
      <div class="files" id="imageList"></div>
      <textarea id="imageLinks" rows="2" placeholder="Or image links, one per line (optional)"></textarea>
      <div class="hint">If you ask for a picture and give none, RepoFixer finds one itself.</div>
    </div>

    <div>
      <h2>2. Instruction and options</h2>
      <label for="instruction">What should RepoFixer do? (any language, typos are fine)</label>
      <textarea id="instruction" rows="5"></textarea>
      <div class="hint">Anything you write starts from scratch: the old code is removed and the complete new program is written. Only fix, debug, error or not working keeps the working code and repairs only the broken lines. To ask a question without changing anything, pick Question only in the menu below.</div>

      <label for="mode">What to do with the existing code?</label>
      <select id="mode">
        <option value="auto" selected>Auto: read my words (fix words keep the code, anything else starts from scratch)</option>
        <option value="replace">Replace: remove the old code and write the new code</option>
        <option value="fix">Fix: keep the working code, change only the broken lines</option>
        <option value="explain">Question only: change nothing</option>
        <option value="project">New file or project: create new files, keep the selected files</option>
      </select>

      <label for="speed">Speed or quality</label>
      <select id="speed">
        <option value="balanced" selected>Balanced: fast and smart (recommended)</option>
        <option value="fast">Fastest: shortest wait, good for small changes</option>
        <option value="best">Best quality: slower, for hard problems</option>
      </select>

      <label for="level">Code level</label>
      <select id="level">
        <option value="auto" selected>Auto: both basic and advanced</option>
        <option value="simple">Simple: basic level coding only</option>
        <option value="advanced">Advanced: advanced level coding</option>
      </select>

      <label for="depth">How much explanation?</label>
      <select id="depth">
        <option value="auto" selected>Auto: short for simple requests, step by step for complicated ones</option>
        <option value="simple">Simple: always short</option>
        <option value="detailed">Detailed: always step by step</option>
      </select>

      <label class="check-row"><input type="checkbox" id="useMemory" checked> Remember our conversation on this computer, so follow-up requests make sense</label>
      <label class="check-row"><input type="checkbox" id="cleanup" checked> Clean up: remove waste lines that do nothing for the program, unused code and meaningless text</label>
      <label class="check-row"><input type="checkbox" id="explain" checked> Add a short explanation comment above each change (in that file's comment syntax)</label>
      <label class="check-row"><input type="checkbox" id="runTests" checked> Run the project's tests on a temporary copy (pytest, npm, go, cargo, Maven, Gradle, .NET)</label>
      <label class="check-row"><input type="checkbox" id="runProgram"> Run my program briefly (up to 10 seconds) on a temporary copy. You will be asked to confirm each time.</label>
      <label class="check-row"><input type="checkbox" id="useDocker"> Use Docker for tests and program runs (no network, memory limit, no need to install compilers). Pytest always runs on this computer.</label>
      <label class="check-row"><input type="checkbox" id="sound" checked> Play a short sound and show a notice when the code is ready</label>

      <div class="row">
        <div class="status" id="status"><span class="spinner"></span><span id="statusText"></span></div>
        <button class="btn primary" id="analyzeBtn">Analyze</button>
      </div>
    </div>
  </section>

  <section id="progress" class="card progress hidden">
    <div class="p-head">
      <div class="p-title" id="pTitle">Working on your code</div>
      <div class="p-time" id="pTime">0.0 s</div>
    </div>
    <div class="p-steps">
      <div class="p-step" data-stage="read"><span class="p-dot"></span><span>Read files</span></div>
      <div class="p-step" data-stage="think"><span class="p-dot"></span><span>Think</span></div>
      <div class="p-step" data-stage="write"><span class="p-dot"></span><span>Write code</span></div>
      <div class="p-step" data-stage="check"><span class="p-dot"></span><span>Check</span></div>
      <div class="p-step" data-stage="finish"><span class="p-dot"></span><span>Ready</span></div>
    </div>
    <div class="p-bar"><div class="p-fill" id="pFill"></div></div>
    <div class="p-detail" id="pDetail"></div>
  </section>

  <div id="emptyPlan" class="card empty">Run Analyze to see three parts: the problem, the fix, and the result.</div>

  <section id="plan" class="cols hidden">
    <div class="col c-problem">
      <h3>1. The problem</h3>
      <div class="colsub">What you asked for, understood exactly, and what was wrong.</div>
      <div id="intentBox" class="intent hidden"></div>
      <div id="errorBox" class="errbox hidden"></div>
      <div id="questions" class="questions hidden"></div>
      <div class="sec-title">What you asked for, understood</div>
      <div id="understood"></div>
    </div>

    <div class="col c-fix">
      <h3>2. The fix</h3>
      <div class="colsub">Each step in order, what each new piece does, and any notes from the code that were carried out.</div>
      <div class="sec-title">Summary</div>
      <div class="summary" id="summary"></div>
      <div class="sec-title">Steps</div>
      <div id="steps"></div>
      <div class="sec-title">Notes you wrote in the code, now done</div>
      <div id="notesDone"></div>
      <div class="sec-title">What each new piece does</div>
      <div id="purposes"></div>
      <div class="sec-title">Removed or replaced</div>
      <div id="removals"></div>
    </div>

    <div class="col c-result">
      <h3>3. The result</h3>
      <div class="colsub">Each requirement checked against the real file, then the tests, the syntax checks and the changes.</div>
      <div class="sec-title">Requirements</div>
      <div id="spec"></div>
      <div class="sec-title">Checks run</div>
      <div id="logbox" class="logbox"></div>
      <div class="sec-title">Changed files (red = removed, green = added)</div>
      <div id="changes"></div>
      <div id="notes" class="notes hidden"></div>
      <div class="applybar">
        <div class="meta" id="planMeta"></div>
        <button class="btn ok" id="applyBtn" disabled>Apply changes</button>
      </div>
    </div>
  </section>

  <section class="card result-card hidden" id="resultCard">
    <h2>4. Applied</h2>
    <div id="results"></div>
    <div class="meta" id="resultMeta"></div>
  </section>
</div>

<div id="toast" class="toast"></div>

<script>
  const $ = (id) => document.getElementById(id);
  const apiKey = $('apiKey'), instr = $('instruction'), imageLinks = $('imageLinks'), errorText = $('errorText');
  const analyzeBtn = $('analyzeBtn'), applyBtn = $('applyBtn');
  const statusEl = $('status'), statusText = $('statusText');
  const STAGES = ['read', 'think', 'write', 'check', 'finish'];
  const STAGE_PCT = { read: 10, think: 30, write: 62, check: 86, finish: 100 };
  const STAGE_TITLE = { read: 'Reading your files', think: 'Gemini is thinking', write: 'Writing the code', check: 'Checking the code', finish: 'Ready' };

  let files = JSON.parse(localStorage.getItem('repofixer_files') || '[]');
  let images = JSON.parse(localStorage.getItem('repofixer_images') || '[]');
  let shots = [];
  let plan = null;
  let busy = false;
  let timer = null;
  let startedAt = 0;
  let toastTimer = null;
  apiKey.value = localStorage.getItem('repofixer_key') || '';
  imageLinks.value = localStorage.getItem('repofixer_links') || '';
  errorText.value = localStorage.getItem('repofixer_error') || '';
  $('speed').value = localStorage.getItem('repofixer_speed') || 'balanced';
  $('sound').checked = localStorage.getItem('repofixer_sound') !== 'off';
  $('speed').addEventListener('change', () => localStorage.setItem('repofixer_speed', $('speed').value));
  $('sound').addEventListener('change', () => localStorage.setItem('repofixer_sound', $('sound').checked ? 'on' : 'off'));

  const sleep = (ms) => new Promise(r => setTimeout(r, ms));

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function setStatus(text, kind) {
    statusText.textContent = text;
    statusEl.className = 'status' + (kind ? ' ' + kind : '');
  }

  // Every server call goes through here. Each call is short, so a long analysis
  // never depends on one connection staying open.
  async function api(path, opts) {
    let res;
    try {
      res = await fetch(path, opts);
    } catch (e) {
      throw new Error('Cannot reach RepoFixer on this computer. Keep the terminal running "python repofixer.py", then reload with Ctrl+F5.');
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || ('The server answered with an error (' + res.status + ').'));
    return data;
  }

  // Progress panel: the five steps, the bar, the timer and the finish.
  function resetProgress() {
    const p = $('progress');
    p.classList.remove('working', 'finished', 'failed');
    document.querySelectorAll('.p-step').forEach(s => s.classList.remove('active', 'done'));
    $('pFill').style.width = '0%';
    $('pDetail').textContent = '';
  }
  function setProgressStage(stage, chars, message) {
    const idx = STAGES.indexOf(stage);
    document.querySelectorAll('.p-step').forEach(s => {
      const i = STAGES.indexOf(s.dataset.stage);
      s.classList.toggle('done', idx > -1 && i < idx);
      s.classList.toggle('active', i === idx);
    });
    $('pFill').style.width = (STAGE_PCT[stage] || 8) + '%';
    $('pTitle').textContent = STAGE_TITLE[stage] || 'Working on your code';
    let detail = message || '';
    if (stage === 'write' && chars) detail = Number(chars).toLocaleString() + ' characters written so far';
    $('pDetail').textContent = detail;
  }
  function startTimer() {
    startedAt = Date.now();
    clearInterval(timer);
    timer = setInterval(() => {
      $('pTime').textContent = ((Date.now() - startedAt) / 1000).toFixed(1) + ' s';
    }, 200);
  }
  function stopTimer() { clearInterval(timer); timer = null; }
  function elapsedSeconds() { return (Date.now() - startedAt) / 1000; }

  function showToast(text) {
    const t = $('toast');
    t.textContent = text;
    t.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove('show'), 6000);
  }
  function playChime() {
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      const ctx = new AC();
      [[660, 0], [880, 0.14]].forEach(([freq, t]) => {
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.type = 'sine';
        o.frequency.value = freq;
        g.gain.setValueAtTime(0.0001, ctx.currentTime + t);
        g.gain.exponentialRampToValueAtTime(0.18, ctx.currentTime + t + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + t + 0.35);
        o.connect(g);
        g.connect(ctx.destination);
        o.start(ctx.currentTime + t);
        o.stop(ctx.currentTime + t + 0.4);
      });
      setTimeout(() => ctx.close(), 1000);
    } catch (e) { /* sound is optional */ }
  }
  function notifyReady(seconds, ready) {
    const text = ready
      ? `Code is ready in ${seconds.toFixed(1)} s. ${ready} change(s) waiting for your Apply.`
      : `Finished in ${seconds.toFixed(1)} s. See the result columns.`;
    showToast('✓ ' + text);
    if ($('sound').checked) playChime();
    if (document.hidden && 'Notification' in window && Notification.permission === 'granted') {
      try { new Notification('RepoFixer', { body: text }); } catch (e) { /* not supported here */ }
    }
    if (ready) {
      applyBtn.classList.add('ready');
      setTimeout(() => applyBtn.classList.remove('ready'), 6000);
    }
  }
  function markFinished(seconds) {
    stopTimer();
    const p = $('progress');
    p.classList.remove('working', 'failed');
    p.classList.add('finished');
    document.querySelectorAll('.p-step').forEach(s => { s.classList.remove('active'); s.classList.add('done'); });
    $('pFill').style.width = '100%';
    const ready = readyCount();
    $('pTitle').textContent = ready ? 'Ready: review the result, then click Apply' : 'Finished: no file changes to apply';
    $('pTime').textContent = 'Done in ' + seconds.toFixed(1) + ' s';
    $('pDetail').textContent = (plan && plan.summary) ? plan.summary : '';
    document.title = '✓ Ready · RepoFixer';
    notifyReady(seconds, ready);
  }
  function markFailed(message) {
    stopTimer();
    const p = $('progress');
    p.classList.remove('working', 'finished');
    p.classList.add('failed');
    document.querySelectorAll('.p-step.active').forEach(s => s.classList.remove('active'));
    $('pFill').style.width = '100%';
    $('pTitle').textContent = 'Stopped: see the message below';
    $('pDetail').textContent = message;
    document.title = 'RepoFixer';
  }

  async function waitForJob(jobId) {
    let misses = 0;
    while (true) {
      await sleep(800);
      let job;
      try {
        job = await api('/api/job?id=' + encodeURIComponent(jobId));
        misses = 0;
      } catch (e) {
        misses++;
        if (misses >= 20) throw e;
        setStatus('Reconnecting to RepoFixer... (attempt ' + misses + ')', '');
        continue;
      }
      const last = job.progress && job.progress.length ? job.progress[job.progress.length - 1] : '';
      if (job.state === 'running' && job.stage) setProgressStage(job.stage, job.chars, last);
      if (last) setStatus(last + '...');
      if (job.state === 'done') return job.result;
      if (job.state === 'error') throw new Error(job.error || 'Analysis failed.');
    }
  }

  function readyCount() { return plan ? plan.changes.filter(c => c.writable && c.changed).length : 0; }
  function updateApply() {
    const n = readyCount();
    applyBtn.disabled = busy || n === 0;
    applyBtn.textContent = n ? `Apply ${n} change${n === 1 ? '' : 's'}` : 'Apply changes';
  }
  function setBusy(b) {
    busy = b;
    analyzeBtn.disabled = b;
    analyzeBtn.textContent = b ? 'Working...' : 'Analyze';
    ['browseFiles', 'browseFolder', 'browseImages', 'attachShot'].forEach(id => $(id).disabled = b);
    statusEl.classList.toggle('busy', b);
    updateApply();
  }
  function saveAll() {
    localStorage.setItem('repofixer_files', JSON.stringify(files));
    localStorage.setItem('repofixer_images', JSON.stringify(images));
  }

  function renderList(listId, items, labelFn, onRemove) {
    const list = $(listId);
    list.textContent = '';
    items.forEach((item, i) => {
      const row = el('div', 'file');
      row.appendChild(el('span', '', labelFn(item)));
      const x = el('button', '', '×');
      x.title = 'Remove';
      x.onclick = () => onRemove(i);
      row.appendChild(x);
      list.appendChild(row);
    });
  }
  function renderFiles() {
    $('fileEmpty').classList.toggle('hidden', files.length > 0);
    renderList('fileList', files, p => p, i => { files.splice(i, 1); saveAll(); renderFiles(); });
  }
  function renderImages() {
    renderList('imageList', images, img => 'Image: ' + img.path, i => { images.splice(i, 1); saveAll(); renderImages(); });
  }
  function renderShots() {
    const list = $('shotList');
    list.textContent = '';
    shots.forEach((s, i) => {
      const box = el('div', 'shot');
      const img = document.createElement('img');
      img.src = s.preview;
      box.appendChild(img);
      const x = el('button', '', '×');
      x.onclick = () => { shots.splice(i, 1); renderShots(); };
      box.appendChild(x);
      box.appendChild(el('small', '', s.name));
      list.appendChild(box);
    });
  }

  function addShot(file) {
    return new Promise((resolve) => {
      if (shots.length >= 4) { setStatus('You can attach up to 4 screenshots.', 'err'); return resolve(); }
      if (!/^image\/(png|jpeg|webp)$/.test(file.type)) { setStatus('Use a PNG, JPEG or WEBP screenshot.', 'err'); return resolve(); }
      const reader = new FileReader();
      reader.onload = () => {
        const dataUrl = reader.result;
        shots.push({ mime: file.type, data: dataUrl.split(',')[1],
          name: file.name || ('screenshot-' + (shots.length + 1) + '.png'), preview: dataUrl });
        renderShots();
        setStatus('Screenshot attached. It will be read with your analysis.', 'ok');
        resolve();
      };
      reader.readAsDataURL(file);
    });
  }

  document.addEventListener('paste', async (e) => {
    const items = Array.from((e.clipboardData && e.clipboardData.items) || []);
    const imgs = items.filter(i => i.type.startsWith('image/'));
    if (!imgs.length) return;
    e.preventDefault();
    for (const it of imgs) { const f = it.getAsFile(); if (f) await addShot(f); }
  });

  async function browse(mode) {
    setBusy(true);
    setStatus(mode === 'folder' ? 'Choose a folder in the window that opened...'
            : mode === 'images' ? 'Choose images in the window that opened...'
            : 'Choose files in the window that opened...');
    try {
      const data = await api('/api/browse?mode=' + mode);
      if (mode === 'images') {
        const before = images.length;
        const seen = new Set(images.map(i => i.path));
        data.files.forEach(p => { if (!seen.has(p)) images.push({ type: 'file', path: p }); });
        saveAll(); renderImages();
        const added = images.length - before;
        setStatus(added ? `Added ${added} image(s).` : 'No new images were added.', added ? 'ok' : '');
      } else {
        const before = files.length;
        files = Array.from(new Set(files.concat(data.files)));
        saveAll(); renderFiles();
        const added = files.length - before;
        setStatus(added ? `Added ${added} file(s). Total: ${files.length}.` : 'No new code files were added.', added ? 'ok' : '');
      }
    } catch (err) {
      setStatus(err.message, 'err');
    } finally {
      setBusy(false);
    }
  }

  function renderDiff(lines) {
    const box = el('div', 'diff');
    if (!lines.length) { box.appendChild(el('div', 'ln ctx', 'No text changes.')); return box; }
    lines.forEach(line => {
      let cls = 'ctx';
      if (line.startsWith('@@')) cls = 'hunk';
      else if (line.startsWith('+')) cls = 'add';
      else if (line.startsWith('-')) cls = 'del';
      box.appendChild(el('div', 'ln ' + cls, line));
    });
    return box;
  }

  function renderIntent(data) {
    const box = $('intentBox');
    box.textContent = '';
    if (!data.intent) { box.classList.add('hidden'); return; }
    box.classList.remove('hidden');
    box.appendChild(el('b', '', 'What RepoFixer decided: ' + (data.intentLabel || data.intent)));
    if (data.intentReason) box.appendChild(document.createTextNode(data.intentReason));
    if (data.intentNote) box.appendChild(el('div', 'intent-note', data.intentNote));
  }

  function renderErrorBox(err) {
    const box = $('errorBox');
    box.textContent = '';
    if (!err || !(err.type || err.meaning)) { box.classList.add('hidden'); return; }
    box.classList.remove('hidden');
    box.appendChild(el('div', 'et', 'Error: ' + (err.type || 'Unknown type')));
    [['Where', err.where], ['What it means', err.meaning], ['Why it happened', err.cause], ['How it is fixed', err.fix]]
      .forEach(([k, v]) => {
        if (!v) return;
        const row = el('div', 'er');
        row.appendChild(el('b', '', k));
        row.appendChild(document.createTextNode(v));
        box.appendChild(row);
      });
  }

  function renderUnderstood(list) {
    const box = $('understood');
    box.textContent = '';
    if (!list.length) { box.appendChild(el('div', 'empty', 'No specific requests were identified.')); return; }
    list.forEach(u => {
      const card = el('div', 'req');
      if (u.request) card.appendChild(el('div', 'rq', 'You said: ' + u.request));
      card.appendChild(el('div', 'rm', 'Final result: ' + u.meaning));
      box.appendChild(card);
    });
  }

  function renderSteps(steps) {
    const box = $('steps');
    box.textContent = '';
    if (!steps.length) { box.appendChild(el('div', 'empty', 'No steps were needed.')); return; }
    steps.forEach((s, i) => {
      const card = el('div', 'step');
      card.appendChild(el('div', 'step-title', (i + 1) + '. ' + (s.title || 'Step')));
      if (s.file) card.appendChild(el('div', 'step-file', s.file));
      [['Problem', s.problem], ['Fix', s.fix], ['Why it works', s.why]].forEach(([k, v]) => {
        if (!v) return;
        const row = el('div', 'step-row');
        row.appendChild(el('b', '', k + ': '));
        row.appendChild(document.createTextNode(v));
        card.appendChild(row);
      });
      box.appendChild(card);
    });
  }

  function renderSpec(list) {
    const box = $('spec');
    box.textContent = '';
    if (!list.length) { box.appendChild(el('div', 'empty', 'No requirement checks were recorded.')); return; }
    list.forEach(r => {
      const row = el('div', 'spec ' + (r.passed ? 'pass' : 'fail'), (r.passed ? '✓ ' : '✗ ') + (r.request || 'Requirement'));
      if (r.file) row.appendChild(el('small', '', 'File: ' + r.file));
      row.appendChild(el('small', '', r.why));
      box.appendChild(row);
    });
  }

  function renderPlan(data) {
    plan = data;
    $('emptyPlan').classList.add('hidden');
    $('plan').classList.remove('hidden');
    $('resultCard').classList.add('hidden');

    renderIntent(data);
    renderErrorBox(data.error);

    const q = $('questions');
    q.textContent = '';
    if (data.questions.length) {
      q.classList.remove('hidden');
      q.appendChild(el('div', 'qtitle', 'RepoFixer needs a clearer instruction for:'));
      data.questions.forEach(text => q.appendChild(el('div', 'qitem', '? ' + text)));
    } else {
      q.classList.add('hidden');
    }

    renderUnderstood(data.understood || []);
    $('summary').textContent = data.summary || 'No summary returned.';
    renderSteps(data.steps || []);

    const nd = $('notesDone');
    nd.textContent = '';
    if (!(data.notesDone || []).length) nd.appendChild(el('div', 'empty', 'No notes were found in the code comments.'));
    (data.notesDone || []).forEach(n => {
      const row = el('div', 'note-done', n.done || '');
      row.appendChild(el('small', '', (n.file || '') + ' · note: ' + (n.note || '')));
      nd.appendChild(row);
    });

    const pur = $('purposes');
    pur.textContent = '';
    if (!(data.purposes || []).length) pur.appendChild(el('div', 'empty', 'No new code was added.'));
    (data.purposes || []).forEach(p => {
      const row = el('div', 'purpose', p.text);
      row.appendChild(el('small', '', p.file));
      pur.appendChild(row);
    });

    const rem = $('removals');
    rem.textContent = '';
    if (!data.removals.length) rem.appendChild(el('div', 'empty', 'Nothing was removed or replaced.'));
    data.removals.forEach(r => {
      const row = el('div', 'removal', (r.file || '') + ': ' + (r.what || ''));
      row.appendChild(el('small', '', r.why || ''));
      rem.appendChild(row);
    });

    renderSpec(data.spec || []);

    const lb = $('logbox');
    lb.textContent = '';
    (data.log || []).forEach(line => lb.appendChild(el('div', '', line)));
    if (!(data.log || []).length) lb.appendChild(el('div', '', 'No checks were recorded.'));

    const n = $('notes');
    n.textContent = '';
    const notes = [];
    if (data.screenshotsRead) notes.push(data.screenshotsRead + ' screenshot(s) were read.');
    if (data.copies.length) notes.push('Images to copy into the project: ' + data.copies.join(', '));
    notes.push('Rounds used: ' + data.roundsUsed + '.');
    notes.push(...(data.notes || []));
    notes.forEach(t => n.appendChild(el('div', '', t)));
    n.classList.remove('hidden');

    const box = $('changes');
    box.textContent = '';
    if (!data.changes.length) box.appendChild(el('div', 'empty', 'No file changes are planned.'));
    data.changes.forEach(c => {
      const card = el('div', 'change');
      const head = el('div', 'change-head');
      head.appendChild(el('div', 'path', c.display));
      const badges = el('div', 'badges');
      let cls, label;
      if (!c.changed) { cls = 'b-same'; label = 'No change'; }
      else if (!c.writable) { cls = 'b-err'; label = 'Not written'; }
      else if (c.messages.length) { cls = 'b-mod'; label = 'Written with notes'; }
      else if (c.kind === 'create') { cls = 'b-new'; label = 'New file'; }
      else { cls = 'b-mod'; label = 'Modify'; }
      badges.appendChild(el('span', 'badge ' + cls, label));
      if (c.check === 'passed') badges.appendChild(el('span', 'badge b-ok', 'Syntax OK'));
      else if (c.check === 'failed') badges.appendChild(el('span', 'badge b-err', 'Syntax problem'));
      else badges.appendChild(el('span', 'badge b-none', 'Not compiled'));
      head.appendChild(badges);
      card.appendChild(head);
      if (c.checkNote) card.appendChild(el('div', 'checknote', c.checkNote));
      c.messages.forEach(msg => card.appendChild(el('div', 'errtxt', msg)));
      if (c.changed) {
        card.appendChild(renderDiff(c.diff));
        if (/\.(html?|htm)$/i.test(c.display)) {
          card.appendChild(el('div', 'preview-title', 'Live preview after the change:'));
          const frame = document.createElement('iframe');
          frame.className = 'preview';
          frame.setAttribute('sandbox', '');
          frame.srcdoc = c.content;
          card.appendChild(frame);
        }
      }
      box.appendChild(card);
    });

    $('planMeta').textContent =
      'Files read: ' + data.filesRead + ' · Gemini calls: ' + data.geminiCalls + '\n' +
      'Folder: ' + data.root + '\n' +
      'Files ready to apply: ' + readyCount();
    updateApply();
  }

  function resultBadge(status) {
    if (['updated', 'created', 'copied'].includes(status)) return ['b-ok', status.charAt(0).toUpperCase() + status.slice(1)];
    if (status === 'no change needed') return ['b-same', 'No change'];
    return ['b-err', 'Skipped'];
  }

  function renderResults(data) {
    $('resultCard').classList.remove('hidden');
    const box = $('results');
    box.textContent = '';
    data.results.forEach(r => {
      const row = el('div', 'change');
      const head = el('div', 'change-head');
      head.appendChild(el('div', 'path', r.path));
      const [cls, label] = resultBadge(r.status);
      head.appendChild(el('span', 'badge ' + cls, label));
      row.appendChild(head);
      if (r.status.startsWith('failed')) row.appendChild(el('div', 'errtxt', r.status));
      (r.messages || []).forEach(msg => row.appendChild(el('div', 'errtxt', msg)));
      box.appendChild(row);
    });
    $('resultMeta').textContent = data.backup ? 'Backups saved to: ' + data.backup : '';
  }

  async function analyzeNow() {
    const key = apiKey.value.trim();
    if (!key) return setStatus('Enter your Gemini API key.', 'err');
    if (!files.length) return setStatus('Browse and choose at least one file first.', 'err');
    if ($('runProgram').checked &&
        !confirm('RepoFixer will run one of your programs for up to 10 seconds, on a temporary copy, on this computer' +
                 ($('useDocker').checked ? ' (inside Docker)' : '') + '. Only continue if you trust this code. Continue?')) {
      return setStatus('Cancelled. Your program was not run.', 'err');
    }

    localStorage.setItem('repofixer_key', key);
    localStorage.setItem('repofixer_links', imageLinks.value);
    localStorage.setItem('repofixer_error', errorText.value);
    if ('Notification' in window && Notification.permission === 'default') {
      try { Notification.requestPermission(); } catch (e) { /* optional */ }
    }

    plan = null;
    setBusy(true);
    $('plan').classList.add('hidden');
    $('emptyPlan').classList.add('hidden');
    const panel = $('progress');
    panel.classList.remove('hidden');
    resetProgress();
    panel.classList.add('working');
    $('pTitle').textContent = 'Working on your code';
    document.title = 'Working... · RepoFixer';
    startTimer();
    setProgressStage('read', 0, 'Starting');
    setStatus('Starting...');

    const imagePayload = images.map(i => ({ type: 'file', path: i.path }))
      .concat(imageLinks.value.split('\n').map(s => s.trim()).filter(Boolean).map(url => ({ type: 'url', url: url })));
    try {
      const start = await api('/api/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          apiKey: key,
          instruction: instr.value.trim(),
          intent: $('mode').value,
          speed: $('speed').value,
          errorText: errorText.value.trim(),
          screenshots: shots.map(s => ({ mime: s.mime, data: s.data })),
          files: files,
          images: imagePayload,
          level: $('level').value,
          depth: $('depth').value,
          cleanup: $('cleanup').checked,
          explain: $('explain').checked,
          runTests: $('runTests').checked,
          runProgram: $('runProgram').checked,
          useDocker: $('useDocker').checked,
          useMemory: $('useMemory').checked
        })
      });
      const data = await waitForJob(start.job);
      renderPlan(data);
      markFinished(elapsedSeconds());
      const ready = readyCount();
      const failedReq = (data.spec || []).filter(r => !r.passed).length;
      const notes = data.changes.some(c => c.messages.length) || (data.notes || []).length > 1;
      if (!ready) setStatus('Nothing can be written yet. See column 3.', 'err');
      else if (failedReq || notes) setStatus(ready + ' file(s) ready. ' + (failedReq ? failedReq + ' requirement(s) not met. ' : '') + 'See column 3.', 'err');
      else setStatus('Ready. Every requirement is met. Read the three columns, then click Apply.', 'ok');
    } catch (err) {
      setStatus(err.message, 'err');
      markFailed(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function applyNow() {
    if (!plan || readyCount() === 0) return;
    const token = plan.token;
    plan = null;
    updateApply();
    setStatus('Applying changes to your files...');
    try {
      const data = await api('/api/apply', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: token })
      });
      renderResults(data);
      const written = data.results.filter(r => ['updated', 'created', 'copied'].includes(r.status)).length;
      const problems = data.results.filter(r => r.status.startsWith('failed') || r.status === 'skipped' || (r.messages || []).length).length;
      setStatus(written
        ? 'Done. ' + written + ' item(s) written.' + (problems ? ' Some parts were skipped, see Applied.' : '')
        : 'No files were changed.', problems ? 'err' : 'ok');
      $('plan').classList.add('hidden');
      $('progress').classList.add('hidden');
      $('emptyPlan').classList.remove('hidden');
      $('emptyPlan').textContent = 'Changes applied. Describe the next change and click Analyze.';
      document.title = 'RepoFixer';
    } catch (err) {
      setStatus(err.message, 'err');
    }
  }

  $('browseFiles').addEventListener('click', () => browse('files'));
  $('browseFolder').addEventListener('click', () => browse('folder'));
  $('clearFiles').addEventListener('click', () => { files = []; saveAll(); renderFiles(); });
  $('browseImages').addEventListener('click', () => browse('images'));
  $('clearImages').addEventListener('click', () => { images = []; saveAll(); renderImages(); });
  $('attachShot').addEventListener('click', () => $('shotInput').click());
  $('shotInput').addEventListener('change', async (e) => {
    for (const f of Array.from(e.target.files)) await addShot(f);
    e.target.value = '';
  });
  $('clearShots').addEventListener('click', () => { shots = []; renderShots(); });
  analyzeBtn.addEventListener('click', analyzeNow);
  applyBtn.addEventListener('click', applyNow);
  renderFiles();
  renderImages();
  renderShots();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- server

class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):
        try:
            parsed = urllib.parse.urlparse(self.path)
            query = urllib.parse.parse_qs(parsed.query)
            if parsed.path in ("/", ""):
                html = HTML_CONTENT.replace("__MODEL__", MODEL).replace("__VERSION__", VERSION).encode("utf-8")
                return self._send(200, html, "text/html; charset=utf-8")
            if parsed.path == "/api/health":
                return self._json(200, {"ok": True, "version": VERSION})
            if parsed.path == "/api/job":
                status = job_status(query.get("id", [""])[0])
                if status is None:
                    return self._json(404, {"error": "That analysis is no longer known. Click Analyze again."})
                return self._json(200, status)
            if parsed.path == "/api/browse":
                mode = query.get("mode", ["files"])[0]
                try:
                    return self._json(200, browse(mode))
                except Exception as e:
                    return self._json(500, {"error": f"Could not open file dialog: {e}"})
            self._send(404, b"Not found", "text/plain")
        except Exception as e:
            self._json(500, {"error": f"Unexpected server error: {e}"})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/analyze":
                if not (req.get("apiKey") or "").strip():
                    return self._json(400, {"error": "Enter your Gemini API key."})
                if not req.get("files"):
                    return self._json(400, {"error": "Browse and choose at least one file first."})
                return self._json(200, {"job": start_job(req)})
            if self.path == "/api/apply":
                return self._json(200, apply(req))
            self._send(404, b"Not found", "text/plain")
        except (ValueError, RuntimeError) as e:
            self._json(400, {"error": redact(e, "")})
        except Exception as e:
            self._json(500, {"error": f"Unexpected error: {e}"})


def port_busy():
    """True when something already answers on RepoFixer's port (usually an older copy)."""
    try:
        with socket.create_connection(("localhost", PORT), timeout=1):
            return True
    except OSError:
        return False


def pause():
    try:
        input("\nPress Enter to close this window...")
    except (EOFError, KeyboardInterrupt):
        pass


def main():
    if "--forget" in sys.argv:
        forget_memory()
        print("RepoFixer conversation memory cleared.")
        return
    if "--help" in sys.argv:
        print("Usage: python repofixer.py           start RepoFixer in your browser")
        print("       python repofixer.py --models  list the Gemini models your key can use, strongest first")
        print("       python repofixer.py --forget  clear the remembered conversation")
        return
    if "--models" in sys.argv:
        key = (os.environ.get("GEMINI_API_KEY", "").strip()
               or getpass.getpass("Paste your Gemini API key (hidden as you type): ").strip())
        found = available_models(key)
        print("\nModels your key can use (strongest first):")
        for name in found or ["(none found: check the key and your internet connection)"]:
            print("  " + name)
        if MODEL.lower() == "auto":
            print("\nRepoFixer uses the strongest model above that still has quota (MODEL = auto).")
        else:
            print(f"\nRepoFixer is set to use: {MODEL}")
        return

    if port_busy():
        print("\n" + "=" * 60)
        print(f"Port {PORT} is already in use. An older RepoFixer is still running.")
        print("=" * 60)
        print("\nClose the old RepoFixer terminal window (or press Ctrl+C in it),")
        print("then run 'python repofixer.py' again and reload the page with Ctrl+F5.")
        pause()
        return

    try:
        server = Server(("localhost", PORT), Handler)
    except OSError as e:
        print(f"\nCould not start RepoFixer on port {PORT}: {e}")
        pause()
        return

    print("\n" + "=" * 60)
    print(f"RepoFixer {VERSION} is RUNNING!")
    print("=" * 60)
    print(f"\nOpen in any browser: http://localhost:{PORT}")
    print(f"Model: {MODEL} (strongest your key can use, with automatic fallback)")
    print("\nKeep this window open while you use RepoFixer.")
    print("To stop: press Ctrl+C")
    print("=" * 60 + "\n")
    Timer(1.0, lambda: webbrowser.open(f"http://localhost:{PORT}")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n\nRepoFixer stopped!")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()