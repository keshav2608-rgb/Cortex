"""Create a local or HTTPS-only deployment with Docker Compose."""

import argparse
import os
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KEYS = ("POSTGRES_ADMIN_PASSWORD", "CORTEX_PASSWORD", "CORTEX_RUNTIME_PASSWORD")


def configure(path, host):
    if host and not re.fullmatch(
        r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host
    ):
        raise SystemExit("Supply a DNS hostname without scheme, path or port.")
    mode = "production" if host else "local"
    if not path.exists():
        values = {key: secrets.token_hex(32) for key in KEYS}
        values.update(CORTEX_MODE=mode, CORTEX_HOST=host, CORTEX_PORT="8080")
        with open(
            path,
            "x",
            encoding="utf-8",
            opener=lambda name, flags: os.open(name, flags, 0o600),
        ) as stream:
            for key, value in values.items():
                stream.write(f"{key}={value}\n")
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if not sep or key in values:
            raise SystemExit("Malformed or duplicate entry in .env")
        values[key] = value
    if values.get("CORTEX_MODE") != mode or values.get("CORTEX_HOST", "") != host:
        raise SystemExit(
            "Existing .env selects a different deployment. Check the host and mode."
        )
    if any(not re.fullmatch("[a-f0-9]{64}", values.get(k, "")) for k in KEYS) or len(
        {values[k] for k in KEYS}
    ) != len(KEYS):
        raise SystemExit(
            "Check .env for three distinct 64-character lowercase hex secrets. Existing credentials are never overwritten."
        )
    port = values.get("CORTEX_PORT", "8080")
    if not re.fullmatch("[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise SystemExit("Invalid CORTEX_PORT")
    return port


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--host", default="", help="Production hostname behind an HTTPS reverse proxy"
    )
    args = parser.parse_args()
    if not shutil.which("docker"):
        raise SystemExit("Install Docker with Compose v2 and start its engine.")

    def compose(*arguments):
        env = os.environ.copy()
        for key in (*KEYS, "CORTEX_MODE", "CORTEX_HOST", "CORTEX_PORT"):
            env.pop(key, None)
        subprocess.run(
            [
                "docker",
                "compose",
                "--env-file",
                ".env",
                "-f",
                "compose.yaml",
                *arguments,
            ],
            cwd=ROOT,
            env=env,
            check=True,
        )

    try:
        subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], check=True)
        port = configure(ROOT / ".env", args.host)
        compose("config", "--quiet")
        compose("build", "api", "web")
        compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "240")
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    print(f"Cortex listening on http://127.0.0.1:{port}")
    if args.host:
        print(
            f"Terminate HTTPS at {args.host} before signing in. Enroll with docker compose exec api python create_account.py"
        )
    else:
        print(
            "Local mode allows account registration. Do not expose this port publicly."
        )


if __name__ == "__main__":
    main()
