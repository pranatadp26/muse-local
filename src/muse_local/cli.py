"""muse-local CLI: local agent work, powered by Muse via muse-cli."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

from . import __version__, agent, jobs, providers, tools
from . import context as ctx


def config_path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "muse-local", "config.json")


def load_config():
    try:
        with open(config_path(), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def get_provider_from_args(args):
    name = getattr(args, "provider", None) or os.environ.get("MUSE_LOCAL_PROVIDER")
    if not name:
        name = load_config().get("provider", "muse")
    return providers.get_provider(name)


def _fail(message, code=1):
    print(f"error: {message}", file=sys.stderr)
    return code


def cmd_run(args):
    try:
        provider = get_provider_from_args(args)
    except providers.ProviderError as e:
        return _fail(str(e))
    root = args.root or "."
    try:
        plan, results = agent.run_task(
            args.task, provider, root=root, yes=args.yes,
            allow_dangerous=args.allow_dangerous, timeout=args.timeout,
            extra_files=args.context or ())
    except providers.ProviderError as e:
        return _fail(str(e))
    except (ValueError, TimeoutError) as e:
        return _fail(str(e))
    print("\n".join(results))
    return 0


def cmd_chat(args):
    try:
        provider = get_provider_from_args(args)
    except providers.ProviderError as e:
        return _fail(str(e))
    root = args.root or "."
    print("muse-local chat. Type /help, /exit to quit. Provider:", provider.name)
    print("Project:", os.path.abspath(root))
    history = []
    while True:
        try:
            line = input("muse-local> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        line = line.strip()
        if not line:
            continue
        if line in ("/exit", "/quit"):
            break
        if line == "/help":
            print("/help, /exit, /jobs, /exec <cmd>, /read <path>")
            continue
        if line == "/jobs":
            for job in jobs.list_jobs().values():
                print(f"{job['id']}  {job['status']}  {job['task'][:60]}")
            continue
        if line.startswith("/exec "):
            try:
                tools.run_shell(line[6:], yes=args.yes, allow_dangerous=args.allow_dangerous)
            except (ValueError, TimeoutError) as e:
                print(f"error: {e}")
            continue
        if line.startswith("/read "):
            try:
                print(tools.read_file(line[6:].strip()))
            except OSError as e:
                print(f"error: {e}")
            continue
        prompt = line
        if history:
            prompt = "Earlier in this chat:\n" + "\n".join(history[-6:]) + "\n\nNow:\n" + line
        prompt = ctx.build_context(line, root=root) + "\n\nQuestion:\n" + prompt
        try:
            reply = provider.ask(prompt, timeout=args.timeout)
        except providers.ProviderError as e:
            print(f"error: {e}")
            continue
        print(reply)
        history.append(f"user: {line}\nassistant: {reply}")
    return 0


def cmd_exec(args):
    try:
        code, _out = tools.run_shell(
            args.command, timeout=args.timeout, yes=args.yes,
            allow_dangerous=args.allow_dangerous)
    except (ValueError, TimeoutError) as e:
        return _fail(str(e))
    if code is None:
        return 0
    return code


def cmd_read(args):
    try:
        print(tools.read_file(args.path), end="")
    except OSError as e:
        return _fail(str(e))
    return 0


def cmd_search(args):
    for path, lineno, line in tools.search(args.pattern, root=args.root or "."):
        print(f"{path}:{lineno}:{line}")
    return 0


def cmd_write(args):
    if args.file:
        try:
            content = tools.read_file(args.file)
        except OSError as e:
            return _fail(str(e))
    elif args.content is not None:
        content = args.content
    else:
        content = sys.stdin.read()
    written = tools.write_file(args.path, content, yes=args.yes)
    return 0 if written else 1


def cmd_bg(args):
    try:
        provider = get_provider_from_args(args)
    except providers.ProviderError as e:
        return _fail(str(e))
    job = jobs.create_job(args.task, provider=provider.name, root=args.root or ".",
                          timeout=args.timeout)
    jobs.start_job(job)
    print(f"job {job['id']} started (pid {job.get('pid')})")
    print(f"  task: {args.task}")
    print(f"  log:  {job['log']}")
    print("  It keeps running after you close the terminal.")
    print(f"  Check it with: muse-local jobs   /   muse-local logs {job['id']}")
    return 0


def cmd_jobs(_args):
    all_jobs = jobs.list_jobs()
    if not all_jobs:
        print("no jobs yet. Start one with: muse-local bg \"task...\"")
        return 0
    for job in sorted(all_jobs.values(), key=lambda j: j["created_at"]):
        created = time.strftime("%Y-%m-%d %H:%M", time.localtime(job["created_at"]))
        print(f"{job['id']}  {job['status']:8}  pid={job.get('pid')}  {created}  {job['task'][:70]}")
    return 0


def cmd_logs(args):
    job = jobs.get_job(args.job_id)
    if not job:
        return _fail(f"no job {args.job_id!r}")
    try:
        with open(job["log"], "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except OSError as e:
        return _fail(str(e))
    for line in lines[-args.tail:]:
        print(line, end="")
    return 0


def cmd_stop(args):
    job = jobs.stop_job(args.job_id)
    if not job:
        return _fail(f"no job {args.job_id!r}")
    print(f"job {job['id']} stopped")
    return 0


def cmd_providers(_args):
    for name in providers.PROVIDER_NAMES:
        if name == "muse":
            status = "muse-cli found" if shutil.which("muse-cli") else "muse-cli NOT found (install it first)"
        elif name == "anthropic":
            status = "ANTHROPIC_API_KEY set" if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("MUSE_LOCAL_API_KEY") else "needs ANTHROPIC_API_KEY"
        elif name == "openai":
            status = "OPENAI_API_KEY set" if os.environ.get("OPENAI_API_KEY") or os.environ.get("MUSE_LOCAL_API_KEY") else "needs OPENAI_API_KEY"
        elif name == "ollama":
            status = "default http://localhost:11434 (needs Ollama running)"
        else:
            status = "test only"
        print(f"{name:12} {status}")
    print("\nDefault provider is muse (via muse-cli). Set MUSE_LOCAL_PROVIDER to change it.")
    return 0


def cmd_config(_args):
    cfg = load_config()
    print(f"config: {config_path()}")
    print(f"provider: {cfg.get('provider', 'muse')} (MUSE_LOCAL_PROVIDER overrides)")
    print(f"data dir: {jobs.data_dir()}")
    print(f"muse-cli: {shutil.which('muse-cli') or 'not found'}")
    print(f"config file: {json.dumps(cfg)}")
    return 0


def cmd_doctor(args):
    ok = True
    print(f"python: {sys.version.split()[0]}")
    binary = shutil.which("muse-cli")
    print(f"muse-cli: {binary or 'NOT FOUND - install the muse-cli fork first'}")
    if not binary:
        ok = False
    print(f"git: {shutil.which('git') or 'not found'}")
    print(f"data dir: {jobs.data_dir()} (jobs: {len(jobs.list_jobs())})")
    if args.check_login:
        if not binary:
            return _fail("cannot check login without muse-cli")
        proc = subprocess.run([binary, "status"], capture_output=True, text=True, timeout=60)
        print(proc.stdout or proc.stderr)
        if proc.returncode != 0:
            ok = False
    return 0 if ok else 1


def cmd_run_job(args):
    """Worker for background jobs. Not for interactive use."""
    job = jobs.get_job(args.job_id)
    if not job:
        print(f"no job {args.job_id!r}", file=sys.stderr)
        return 1
    log_path = job["log"]

    def log(text):
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(text)
            if not text.endswith("\n"):
                f.write("\n")

    log(f"job {job['id']} started: {job['task']}\n")
    try:
        provider = providers.get_provider(job.get("provider", "muse"))
    except providers.ProviderError as e:
        log(f"error: {e}\n")
        jobs.update_job(job["id"], status="failed", finished_at=time.time(), exit_code=1)
        return 1
    try:
        _plan, results = agent.run_task(
            job["task"], provider, root=job.get("root", "."),
            yes=True, allow_dangerous=False, timeout=job.get("timeout"),
            log=log)
    except Exception as e:  # noqa: BLE001 - worker must record the failure
        log(f"error: {e}\n")
        jobs.update_job(job["id"], status="failed", finished_at=time.time(), exit_code=1)
        return 1
    for line in results:
        log(str(line) + "\n")
    log("job done\n")
    jobs.update_job(job["id"], status="done", finished_at=time.time(), exit_code=0)
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="muse-local",
        description="Local agent CLI like Claude Code, powered by your Muse agent via muse-cli.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("run", help="run one task and apply the plan locally")
    p.add_argument("task")
    p.add_argument("--provider", choices=list(providers.PROVIDER_NAMES))
    p.add_argument("--root", default=".")
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument("--context", action="append", default=[])
    p.add_argument("--yes", action="store_true", help="skip confirmations (writes files and runs commands without asking)")
    p.add_argument("--allow-dangerous", action="store_true", help="allow dangerous shell commands (explicit only)")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("chat", help="interactive chat with project context")
    p.add_argument("--provider", choices=list(providers.PROVIDER_NAMES))
    p.add_argument("--root", default=".")
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument("--yes", action="store_true")
    p.add_argument("--allow-dangerous", action="store_true")
    p.set_defaults(func=cmd_chat)

    p = sub.add_parser("exec", help="run a shell command (asks first)")
    p.add_argument("command")
    p.add_argument("--timeout", type=int, default=120)
    p.add_argument("--yes", action="store_true")
    p.add_argument("--allow-dangerous", action="store_true")
    p.set_defaults(func=cmd_exec)

    p = sub.add_parser("read", help="print a file")
    p.add_argument("path")
    p.set_defaults(func=cmd_read)

    p = sub.add_parser("search", help="grep text files under a directory")
    p.add_argument("pattern")
    p.add_argument("--root", default=".")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("write", help="write a file (shows a diff, asks first)")
    p.add_argument("path")
    p.add_argument("content", nargs="?", default=None)
    p.add_argument("--file", help="copy content from this file instead")
    p.add_argument("--yes", action="store_true")
    p.set_defaults(func=cmd_write)

    p = sub.add_parser("bg", help="run a task in the background")
    p.add_argument("task")
    p.add_argument("--provider", choices=list(providers.PROVIDER_NAMES))
    p.add_argument("--root", default=".")
    p.add_argument("--timeout", type=int, default=600)
    p.set_defaults(func=cmd_bg)

    p = sub.add_parser("jobs", help="list background jobs")
    p.set_defaults(func=cmd_jobs)

    p = sub.add_parser("logs", help="show a job log")
    p.add_argument("job_id")
    p.add_argument("--tail", type=int, default=200)
    p.set_defaults(func=cmd_logs)

    p = sub.add_parser("stop", help="stop a background job")
    p.add_argument("job_id")
    p.set_defaults(func=cmd_stop)

    p = sub.add_parser("providers", help="list brain providers and what they need")
    p.set_defaults(func=cmd_providers)

    p = sub.add_parser("config", help="show config, data dir, and muse-cli location")
    p.set_defaults(func=cmd_config)

    p = sub.add_parser("doctor", help="check the local setup")
    p.add_argument("--check-login", action="store_true", help="also run `muse-cli status`")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("_run-job", help=argparse.SUPPRESS)
    p.add_argument("job_id")
    p.set_defaults(func=cmd_run_job)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
