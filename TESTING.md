# TESTING.md — muse-local

Local CLI, version 0.1.0, Python 3.12.3, stdlib only. All tests below ran
on the build machine on 2026-11-28 with dummy / mock data only. No real
Muse login, no real API key, and no network call to Muse / Anthropic /
OpenAI was made. Nothing here has been tested on the user's laptop.

## Unit tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
# Ran 29 tests in ~1.8s — OK
```

- `tests/test_tools.py` (7 tests): read/write with diff, declining a write
  leaves the file unchanged, search, dangerous-command detection,
  `exec` success / failure / blocked `rm -rf /`.
- `tests/test_providers.py` (7 tests): unknown provider, Muse provider
  missing binary, Muse reply extraction from `muse-cli send` JSON,
  Muse no-reply error, Anthropic / OpenAI missing-key errors, mock provider.
- `tests/test_agent.py` (6 tests): plan parsing (JSON block, prose around
  JSON, plain text returns None), `run_task` applies a plan to a file and
  a command, plain-text reply changes nothing, project tree.
- `tests/test_cli.py` (6 tests): `--version`, no-args help (exit 2),
  unknown `--provider` (argparse exit 2), `providers`, `doctor`,
  dangerous `exec` blocked.
- `tests/test_jobs.py` (3 tests): background job runs to `done` and writes
  the file + log, stopping a long job marks it `stopped`, job-id prefix
  resolution.

One test was fixed during development: the unknown-provider CLI test
first expected exit 1, but argparse correctly exits 2 for an invalid
choice. The test was updated to expect 2.

## Install test (venv, pip)

```bash
python3 -m venv /tmp/ml-venv
/tmp/ml-venv/bin/pip install -q ~/workspace/muse-local
/tmp/ml-venv/bin/muse-local --version   # muse-local 0.1.0 — PASS
/tmp/ml-venv/bin/idris-local --version  # muse-local 0.1.0 — PASS
/tmp/ml-venv/bin/muse-local doctor      # muse-cli NOT FOUND, exit 1 — PASS (expected: muse-cli is not installed in this VM)
```

First attempt failed with `Readme file does not exist: README.md`
because README.md had not been written yet. After writing README.md,
the pip install passed. This is recorded here because it was a real
bug found by the install test.

`uv tool install` and `pipx install` were NOT tested in this VM:
neither `uv` nor `pipx` is installed here. They use the same
`pyproject.toml` entry points (`muse-local`, `idris-local`), but the
user should verify one of them on their laptop.

## End-to-end, synthetic project in /tmp

Project `/tmp/ml-demo` with `app.py` (`print("hello old")`) and
`README.md`, `MUSE_LOCAL_HOME=/tmp/ml-home`, mock provider via
`MUSE_LOCAL_MOCK_REPLY` (a JSON plan). All commands used the venv
install above.

| Check | Result |
| --- | --- |
| `muse-local read app.py` | PASS, printed the file |
| `muse-local search "hello"` | PASS, found `app.py:1` |
| `muse-local exec "python3 app.py" --yes` | PASS, exit 0, printed `hello old` |
| `muse-local exec "rm -rf /" --yes` | PASS, blocked, exit 1, clear error |
| `muse-local run --provider mock --yes "ubah app.py..."` | PASS, diff shown, `app.py` became `print("hello baru")`, command `echo edited-ok` ran, exit 0 |
| `muse-local run --provider anthropic "hi"` (no key) | PASS, clear error naming `ANTHROPIC_API_KEY`, exit 1 |
| `muse-local chat --provider mock`, input `/exit` | PASS, REPL started and exited, exit 0 |
| `muse-local bg --provider mock "buat bg.txt"` | PASS, job `aa539a97` started (pid 3553), `running` then `done`, `bg.txt` created, log contained the plan and `bg-done` |
| `muse-local jobs` / `muse-local logs <id>` | PASS, both jobs listed with status, log printed |
| `muse-local bg "sleep 60"` then `muse-local stop <id>` | PASS, job marked `stopped`, no `sleep 60` process left |

Background detachment: the `bg` command returns immediately while the
job keeps running, and the job record is in `jobs.json` under
`MUSE_LOCAL_HOME` with its log in `logs/<job-id>.log`. The worker is
spawned with `start_new_session=True`. Surviving a full terminal close
was not simulated beyond the parent command returning; the detached
process group is the mechanism, and the user should verify it on their
laptop by closing the terminal and running `muse-local jobs` in a new
one.

## Not tested

- Real Muse backend: `muse-cli` is not installed in this VM, so
  `muse-local run --provider muse` was not run end-to-end. The Muse
  provider code is covered by mocked unit tests only. On the user's
  laptop it needs a working `muse-cli` login first (`muse-cli status`).
- Real Anthropic / OpenAI / Ollama calls: no keys were available, and
  none were used. Only the missing-key error paths were tested, plus
  mocked HTTP in the provider code path (not a live call).
- `uv` / `pipx` install, and install on the user's laptop.
- A real Muse plan that is wrong, malicious, or non-JSON in a live
  run: the code prints plain-text replies unchanged and blocks
  dangerous commands, but a bad JSON plan with `--yes` can still
  change local files. Use a git repo so changes can be reverted.
