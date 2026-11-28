"""Agent loop: ask the brain for a plan, then apply it locally.

The brain is asked to answer in JSON when it can, so muse-local can apply
file writes and shell commands without guessing. If the reply is not JSON,
muse-local prints it as plain text and applies nothing.
"""
import json
import re

from . import context as ctx
from . import tools

PLAN_INSTRUCTIONS = """
You are planning local work on the user's laptop. Reply with ONE JSON object
and nothing else, using this exact shape:
{
  "summary": "one sentence",
  "files": [{"path": "relative/path", "action": "create|write", "content": "full file content"}],
  "commands": [{"command": "shell command", "reason": "why"}]
}
Rules: only include files and commands that are needed for the task.
Do not include destructive commands. Keep file contents complete, not a diff.
If the task is only a question, reply with {"summary": "<the answer>", "files": [], "commands": []}.
""".strip()


def parse_plan(text):
    """Parse a brain reply into a plan dict. Returns None when not JSON."""
    if not text:
        return None
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidate = match.group(1) if match else text.strip()
    # The reply may have prose around the JSON object.
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        plan = json.loads(candidate[start:end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(plan, dict):
        return None
    plan.setdefault("summary", "")
    plan.setdefault("files", [])
    plan.setdefault("commands", [])
    return plan


def build_prompt(task, root=".", extra_files=()):
    return (
        "Task:\n" + task + "\n\n"
        + ctx.build_context(task, root=root, extra_files=extra_files)
        + "\n\n" + PLAN_INSTRUCTIONS
    )


def apply_plan(plan, root=".", yes=False, allow_dangerous=False, log=None):
    """Apply a plan. Returns a list of human-readable result lines."""
    results = []
    if plan.get("summary"):
        results.append(plan["summary"])
    for entry in plan.get("files") or []:
        path = entry.get("path")
        content = entry.get("content", "")
        if not path:
            continue
        full = path if path.startswith("/") else f"{root}/{path}"
        if log:
            log(f"file: {full}\n")
        written = tools.write_file(full, content, yes=yes)
        results.append(f"{'wrote' if written else 'skipped'} {path}")
    for entry in plan.get("commands") or []:
        command = entry.get("command")
        if not command:
            continue
        if log:
            log(f"command: {command}\n")
        try:
            code, _output = tools.run_shell(
                command, yes=yes, allow_dangerous=allow_dangerous)
        except (ValueError, TimeoutError) as e:
            results.append(f"blocked {command}: {e}")
            continue
        if code is None:
            results.append(f"skipped {command}")
        else:
            results.append(f"command exit {code}: {command}")
    return results


def run_task(task, provider, root=".", yes=False, allow_dangerous=False,
             timeout=None, extra_files=(), log=None):
    """Ask the brain, then apply its plan. Returns the plan and results."""
    prompt = build_prompt(task, root=root, extra_files=extra_files)
    reply = provider.ask(prompt, timeout=timeout)
    plan = parse_plan(reply)
    if plan is None:
        # Plain-text answer: show it, change nothing.
        print(reply)
        return None, [reply]
    if log:
        log(f"plan summary: {plan.get('summary', '')}\n")
    results = apply_plan(plan, root=root, yes=yes,
                         allow_dangerous=allow_dangerous, log=log)
    return plan, results
