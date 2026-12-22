"""Bounded document parser subprocess. No database or provider integration."""

import os
import sys
from pathlib import Path


def main():
    if sys.platform == "linux":
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2,) * 2)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from extract import parse

    raw = sys.stdin.buffer.read(2_000_001)
    try:
        text = parse("upload" + sys.argv[1], raw)
    except (MemoryError, ValueError):
        return 1
    sys.stdout.buffer.write(text.encode("utf-8"))
    return 0


def parse_bounded(name, data):
    import subprocess

    suffix = Path(name).suffix.lower()
    if suffix not in {".txt", ".md", ".json", ".csv", ".pdf", ".docx"} or any(
        ch in name for ch in "\0\r\n/\\"
    ):
        raise ValueError("Invalid file")
    if suffix not in {".pdf", ".docx"}:
        from extract import parse

        return parse(name, data)
    # Avoid propagating provider credentials and database configuration to the child.
    env = {
        k: os.environ[k]
        for k in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP")
        if k in os.environ
    }
    try:
        completed = subprocess.run(
            [sys.executable, "-I", str(Path(__file__).resolve()), suffix],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
            timeout=15,
            check=True,
        )
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
        raise ValueError("Document parsing failed") from None
    return completed.stdout.decode("utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
