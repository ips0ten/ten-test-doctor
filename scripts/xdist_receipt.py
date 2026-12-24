"""Optional integration check for trusted synthetic suites using two local workers."""
import collections
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

DOCTOR = Path(__file__).resolve().parents[1] / "run_gate.py"
CASES = (
    ("serial", ("-n", "0"), "normal", 0),
    ("load", ("-n", "2", "--dist", "load"), "normal", 0),
    ("loadscope", ("-n", "2", "--dist", "loadscope"), "normal", 0),
    ("loadgroup", ("-n", "2", "--dist", "loadgroup"), "normal", 0),
    ("worksteal", ("-n", "2", "--dist", "worksteal"), "normal", 0),
    ("missing", ("-n", "2", "test_alpha.py", "test_beta.py::test_a"), "normal", 1),
    ("replacement", ("-n", "2"), "replacement", 1),
    ("skip", ("-n", "2"), "skip", 1),
    ("failure", ("-n", "2"), "failure", 1),
    ("each", ("-n", "2", "--dist", "each"), "normal", 1),
    ("worker_crash", ("-n", "2", "--max-worker-restart", "0"), "crash", 1),
)
ENV = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
for key in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS"):
    ENV.pop(key, None)


def case(identity, name, flags, mode, expected_exit):
    def ident(module, test):
        return ([module + ".py"] if identity == "file" else []) + [module, test]

    required = [ident(module, test) for module in ("test_alpha", "test_beta")
                for test in ("test_a", "test_b")]
    target = ident("test_beta", "test_b")
    with tempfile.TemporaryDirectory(prefix="ten-xdist-") as directory:
        path = Path(directory)
        (path / "manifest.json").write_text(json.dumps(required), encoding="utf-8")
        for module in ("test_alpha", "test_beta"):
            source = "from pathlib import Path\nimport os, pytest\n"
            for original in ("test_a", "test_b"):
                selected = module == "test_beta" and original == "test_b"
                test = "test_other" if selected and mode == "replacement" else original
                if selected and mode == "skip":
                    source += "@pytest.mark.skip(reason='synthetic')\n"
                source += (
                    f"@pytest.mark.xdist_group('{module}')\ndef {test}():\n"
                    f"    Path('{module}.{test}.'+os.environ.get('PYTEST_XDIST_WORKER','main')+'.marker').touch()\n"
                )
                if selected and mode == "failure":
                    source += "    assert False\n"
                if selected and mode == "crash":
                    source += "    os._exit(17)\n"
            (path / (module + ".py")).write_text(source, encoding="utf-8")
        command = [sys.executable, str(DOCTOR), "--identity", identity, "--timeout", "20",
                   "manifest.json", "--", "-p", "xdist", *flags]
        result = subprocess.run(command, cwd=path, env=ENV, capture_output=True, timeout=35)
        if result.returncode != expected_exit:
            raise AssertionError((name, identity, result.returncode, result.stdout, result.stderr))
        response = json.loads(result.stdout)
        report = response["report"]
        markers = collections.Counter(".".join(p.name.split(".")[:2]) for p in path.glob("*.marker"))
        normal_markers = {f"{f}.{t}": 1 for f in ("test_alpha", "test_beta") for t in ("test_a", "test_b")}
        assert response["ok"] == (expected_exit == 0)
        expected_runner = 1 if mode in ("failure", "crash") else 0
        assert response["pytest_exit_code"] == expected_runner, (name, response)
        if expected_exit == 0:
            assert report["ok"] and report["reported"] == 4 and markers == normal_markers
        else:
            assert not report["ok"], (name, report)
        if name == "missing":
            assert report["missing"] == [target] and report["reported"] == 3
            del normal_markers["test_beta.test_b"]
            assert markers == normal_markers
        elif name == "replacement":
            assert report["missing"] == [target] and report["unexpected"] == [ident("test_beta", "test_other")]
            assert report["reported"] == 4
            del normal_markers["test_beta.test_b"]
            normal_markers["test_beta.test_other"] = 1
            assert markers == normal_markers
        elif name == "skip":
            assert report["nonpassing"] == [[*target, "skipped"]]
            del normal_markers["test_beta.test_b"]
            assert markers == normal_markers
        elif name == "failure":
            assert report["nonpassing"] == [[*target, "failure"]] and markers == normal_markers
        elif name == "each":
            assert report["duplicates"] == sorted([*row, 2] for row in required)
            assert report["reported"] == 8 and markers == {k: 2 for k in normal_markers}
        elif name == "worker_crash":
            assert [*target, "error"] in report["nonpassing"]
            assert markers["test_beta.test_b"] == 1
        return {"identity": identity, "case": name, "flags": list(flags),
                "gate_exit": result.returncode, "audit": response, "body_start_markers": dict(sorted(markers.items()))}


def main():
    versions = {p: importlib.metadata.version(p) for p in ("pytest","pytest-xdist","defusedxml","execnet")}
    assert versions == {"pytest":"9.0.2","pytest-xdist":"3.9.0","defusedxml":"0.7.1","execnet":"2.1.2"}, versions
    rows = [case(identity, *spec) for identity in ("pair", "file") for spec in CASES]
    print(json.dumps({"versions": versions, "python":platform.python_version(),
                      "platform":platform.system(), "machine":platform.machine(), "cases":rows}, indent=2))


if __name__ == "__main__":
    main()
