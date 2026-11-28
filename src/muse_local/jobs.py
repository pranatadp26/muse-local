"""Background jobs, persisted on disk so they survive closing the terminal.

A job is a detached process (`start_new_session=True`, stdout/stderr to a
log file). Its record lives in jobs.json under the data directory
(~/.cache/muse-local by default, $MUSE_LOCAL_HOME when set, e.g. in tests).
"""
import json
import os
import signal
import subprocess
import sys
import time
import uuid


def data_dir():
    base = os.environ.get("MUSE_LOCAL_HOME")
    if base:
        return base
    cache = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.path.join(cache, "muse-local")


def jobs_path():
    return os.path.join(data_dir(), "jobs.json")


def logs_dir():
    return os.path.join(data_dir(), "logs")


def _load():
    path = jobs_path()
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def _save(jobs):
    os.makedirs(data_dir(), exist_ok=True)
    tmp = jobs_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(jobs, f, indent=2)
    os.replace(tmp, jobs_path())


def new_job_id():
    return uuid.uuid4().hex[:8]


def resolve_job(jobs, job_id):
    if job_id in jobs:
        return job_id
    matches = [key for key in jobs if key.startswith(job_id)]
    if len(matches) == 1:
        return matches[0]
    return None


def is_alive(pid):
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def refresh(jobs):
    """Mark running jobs whose process is gone as failed."""
    changed = False
    for job in jobs.values():
        if job.get("status") == "running" and not is_alive(job.get("pid")):
            job["status"] = "failed"
            job["finished_at"] = time.time()
            job["note"] = "process ended without reporting a result"
            changed = True
    if changed:
        _save(jobs)
    return jobs


def create_job(task, provider="muse", root=".", timeout=None):
    jobs = _load()
    job_id = new_job_id()
    os.makedirs(logs_dir(), exist_ok=True)
    log_path = os.path.join(logs_dir(), f"{job_id}.log")
    job = {
        "id": job_id, "task": task, "provider": provider, "root": root,
        "status": "running", "created_at": time.time(), "started_at": time.time(),
        "finished_at": None, "exit_code": None, "pid": None,
        "log": log_path, "timeout": timeout,
    }
    jobs[job_id] = job
    _save(jobs)
    return job


def start_job(job):
    """Spawn the detached worker process for a job. Returns the job."""
    log_file = open(job["log"], "ab")
    proc = subprocess.Popen(
        [sys.executable, "-m", "muse_local.cli", "_run-job", job["id"]],
        stdout=log_file, stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL, start_new_session=True, close_fds=True,
    )
    log_file.close()
    jobs = _load()
    if job["id"] in jobs:
        jobs[job["id"]]["pid"] = proc.pid
        _save(jobs)
        job["pid"] = proc.pid
    return job


def list_jobs():
    return refresh(_load())


def get_job(job_id):
    jobs = refresh(_load())
    key = resolve_job(jobs, job_id)
    return jobs.get(key) if key else None


def stop_job(job_id):
    jobs = _load()
    key = resolve_job(jobs, job_id)
    if not key:
        return None
    job = jobs[key]
    pid = job.get("pid")
    if pid and is_alive(pid):
        try:
            os.killpg(pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        time.sleep(0.5)
        if is_alive(pid):
            try:
                os.killpg(pid, signal.SIGKILL)
            except OSError:
                pass
    job["status"] = "stopped"
    job["finished_at"] = time.time()
    _save(jobs)
    return job


def update_job(job_id, **fields):
    jobs = _load()
    if job_id in jobs:
        jobs[job_id].update(fields)
        _save(jobs)
        return jobs[job_id]
    return None
