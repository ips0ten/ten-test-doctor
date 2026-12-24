"""Reproduce pytest 9.0.2 parent/subtest JUnit reporting, without changing the gate."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import pytest
import defusedxml

SOURCE = """import pytest
import unittest

def test_plain():
    assert True

def test_zero(subtests):
    for n in []:
        with subtests.test(n=n):
            assert n % 2 == 0

def test_pass(subtests):
    for n in [2, 4]:
        with subtests.test(n=n):
            assert n % 2 == 0

def test_fail(subtests):
    for n in [2, 3]:
        with subtests.test(n=n):
            assert n % 2 == 0

def test_skip(subtests):
    for n in [2, 3]:
        with subtests.test(n=n):
            if n == 3:
                pytest.skip("subcase skip")
            assert n % 2 == 0

class TestUnit(unittest.TestCase):
    def test_pass(self):
        for n in [2, 4]:
            with self.subTest(n=n):
                self.assertEqual(n % 2, 0)

    def test_fail(self):
        for n in [2, 3]:
            with self.subTest(n=n):
                self.assertEqual(n % 2, 0)

    def test_skip(self):
        for n in [2, 3]:
            with self.subTest(n=n):
                if n == 3:
                    self.skipTest("subcase skip")
                self.assertEqual(n % 2, 0)

@pytest.mark.parametrize("n", [2, 4], ids=["two", "four"])
def test_parameters(n):
    assert n % 2 == 0
"""

CASES = {
    "plain": ("test_plain", [("test_boundary", "test_plain")]),
    "zero": ("test_zero", [("test_boundary", "test_zero")]),
    "pass": ("test_pass", [("test_boundary", "test_pass")]),
    "fail": ("test_fail", [("test_boundary", "test_fail")]),
    "skip": ("test_skip", [("test_boundary", "test_skip")]),
    "unit_pass": ("TestUnit::test_pass", [("test_boundary.TestUnit", "test_pass")]),
    "unit_fail": ("TestUnit::test_fail", [("test_boundary.TestUnit", "test_fail")]),
    "unit_skip": ("TestUnit::test_skip", [("test_boundary.TestUnit", "test_skip")]),
    "parameters": ("test_parameters", [
        ("test_boundary", "test_parameters[two]"), ("test_boundary", "test_parameters[four]")
    ]),
}


def run(args, cwd, env):
    return subprocess.run([sys.executable, *args], cwd=cwd, env=env,
                          capture_output=True, timeout=30, check=False)


def main():
    if pytest.__version__ != "9.0.2" or defusedxml.__version__ != "0.7.1":
        raise SystemExit("Use pytest==9.0.2 and defusedxml==0.7.1")
    env = os.environ.copy()
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    env.pop("PYTEST_ADDOPTS", None)
    env.pop("PYTEST_PLUGINS", None)
    # Run the checkout, not another installed Test Doctor package.
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    rows = []
    with tempfile.TemporaryDirectory(prefix="ten-subtests-") as d:
        directory = Path(d)
        (directory / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
        (directory / "test_boundary.py").write_text(SOURCE, encoding="utf-8")
        for identity, family in (("pair", "xunit2"), ("file", "xunit1")):
            for label, (selector, identities) in CASES.items():
                manifest = [["test_boundary.py", *x] if identity == "file" else list(x)
                            for x in identities]
                (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
                report = directory / "report.xml"
                report.unlink(missing_ok=True)
                node = f"test_boundary.py::{selector}"
                native = run(["-m", "pytest", "-q", "-o", f"junit_family={family}",
                              "--junitxml=report.xml", node], d, env)
                suite = ET.parse(report).getroot().find("testsuite")
                cases = suite.findall("testcase")
                audit = run(["-m", "ten_test_doctor.gate", "--identity", identity,
                             "manifest.json", "report.xml"], d, env)
                runner = run(["-m", "ten_test_doctor.run_gate", "--identity", identity,
                              "manifest.json", "--", "-q", node], d, env)
                rows.append({
                    "case": label, "identity": identity,
                    "pytest_exit": native.returncode, "audit_exit": audit.returncode,
                    "runner_exit": runner.returncode,
                    "counts": {key: int(suite.attrib[key]) for key in
                               ("tests", "failures", "errors", "skipped")},
                    "testcases": [{"identity": [case.attrib[key] for key in
                                   (("file", "classname", "name") if identity == "file"
                                    else ("classname", "name"))],
                                   "outcome_tags": [child.tag for child in case if child.tag in
                                                    ("failure", "error", "skipped")]}
                                  for case in cases],
                })
    print(json.dumps({"python": sys.version.split()[0], "pytest": pytest.__version__,
                      "defusedxml": defusedxml.__version__, "cases": rows}, indent=2))


if __name__ == "__main__":
    main()
