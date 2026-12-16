import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]

class TimeoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name)
        self.env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
        self.env.pop('PYTEST_ADDOPTS', None)
        self.write('manifest.json', json.dumps([['test_sample', 'test_a']]))
        self.write('test_sample.py', 'def test_a(): pass\n')

    def write(self, name, content):
        (self.cwd / name).write_text(content, encoding='utf-8')

    def invoke(self, seconds):
        return subprocess.run([sys.executable, str(ROOT/'run_gate.py'),
            '--timeout='+seconds, 'manifest.json', '--', 'test_sample.py'],
            cwd=self.cwd, env=self.env, capture_output=True, text=True, timeout=15)

    def test_success_with_timeout(self):
        p = self.invoke('10')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(json.loads(p.stdout)['ok'])

    def test_sleeping_test_rejected(self):
        self.write('test_sample.py', 'import time\nfrom pathlib import Path\ndef test_a():\n    Path("entered").touch()\n    time.sleep(8)\n')
        start = time.monotonic()
        p = self.invoke('3')
        self.assertLess(time.monotonic()-start, 7)
        self.assertTrue((self.cwd/'entered').exists(), p.stderr)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(json.loads(p.stdout), {'pytest_exit_code': None, 'report': None,
            'ok': False, 'error': 'pytest process timed out', 'timeout_seconds': 3.0})

    def test_report_written_before_hang_is_not_accepted(self):
        # Inject a passing report, then hang. Not a claim of a pytest defect.
        self.write('conftest.py', '''import time
from pathlib import Path
import pytest
@pytest.hookimpl(tryfirst=True)
def pytest_sessionfinish(session, exitstatus):
    Path(session.config.option.xmlpath).write_text('<testsuite><testcase classname="test_sample" name="test_a"/></testsuite>')
    Path('report-written').touch()
    time.sleep(8)
''')
        p = self.invoke('3')
        self.assertTrue((self.cwd/'report-written').exists(), p.stderr)
        self.assertEqual(p.returncode, 1)
        out = json.loads(p.stdout)
        self.assertFalse(out['ok'])
        self.assertIsNone(out['report'])
        self.assertIsNone(out['pytest_exit_code'])

    def test_invalid_timeouts(self):
        for value in ['0','-1','nan','inf','-inf','abc']:
            with self.subTest(value=value):
                p = self.invoke(value)
                self.assertEqual(p.returncode, 2)
                self.assertEqual(p.stdout, '')
                self.assertIn('positive finite', p.stderr)
