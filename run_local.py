"""Loopback-only SQLite launcher. Use --install for a new checkout."""

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
backend = ROOT / "backend"
web = ROOT / "web"
env = os.environ.copy()
if env.get("CORTEX_MODE") == "production":
    raise SystemExit("Use start.py --host for a production deployment.")
env["CORTEX_MODE"] = "local"
env["SECURE_COOKIES"] = "false"
env["DATABASE_URL"] = (
    "sqlite:///" + (ROOT / env.get("CORTEX_LOCAL_FILE", "backend/cortex.db")).as_posix()
)
node = shutil.which("node")
venv_python = (
    ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
)


def install():
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm or not node or sys.version_info < (3, 12):
        raise SystemExit("Use Python 3.13 and Node 24 with npm.")
    if not venv_python.exists():
        subprocess.run([sys.executable, "-m", "venv", str(ROOT / ".venv")], check=True)
    for args in (["install", "-r", "requirements.txt"], ["check"]):
        subprocess.run([str(venv_python), "-m", "pip", *args], cwd=backend, check=True)
    for args in (["ci"], ["run", "build"], ["test"]):
        subprocess.run(
            [npm, *args],
            cwd=web,
            env={
                **env,
                "API_ORIGIN": "http://127.0.0.1:8000",
                "NEXT_TELEMETRY_DISABLED": "1",
            },
            check=True,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true")
    options = parser.parse_args()
    if options.install:
        install()
    if not node or not (web / ".next/BUILD_ID").exists():
        raise SystemExit("Install Node 24 and run python run_local.py --install.")
    python = str(venv_python) if venv_python.exists() else sys.executable
    subprocess.run([python, "bootstrap.py"], env=env, cwd=backend, check=True)
    processes = []
    try:
        for folder, cmd in [
            (
                backend,
                [
                    python,
                    "-m",
                    "uvicorn",
                    "main:app",
                    "--host",
                    "127.0.0.1",
                    "--no-access-log",
                ],
            ),
            (backend, [python, "jobs.py"]),
            (
                web,
                [
                    node,
                    "node_modules/next/dist/bin/next",
                    "start",
                    "-H",
                    "127.0.0.1",
                    "-p",
                    "3000",
                ],
            ),
        ]:
            processes.append(subprocess.Popen(cmd, env=env, cwd=folder))
        ready = False
        deadline = time.monotonic() + 90
        while all(p.poll() is None for p in processes):
            if not ready:
                if time.monotonic() > deadline:
                    raise SystemExit("Timed out waiting for API and web health checks.")
                try:
                    with urlopen("http://127.0.0.1:8000/api/v1/health", timeout=2):
                        pass
                    with urlopen("http://127.0.0.1:3000/api/v1/health", timeout=2) as r:
                        ready = r.status == 200
                    if ready:
                        print("Cortex ready at http://127.0.0.1:3000", flush=True)
                except (URLError, TimeoutError):
                    pass
            time.sleep(1)
        raise SystemExit("A Cortex process stopped. Check the logs above.")
    except KeyboardInterrupt:
        pass
    finally:
        for p in processes:
            if p.poll() is None:
                p.terminate()
        for p in processes:
            p.wait()


if __name__ == "__main__":
    main()
