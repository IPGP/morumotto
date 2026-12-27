"""Run with python3 test_local_dir.py on a Bash 4+ host with GNU date/getopt."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class ArchiveDays(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "archive"
        self.post = self.root / "post.test"
        self.capture = self.root / "paths"
        self.plugins = self.root / "plugins" / "sources"
        self.plugins.mkdir(parents=True)
        for name in ("local_dir.sh", "local_dir_availability.sh"):
            shutil.copyfile(Path(__file__).with_name(name), self.plugins / name)
        # Capture the files passed to the external miniSEED tools.
        for name, body in {
            "check_requirements.sh": "exit 0",
            "correct_seed.sh": "exit 0",
            "cpulimit": 'for arg do last=$arg; done; cat "${last#@}" >> "$CAPTURE"',
            "msi": 'for arg do last=$arg; done; echo "$last" >> "$CAPTURE"',
        }.items():
            tool = self.plugins / name
            tool.write_text("#!/bin/sh\n" + body + "\n")
            tool.chmod(0o755)

    def check_days(self, start, end, expected, extra=()):
        def path(day):
            return self.source / day[:4] / "XX/AAA/BHZ.D" / ("XX.AAA.00.BHZ.D." + day)

        for day in list(expected) + list(extra):
            target = path(day)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.touch()
        self.post.write_text(f"XX AAA 00 BHZ {start}T00:00:00Z {end}T23:59:59Z\n")
        for name in ("local_dir.sh", "local_dir_availability.sh"):
            with self.subTest(plugin=name):
                self.capture.write_text("")
                result = subprocess.run([
                    "bash", "-e", str(self.plugins / name),
                    f"--postfile={self.post}", f"--workspace={self.root}/work",
                    f"--connect-infos=dir:{self.source}&structure:SDS",
                ], env=dict(os.environ, TZ="UTC", CAPTURE=str(self.capture)),
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertEqual(self.capture.read_text().splitlines(),
                                 [str(path(day)) for day in expected])

    def test_decimal_days(self):
        self.check_days("2024-01-08", "2024-01-10",
                        ["2024.008", "2024.009", "2024.010"])

    def test_three_digits_across_day_100(self):
        self.check_days("2023-04-09", "2023-04-10", ["2023.099", "2023.100"])

    def test_leap_year_boundary(self):
        self.check_days("2024-12-31", "2025-01-02",
                        ["2024.366", "2025.001", "2025.002"])

    def test_non_leap_year_boundary(self):
        self.check_days("2023-12-31", "2024-01-01",
                        ["2023.365", "2024.001"], extra=["2023.366"])


if __name__ == "__main__":
    unittest.main()
