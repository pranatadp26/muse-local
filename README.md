# muse-local

Local agent CLI like Claude Code, powered by your Muse agent via `muse-cli`.

`muse-cli` is a client to your Muse agent on its VM. It cannot see or change
files on your laptop. `muse-local` is the local hands: it reads your project,
sends the task plus the relevant files to Muse, gets a plan back, and applies
that plan locally — editing files, running shell commands, and running jobs
in the background.

Command: `muse-local` (alias `idris-local`).

## Install (Linux)

One command:

```bash
curl -fsSL https://raw.githubusercontent.com/pranatadp26/muse-local/main/install.sh | bash
```

Or from a checkout of this repo:

```bash
# with uv (recommended)
uv tool install --from /path/to/muse-local muse-local

# or with pipx
pipx install /path/to/muse-local

# or in a venv
python3 -m venv ~/.venvs/muse-local
~/.venvs/muse-local/bin/pip install /path/to/muse-local
```

Check it:

```bash
muse-local --version
muse-local doctor
```

`muse-local doctor` checks for Python, `muse-cli`, and `git`.
`muse-local doctor --check-login` also runs `muse-cli status`.

## Prerequisite: Muse login first

The default brain is Muse, reached through `muse-cli`. Install and log in
to `muse-cli` first (see the `muse-cli-ungoogled-chromium` fork), then:

```bash
muse-cli auth export --browser ungoogled-chromium
muse-cli status
```

Without a working `muse-cli` login, `muse-local run` fails with a clear
error telling you to install / log in first. Muse cannot see your local
files unless `muse-local` sends them as context in the prompt.

## Usage

```bash
# One task, apply the plan locally (asks before each write / command)
muse-local run "tambah fungsi greet() ke app.py dan buat testnya"

# Same, without asking (use with care)
muse-local run --yes "perbaiki typo di README.md"

# Interactive chat with project context
muse-local chat

# Local tools, no brain needed
muse-local read app.py
muse-local search "TODO" --root .
muse-local write notes.txt "hello"
muse-local exec "python3 -m pytest tests -q" --yes

# Background job: keeps running after you close the terminal
muse-local bg "jalanin test suite dan perbaiki yang gagal"
muse-local jobs
muse-local logs <job-id>
muse-local stop <job-id>
```

## How a task works

1. `muse-local` builds project context: the folder tree, `git status`
   if it is a repo, and the files named in the task (or README /
   `pyproject.toml` when none are named).
2. It sends the task plus that context to the brain and asks for a JSON
   plan: `{"summary": ..., "files": [...], "commands": [...]}`.
3. It shows a diff for each file and asks before writing it, and asks
   before running each command.
4. If the brain answers in plain text instead of JSON, `muse-local`
   prints the answer and changes nothing.

Background jobs (`bg`) run the same loop unattended with `--yes` behaviour:
file writes and commands from the plan are applied without asking, and
everything is written to the job log. Dangerous shell commands are still
blocked. Check the log before trusting a background job.

## Safety

- Default: confirm before writing a file or running a shell command.
- `--yes` skips confirmations. Use it only for tasks you trust.
- Dangerous commands are blocked by default: `rm -rf /`, `mkfs`,
  `dd ... of=/dev/...`, `shutdown`, `reboot`, fork bombs, and similar.
  Re-run with `--allow-dangerous` only if you are sure what the command
  does — that flag is an explicit override, not a default.
- Jobs are stored in `~/.cache/muse-local/jobs.json`, logs in
  `~/.cache/muse-local/logs/<job-id>.log`. Set `MUSE_LOCAL_HOME` to
  move the data directory (tests use this).

## Brain providers

```bash
muse-local providers
```

| Provider | What it needs |
| --- | --- |
| `muse` (default) | Installed, logged-in `muse-cli` |
| `anthropic` | `ANTHROPIC_API_KEY` |
| `openai` | `OPENAI_API_KEY` |
| `ollama` | Ollama running at `http://localhost:11434` |
| `mock` | Test only, returns a canned reply |

Use another provider with `--provider`:

```bash
muse-local run --provider anthropic "jelaskan isi app.py"
```

Or set `MUSE_LOCAL_PROVIDER`, `MUSE_LOCAL_MODEL`, `MUSE_LOCAL_BASE_URL`,
or `MUSE_LOCAL_API_KEY` in your shell. Providers without a key fail with
a clear error naming the variable to set — `muse-local` never claims
Anthropic / OpenAI work without an API key.

## Examples

Edit a file:

```bash
cd ~/myproject
muse-local run "ubah app.py supaya print('hello baru')"
# Muse returns a plan, muse-local shows the diff, you confirm, file is written.
```

Run tests:

```bash
muse-local exec "python3 -m pytest tests -q" --yes
muse-local run --yes "jalanin pytest, perbaiki test yang gagal"
```

Background job:

```bash
muse-local bg "refactor modul auth dan jalanin testnya"
muse-local jobs
muse-local logs a1b2c3d4
```

## Limitations

- Muse runs on its own VM. It only sees what `muse-local` sends:
  the folder tree, git status, and files named in the task. It does not
  have direct access to your laptop, your browser, or your other apps.
- Plans are only as good as the brain's reply. A plain-text reply
  changes nothing; a JSON plan is applied exactly as written, so review
  the diff before confirming.
- `muse-local` is not a sandbox. `--yes` and especially
  `--allow-dangerous` let a bad plan change or delete local files.
  Use them in a git repo so you can revert.
- Background jobs run detached on this machine. They stop if the
  machine is shut down, and they do not survive a reboot.
- Other providers need their own API key / local server. See
  `muse-local providers`.

## Development

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Tests are `unittest`, mock the Muse backend, and never touch the
network or a real Muse login. See [TESTING.md](TESTING.md).
