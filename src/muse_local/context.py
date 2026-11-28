"""Project context: what to send to the brain so it can plan local work."""
import os
import subprocess

SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".cache", "dist", "build", ".tox"}
MAX_TREE_ENTRIES = 200
MAX_FILE_CONTEXT = 20000


def project_tree(root=".", max_entries=MAX_TREE_ENTRIES):
    lines = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        depth = dirpath.count(os.sep) - os.path.abspath(root).count(os.sep)
        if depth > 3:
            dirnames[:] = []
            continue
        rel = os.path.relpath(dirpath, root)
        prefix = "" if rel == "." else rel + "/"
        for name in sorted(filenames):
            lines.append(prefix + name)
            if len(lines) >= max_entries:
                lines.append("... (truncated)")
                return "\n".join(lines)
    return "\n".join(lines) if lines else "(empty directory)"


def git_status(root="."):
    try:
        proc = subprocess.run(
            ["git", "-C", root, "status", "--short", "--branch"],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if proc.returncode != 0:
        return ""
    return proc.stdout.strip()


def relevant_files(task, root="."):
    """Files named in the task, plus small files in the root. Best effort."""
    found = []
    for token in task.replace(",", " ").split():
        token = token.strip("\"'`()[]")
        if "/" in token or token.endswith((".py", ".md", ".txt", ".json", ".toml", ".sh", ".js", ".ts")):
            candidate = os.path.join(root, token)
            if os.path.isfile(candidate):
                found.append(candidate)
    if not found:
        for name in sorted(os.listdir(root)):
            full = os.path.join(root, name)
            if os.path.isfile(full) and name in ("README.md", "pyproject.toml", "package.json"):
                found.append(full)
    return found[:5]


def build_context(task, root=".", extra_files=()):
    parts = [f"Working directory: {os.path.abspath(root)}",
             "Project tree:\n" + project_tree(root)]
    status = git_status(root)
    if status:
        parts.append("Git status:\n" + status)
    files = list(extra_files) or relevant_files(task, root)
    for path in files:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read(MAX_FILE_CONTEXT)
            parts.append(f"--- file: {path} ---\n{content}")
        except OSError:
            continue
    return "\n\n".join(parts)
