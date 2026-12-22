"""Build a reviewable source archive from an explicit, narrow file list."""

import hashlib
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
FILES = (
    ".env.example",
    ".github/workflows/ci.yml",
    ".gitattributes",
    ".gitignore",
    "LICENSE",
    "*.md",
    "openapi.json",
    "compose.yaml",
    "ruff.toml",
    "run_local.py",
    "start.py",
    "release.py",
    "test_start.py",
    "backend/*.py",
    "backend/.dockerignore",
    "backend/Dockerfile",
    "backend/alembic.ini",
    "backend/requirements*.txt",
    "backend/migrations/env.py",
    "backend/migrations/versions/*.py",
    "web/.dockerignore",
    "web/Dockerfile",
    "web/AGENTS.md",
    "web/package.json",
    "web/package-lock.json",
    "web/tsconfig.json",
    "web/next.config.mjs",
    "web/postcss.config.mjs",
    "web/tailwind.config.js",
    "web/e2e.mjs",
    "web/app/*.ts",
    "web/app/*.tsx",
    "web/app/*.css",
    "deploy/init.sql",
    "deploy/nginx.conf",
)
SIGNATURES = re.compile(
    rb"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----|(?:sk-|ghp_|github_pat_)[A-Za-z0-9_-]{30,}|AKIA[A-Z0-9]{16}|^\s*(?:POSTGRES_ADMIN_PASSWORD|CORTEX_(?:RUNTIME_)?PASSWORD)=\S",
    re.MULTILINE,
)


def sources():
    items = {}
    for pattern in FILES:
        matches = list(ROOT.glob(pattern))
        if not matches:
            raise SystemExit(f"Missing release input {pattern}")
        for path in matches:
            if (
                not path.is_file()
                or path.resolve() != path
                or path.stat().st_size > 3000000
            ):
                raise SystemExit(f"Unexpected release input {path}")
            payload = path.read_bytes()
            if SIGNATURES.search(payload):
                raise SystemExit(f"Review possible secret in {path}")
            items[path.relative_to(ROOT).as_posix()] = payload
    return items


def main():
    items = sources()
    output = ROOT / "cortex-source.zip"
    with ZipFile(output, "w") as archive:
        for name, data in sorted(items.items()):
            info = ZipInfo("cortex/" + name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED)
    print(
        f"{len(items)} source files. SHA256 {hashlib.sha256(output.read_bytes()).hexdigest()}"
    )


if __name__ == "__main__":
    main()
