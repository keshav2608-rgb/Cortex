"""Launcher and release checks without a Docker dependency."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from release import sources
from start import KEYS, configure, main


class DistributionTests(unittest.TestCase):
    def test_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            self.assertEqual(configure(path, ""), "8080")
            data = path.read_text()
            config = dict(line.split("=", 1) for line in data.splitlines())
            self.assertEqual(len({config[key] for key in KEYS}), 3)
            self.assertEqual(config["CORTEX_MODE"], "local")
            configure(path, "")
            with self.assertRaises(SystemExit):
                configure(path, "memory.example.org")
            self.assertEqual(path.read_text(), data)

    def test_hosted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            with self.assertRaises(SystemExit):
                configure(path, "https://bad.example:80")
            self.assertFalse(path.exists())
            configure(path, "memory.example.org")
            self.assertIn("CORTEX_MODE=production", path.read_text())
            path.write_text("CORTEX_MODE=production\nCORTEX_HOST=memory.example.org\n")
            with self.assertRaises(SystemExit):
                configure(path, "memory.example.org")

    def test_preflight(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("start.ROOT", Path(tmp)),
            patch("start.shutil.which", return_value="docker"),
            patch("start.subprocess.run") as run,
            patch("sys.argv", ["start.py"]),
        ):
            main()
            self.assertEqual(len(run.call_args_list), 4)
            self.assertTrue(all(call.kwargs["check"] for call in run.call_args_list))
            self.assertIn("--wait", run.call_args.args[0])

    def test_archive(self):
        entries = sources()
        for file in (
            "LICENSE",
            "compose.yaml",
            "backend/main.py",
            "web/package-lock.json",
            ".env.example",
        ):
            self.assertIn(file, entries)
        for filename in entries:
            self.assertFalse(
                set(Path(filename).parts)
                & {".env", ".deps", ".git", ".local", "node_modules", ".next", ".venv"}
            )
            self.assertNotIn(".db", filename)
