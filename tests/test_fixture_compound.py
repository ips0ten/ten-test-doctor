"""Real pytest setup/teardown mixed error and skip regression."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree

from ten_test_doctor.gate import audit

ROOT = Path(__file__).resolve().parents[1]


class FixtureCompoundTests(unittest.TestCase):
    def test_real_reports_and_runner(self):
        env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
        for key in ('PYTEST_ADDOPTS', 'PYTEST_PLUGINS'):
            env.pop(key, None)
        sources = {
            'error_then_skip': '''import pytest
@pytest.fixture
def broken(request):
    request.addfinalizer(lambda: pytest.skip('teardown skip'))
    raise RuntimeError('setup error')
def test_case(broken): pass
''',
            'skip_then_error': '''import pytest
def fail():
    raise RuntimeError('teardown error')
@pytest.fixture
def broken(request):
    request.addfinalizer(fail)
    pytest.skip('setup skip')
def test_case(broken): pass
''',
        }
        for scenario, source in sources.items():
            for family, mode in [('xunit1', 'file'), ('xunit2', 'pair')]:
                with self.subTest(scenario=scenario, family=family), tempfile.TemporaryDirectory() as directory:
                    cwd = Path(directory)
                    (cwd / 'test_case.py').write_text(source, encoding='utf-8')
                    report = cwd / 'report.xml'
                    run = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-o',
                        f'junit_family={family}', f'--junitxml={report}', 'test_case.py'],
                        cwd=cwd, env=env, capture_output=True, timeout=30)
                    self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
                    cases = list(ElementTree.parse(report).iter('testcase'))
                    self.assertEqual(len(cases), 1)
                    self.assertEqual({child.tag for child in cases[0]}, {'error', 'skipped'})
                    ident = ('test_case', 'test_case')
                    if mode == 'file':
                        ident = ('test_case.py', *ident)
                    result = audit({ident}, [report], identity=mode)
                    self.assertFalse(result['ok'])
                    self.assertEqual(result['reported'], 1)
                    self.assertEqual(result['duplicates'], [])
                    self.assertEqual(result['nonpassing'], [[*ident, 'error'], [*ident, 'skipped']])
                    (cwd / 'manifest.json').write_text(json.dumps([ident]), encoding='utf-8')
                    runner = subprocess.run([sys.executable, str(ROOT / 'run_gate.py'),
                        '--identity', mode, 'manifest.json', '--', '-q', 'test_case.py'],
                        cwd=cwd, env=env, capture_output=True, timeout=30)
                    self.assertEqual(runner.returncode, 1, runner.stdout + runner.stderr)
                    receipt = json.loads(runner.stdout)
                    self.assertFalse(receipt['ok'])
                    self.assertEqual(receipt['pytest_exit_code'], 1)
                    self.assertEqual(receipt['report'], result)
                    print(f'{scenario}/{family}: audit and runner reject with both outcomes', flush=True)

    def test_synthetic_duplicate_not_suppressed(self):
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / 'report.xml'
            report.write_text('<testsuite><testcase classname="s" name="a"><error/><skipped/></testcase></testsuite>', encoding='utf-8')
            result = audit({('s', 'a')}, [report, report])
            self.assertEqual(result['duplicates'], [['s', 'a', 2]])
            self.assertFalse(result['ok'])
