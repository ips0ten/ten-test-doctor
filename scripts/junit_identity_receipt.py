"""Reproduce a small native pytest JUnit identity limitation (not attestation)."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
CONFIG = "disable_test_id_escaping_and_forfeit_all_rights_to_community_support"
FIXTURE = r'''
from pathlib import Path
import pytest

@pytest.mark.parametrize("value", ["first", "second"], ids=["\x01", "#x01"])
def test_param(value):
    with Path("executed.txt").open("a", encoding="utf-8") as stream:
        stream.write(value + "\n")
    assert value in {"first", "second"}
'''


def command(args, cwd, env):
    return subprocess.run([sys.executable, *args], cwd=cwd, env=env,
                          capture_output=True, encoding="utf-8", timeout=20,
                          check=False)


def main():
    import pytest
    if pytest.__version__ != "9.0.2":
        raise RuntimeError("This probe requires pytest 9.0.2")
    env = os.environ.copy()
    for key in tuple(env):
        if key.startswith("PYTEST_") or key == "PYTHONPATH":
            env.pop(key)
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    rows = []
    with tempfile.TemporaryDirectory(prefix="ten-junit-identity-") as directory:
        cwd = Path(directory)
        (cwd / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
        (cwd / "test_case.py").write_text(FIXTURE, encoding="utf-8")
        for escape in (True, False):
            opts = ["-o", CONFIG + "=" + ("false" if escape else "true")]
            native_ids = ["test_case.py::test_param[" + (r"\x01" if escape else "\x01") + "]",
                          "test_case.py::test_param[#x01]"]
            collected = command(["-m", "pytest", "--collect-only", "-q", *opts, "test_case.py"], cwd, env)
            got = [line for line in collected.stdout.splitlines() if line.startswith("test_case.py::")]
            if collected.returncode or got != native_ids:
                raise RuntimeError("Unexpected collection identity: " + repr(got))
            for mode, family in (("pair", "xunit2"), ("file", "xunit1")):
                prefix = ["test_case.py", "test_case"] if mode == "file" else ["test_case"]
                # This manifest is defined from the fixture beforehand, not generated from XML.
                expected = [prefix + ["test_param[" + (r"\x01" if escape else "#x01") + "]"]]
                manifest = cwd / "expected.json"
                manifest.write_text(json.dumps(expected), encoding="utf-8")
                for case in ("first", "second", "both"):
                    selected = native_ids if case == "both" else [native_ids[case == "second"]]
                    ledger = cwd / "executed.txt"
                    report = cwd / "report.xml"
                    ledger.unlink(missing_ok=True)
                    report.unlink(missing_ok=True)
                    native = command(["-m", "pytest", "-q", "-o", "junit_family=" + family,
                                      *opts, "--junitxml=" + str(report), *selected], cwd, env)
                    if native.returncode != 0:
                        raise RuntimeError("Unexpected pytest exit: " + native.stderr)
                    executed = ledger.read_text(encoding="utf-8").splitlines()
                    if executed != (["first", "second"] if case == "both" else [case]):
                        raise RuntimeError("Unexpected fixture ledger: " + repr(executed))
                    identities = []
                    for item in ET.parse(report).findall(".//testcase"):
                        identities.append(([item.get("file")] if mode == "file" else []) +
                                          [item.get("classname"), item.get("name")])
                    audit = command([str(ROOT / "gate.py"), "--identity", mode,
                                     str(manifest), str(report)], cwd, env)
                    want = 0 if case == "first" or (case == "second" and not escape) else 1
                    if audit.returncode != want:
                        raise RuntimeError("Unexpected audit exit: " + str(audit.returncode))
                    rows.append({"default_escape": escape, "mode": mode, "selection": case,
                                 "selected_ids": selected, "executed": executed, "manifest": expected,
                                 "reported_ids": identities, "pytest_exit": native.returncode,
                                 "audit_exit": audit.returncode, "audit": json.loads(audit.stdout)})
    print(json.dumps({"python": sys.version.split()[0], "pytest": pytest.__version__,
                      "cases": rows}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
