"""Local tools: files, search, shell. All writes and shell runs are
confirmed by default; --yes skips the prompt, but dangerous shell
commands are still blocked unless --allow-dangerous is also given.
"""
import difflib
import os
import re
import subprocess
import sys

MAX_FILE_BYTES = 2_000_000
MAX_SEARCH_RESULTS = 100

# Patterns that are dangerous by default. This is a safety net, not a
# sandbox: a determined user can still run dangerous things with
# --allow-dangerous, and that is their explicit choice.
DANGEROUS_PATTERNS = [
    (r"\brm\s+.*-rf\s+/", "rm -rf /"),
    (r"\brm\s+.*--no-preserve-root\b", "rm --no-preserve-root"),
    (r"\brm\s+-rf\s+~", "rm -rf ~"),
    (r"\brm\s+-rf\s+\$HOME", "rm -rf $HOME"),
    (r"\bmkfs(\.\w+)?\s", "mkfs"),
    (r"\bdd\s+.*\bof=/dev/", "dd to a device"),
    (r"\bshred\s+.* /dev/", "shred a device"),
    (r">\s*/dev/sd[a-z]", "redirect to a disk device"),
    (r">\s*/dev/nvme", "redirect to a disk device"),
    (r"\bshutdown\b", "shutdown"),
    (r"\breboot\b", "reboot"),
    (r"\bhalt\b", "halt"),
    (r"\bpoweroff\b", "poweroff"),
    (r":\(\)\s*\{\s*:\|", "fork bomb"),
    (r"\bchmod\s+-R\s+777\s+/", "chmod -R 777 /"),
    (r"\bchown\s+-R\s+.*\s+/", "chown -R /"),
    (r"\bformat\s+[a-z]:", "format a drive"),
]

TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".json", ".md", ".txt", ".toml",
    ".yaml", ".yml", ".ini", ".cfg", ".sh", ".bash", ".html", ".css",
    ".rs", ".go", ".java", ".c", ".h", ".cpp", ".rb", ".php", ".sql",
    ".xml", ".csv", ".env", ".gitignore", ".dockerfile",
}


def is_dangerous(command):
    """Return a reason string if the command matches a dangerous pattern."""
    lowered = command.strip().lower()
    for pattern, reason in DANGEROUS_PATTERNS:
        if re.search(pattern, lowered):
            return reason
    return None


def confirm(message, default_no=True):
    """Ask y/N on a TTY. Returns False when stdin is not a TTY."""
    if not sys.stdin.isatty():
        return False
    try:
        answer = input(f"{message} [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer in ("y", "yes")


def read_file(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        data = f.read(MAX_FILE_BYTES)
    return data


def search(pattern, root=".", include_hidden=False):
    """Case-insensitive grep over text files under root. Returns matches."""
    regex = re.compile(pattern, re.IGNORECASE)
    results = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in (".git", "__pycache__", ".venv", "venv", "node_modules", ".cache")
            and (include_hidden or not d.startswith("."))
        )
        for name in sorted(filenames):
            if not include_hidden and name.startswith("."):
                continue
            full = os.path.join(dirpath, name)
            try:
                if os.path.getsize(full) > MAX_FILE_BYTES:
                    continue
                with open(full, "r", encoding="utf-8", errors="strict") as f:
                    for lineno, line in enumerate(f, 1):
                        if regex.search(line):
                            results.append((full, lineno, line.rstrip("\n")))
                            if len(results) >= MAX_SEARCH_RESULTS:
                                return results
            except (OSError, UnicodeDecodeError):
                continue
    return results


def diff_preview(path, new_content):
    old = ""
    if os.path.exists(path):
        old = read_file(path)
    return "".join(difflib.unified_diff(
        old.splitlines(keepends=True), new_content.splitlines(keepends=True),
        fromfile=f"a/{path}", tofile=f"b/{path}",
    ))


def write_file(path, content, yes=False):
    """Write a file after showing a diff and confirming (unless --yes).

    Returns True when written, False when the user declined.
    """
    preview = diff_preview(path, content)
    if preview:
        print(preview, end="")
    else:
        print(f"(no changes to {path})")
        return True
    if not yes and not confirm(f"Write {path}?"):
        print("Skipped.")
        return False
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Wrote {path}")
    return True


def run_shell(command, timeout=120, yes=False, allow_dangerous=False):
    """Run a shell command after confirmation. Returns (returncode, output)."""
    reason = is_dangerous(command)
    if reason and not allow_dangerous:
        raise ValueError(
            f"blocked dangerous command ({reason}). Re-run with "
            "--allow-dangerous only if you are sure what it does."
        )
    if reason and allow_dangerous:
        print(f"WARNING: running dangerous command ({reason}) because --allow-dangerous was given.")
    if not yes and not confirm(f"Run: {command} ?"):
        print("Skipped.")
        return None, ""
    try:
        proc = subprocess.run(
            command, shell=True, capture_output=True, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise TimeoutError(f"command timed out after {timeout}s: {command}")
    output = (proc.stdout or "") + (proc.stderr or "")
    print(output, end="")
    return proc.returncode, output
