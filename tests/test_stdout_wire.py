"""Regression: JSON CLI output must be UTF-8, regardless of PYTHONIOENCODING."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENCODINGS = ('utf-8', 'ascii:strict', 'cp1252', 'utf-16-le', 'cp500')


class StdoutWireTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cwd = Path(temp.name)
        self.manifest = self.cwd / 'expected.json'
        self.manifest.write_text(json.dumps([['test_sample', 'test_a'], ['test_sample', 'test_b']]), encoding='utf-8')
        (self.cwd / 'test_sample.py').write_text('def test_a(): pass\ndef test_b(): pass\n', encoding='utf-8')
        self.report = self.cwd / 'report.xml'

    def run_cli(self, name, args, encoding):
        env = dict(os.environ, PYTHONIOENCODING=encoding, PYTEST_DISABLE_PLUGIN_AUTOLOAD='1', PYTEST_ADDOPTS='')
        return subprocess.run([sys.executable, str(ROOT / name), *args], cwd=self.cwd,
                              env=env, capture_output=True, timeout=30)

    def compare(self, name, args, code):
        baseline = self.run_cli(name, args, 'utf-8')
        self.assertEqual(baseline.returncode, code)
        self.assertEqual(json.loads(baseline.stdout.decode('utf-8'))['ok'], code == 0)
        for encoding in ENCODINGS:
            with self.subTest(encoding=encoding):
                actual = self.run_cli(name, args, encoding)
                self.assertEqual(actual.returncode, code)
                self.assertEqual(actual.stdout, baseline.stdout)
                self.assertEqual(json.loads(actual.stdout.decode('utf-8'))['ok'], code == 0)

    def test_audit_success(self):
        self.report.write_text('<testsuite><testcase classname="test_sample" name="test_a"/><testcase classname="test_sample" name="test_b"/></testsuite>', encoding='utf-8')
        self.compare('gate.py', [str(self.manifest), str(self.report)], 0)

    def test_audit_mismatch_unicode(self):
        self.report.write_text('<testsuite><testcase classname="test_sample" name="test_a"/><testcase classname="test_sample" name="\u0627\u062e\u062a\u0628\u0627\u0631"/></testsuite>', encoding='utf-8')
        self.compare('gate.py', [str(self.manifest), str(self.report)], 1)

    def test_runner_success(self):
        self.compare('run_gate.py', [str(self.manifest), '--', 'test_sample.py'], 0)

    def test_runner_partial(self):
        self.compare('run_gate.py', [str(self.manifest), '--', 'test_sample.py::test_a'], 1)
