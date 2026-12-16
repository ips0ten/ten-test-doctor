import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

class RunGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name)
        self.write('test_sample.py', 'def test_a(): pass\ndef test_b(): pass\n')
        self.write('manifest.json', json.dumps([['test_sample','test_a'],['test_sample','test_b']]))

    def write(self, name, content):
        (self.cwd / name).write_text(content, encoding='utf-8')

    def run_gate(self, *args, identity='pair'):
        result = subprocess.run([sys.executable, str(ROOT/'run_gate.py'), '--identity', identity,
            'manifest.json', '--', *args], cwd=self.cwd, capture_output=True, text=True, timeout=30)
        return result.returncode, json.loads(result.stdout)

    def test_complete(self):
        code, out = self.run_gate('test_sample.py')
        self.assertEqual(code, 0)
        self.assertTrue(out['ok'])

    def test_partial(self):
        code, out = self.run_gate('test_sample.py::test_a')
        self.assertEqual(code, 1)
        self.assertEqual(out['pytest_exit_code'], 0)
        self.assertEqual(out['report']['missing'], [['test_sample','test_b']])

    def test_nonzero_exit_with_passing_xml(self):
        self.write('conftest.py', 'def pytest_sessionfinish(session, exitstatus):\n    session.exitstatus = 3\n')
        code, out = self.run_gate('test_sample.py')
        self.assertEqual(code, 1)
        self.assertEqual(out['pytest_exit_code'], 3)
        self.assertTrue(out['report']['ok'])
        self.assertFalse(out['ok'])

    def test_stale_report_cannot_replace_missing_fresh_report(self):
        self.write('report.xml', '<testsuite><testcase classname="test_sample" name="test_a"/><testcase classname="test_sample" name="test_b"/></testsuite>')
        code, out = self.run_gate('--nonexistent-flag')
        self.assertEqual(code, 1)
        self.assertEqual(out['pytest_exit_code'], 4)
        self.assertIsNone(out['report'])
        self.assertEqual(out['error'], 'fresh report missing')

    def test_file_identity(self):
        self.write('manifest.json', json.dumps([['test_sample.py','test_sample','test_a'],['test_sample.py','test_sample','test_b']]))
        code, out = self.run_gate('test_sample.py', identity='file')
        self.assertEqual(code, 0)
        self.assertTrue(out['ok'])

    def test_failure(self):
        self.write('test_sample.py', 'def test_a(): assert False\ndef test_b(): pass\n')
        code, out = self.run_gate('test_sample.py')
        self.assertEqual(code, 1)
        self.assertEqual(out['pytest_exit_code'], 1)
        self.assertEqual(out['report']['nonpassing'], [['test_sample','test_a','failure']])
