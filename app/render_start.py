"""Run the evaluation stack in one Render web instance. Compose runs these separately."""

import logging
import os
import signal
import subprocess
import sys
from threading import Event
from time import monotonic


def main() -> int:
    port = str(int(os.environ["PORT"]))
    stop = Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())

    # Free services have no separate pre-deploy step. Fail before serving on migration errors.
    python = [sys.executable, "-m"]
    background = os.environ.copy()
    background["POSTGRES_POOL_SIZE"] = "2"  # One connection per worker thread.
    for key in ("JWT_SECRET", "WEBHOOK_SECRET"):
        background.pop(key, None)
    subprocess.run([*python, "alembic", "upgrade", "head"], check=True, env=background)
    if stop.is_set():
        return 0

    celery = [*python, "celery", "-A", "app.tasks:celery"]
    processes: dict[str, subprocess.Popen] = {}
    try:
        processes["worker"] = subprocess.Popen(
            [
                *celery,
                "worker",
                "--pool=threads",
                "--concurrency=2",
                "--loglevel=WARNING",
                "--without-gossip",
                "--without-mingle",
            ],
            env=background,
        )
        processes["beat"] = subprocess.Popen(
            [*celery, "beat", "--schedule=/tmp/celerybeat-schedule", "--loglevel=WARNING"],
            env=background,
        )
        processes["api"] = subprocess.Popen(
            [
                *python,
                "uvicorn",
                "app.main:app",
                "--host",
                "0.0.0.0",
                "--port",
                port,
                "--timeout-graceful-shutdown",
                "15",
            ]
        )
        # A dead worker must not leave an apparently healthy API serving orders.
        while not stop.wait(1):
            for name, process in processes.items():
                if process.poll() is not None:
                    logging.error("%s exited unexpectedly with code %s", name, process.returncode)
                    return 1
        return 0
    finally:
        deadline = monotonic() + 22
        for process in reversed(processes.values()):
            if process.poll() is None:
                process.terminate()
        for process in processes.values():
            try:
                process.wait(timeout=max(0, deadline - monotonic()))
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    sys.exit(main())
