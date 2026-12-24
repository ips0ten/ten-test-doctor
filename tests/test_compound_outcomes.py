"""Regression for a pytest call failure followed by a teardown skip."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ten_test_doctor.gate import audit, main


class CompoundOutcomeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.report = self.root / 'report.xml'

    def test_compound_counts_as_one_case_in_both_orders(self):
        for children in ('<failure/><skipped/>', '<skipped/><failure/>'):
            with self.subTest(children=children):
                case = f'<testcase classname="s" name="a">{children}</testcase>'
                self.report.write_text(f'<testsuite>{case}</testsuite>', encoding='utf-8')
                result = audit({('s', 'a')}, [self.report])
                self.assertEqual(result['reported'], 1)
                self.assertEqual(result['duplicates'], [])
                self.assertEqual(result['nonpassing'], [['s', 'a', 'failure'], ['s', 'a', 'skipped']])
                self.assertFalse(result['ok'])
                result = audit({('s', 'a')}, [self.report, self.report])
                self.assertEqual(result['reported'], 2)
                self.assertEqual(result['duplicates'], [['s', 'a', 2]])
                self.assertFalse(result['ok'])

    def test_other_unverified_combinations_still_invalid(self):
        for children in ('<failure/><error/>', '<failure/><error/><skipped/>'):
            with self.subTest(children=children):
                self.report.write_text(f'<testsuite><testcase classname="s" name="a">{children}</testcase></testsuite>', encoding='utf-8')
                with self.assertRaises(ValueError):
                    audit({('s', 'a')}, [self.report])

    def test_real_pytest_failure_with_teardown_skip(self):
        source = self.root / 'test_compound.py'
        source.write_text('import pytest\n@pytest.fixture\ndef fixture():\n    yield\n    pytest.skip("late skip")\ndef test_case(fixture):\n    assert False\n', encoding='utf-8')
        env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
        for key in ('PYTEST_ADDOPTS', 'PYTEST_PLUGINS'):
            env.pop(key, None)
        for family, mode in [('xunit1', 'file'), ('xunit2', 'pair')]:
            with self.subTest(family=family):
                run = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-o', f'junit_family={family}', f'--junitxml={self.report}', source.name], cwd=self.root, env=env, capture_output=True, timeout=30)
                self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
                ident = ('test_compound', 'test_case')
                if mode == 'file':
                    ident = ('test_compound.py', *ident)
                result = audit({ident}, [self.report], identity=mode)
                self.assertFalse(result['ok'])
                self.assertEqual(result['reported'], 1)
                self.assertEqual(result['duplicates'], [])
                self.assertEqual(result['nonpassing'], [[*ident, 'failure'], [*ident, 'skipped']])

    def test_cli_reports_mismatch_not_invalid_input(self):
        manifest = self.root / 'manifest.json'
        manifest.write_text('[ ["s", "a"] ]', encoding='utf-8')
        self.report.write_text('<testsuite><testcase classname="s" name="a"><failure/><skipped/></testcase></testsuite>', encoding='utf-8')
        self.assertEqual(main([str(manifest), str(self.report)]), 1)
