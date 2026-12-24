import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

from ten_test_doctor.gate import audit, load_expected, main

ROOT = Path(__file__).resolve().parents[1]


class PassingCountTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'report.xml'
        self.expected = {('s', 'a')}

    def write(self, xml):
        self.path.write_text(xml, encoding='utf-8')
        return self.path

    def suite(self, attrs='', child=''):
        return f'<testsuite {attrs}><testcase classname="s" name="a">{child}</testcase></testsuite>'

    def test_four_false_acceptances(self):
        for attrs in ('tests="2"', 'failures="1"', 'errors="1"', 'skipped="1"'):
            with self.subTest(attrs=attrs), self.assertRaises(ValueError):
                audit(self.expected, [self.write(self.suite(attrs))])

    def test_absent_and_valid_counts(self):
        for attrs in ('', 'tests="01" failures="0" errors="00" skipped="0"'):
            with self.subTest(attrs=attrs):
                self.assertTrue(audit(self.expected, [self.write(self.suite(attrs))])['ok'])

    def test_malformed_counts(self):
        for value in ('', '-1', '1.0', ' 1', '١', '9'*5000):
            with self.subTest(value=value[:15]), self.assertRaises(ValueError):
                audit(self.expected, [self.write(self.suite(f'tests="{value}"'))])

    def test_wrapper_count(self):
        for attrs in ('tests="2"', 'errors="1"'):
            with self.subTest(attrs=attrs), self.assertRaises(ValueError):
                audit(self.expected, [self.write(f'<testsuites {attrs}>{self.suite()}</testsuites>')])
        self.assertTrue(audit(self.expected, [self.write(f'<testsuites tests="1">{self.suite()}</testsuites>')])['ok'])

    def test_empty_suite_with_hidden_tests(self):
        with self.assertRaises(ValueError):
            audit(self.expected, [self.write(f'<testsuites>{self.suite()}<testsuite tests="1"/></testsuites>')])

    def test_failed_suite_still_rejected(self):
        r = audit(self.expected, [self.write(self.suite('tests="2" failures="1"', '<failure/>'))])
        self.assertFalse(r['ok'])
        self.assertEqual(r['nonpassing'], [['s', 'a', 'failure']])

    def test_invalid_counts_cli_exit(self):
        manifest = self.path.with_suffix('.json')
        manifest.write_text(json.dumps(list(self.expected)), encoding='utf-8')
        self.assertEqual(main([str(manifest), str(self.write(self.suite('errors="1"')))]), 2)

    def test_real_pytest_report_both_families(self):
        for family in ('xunit1', 'xunit2'):
            with self.subTest(family=family):
                env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD='1', TEN_SKIP_GAMMA='0')
                run = subprocess.run([sys.executable, '-m', 'pytest', '-q',
                                      '-o', f'junit_family={family}',
                                      f'--junitxml={self.path}', 'fixtures/test_sample.py'],
                                     cwd=ROOT, env=env, capture_output=True, timeout=30)
                self.assertEqual(run.returncode, 0, run.stderr)
                expected = load_expected(ROOT / 'fixtures/expected.json')
                self.assertTrue(audit(expected, [self.path])['ok'])
                if family == 'xunit1':
                    fixture_path = os.path.join('fixtures', 'test_sample.py')
                    triples = {(fixture_path, *pair) for pair in expected}
                    file_audit = audit(triples, [self.path], identity='file')
                    self.assertTrue(file_audit['ok'], file_audit)
                tree = ET.parse(self.path)
                tree.getroot().find('testsuite').set('tests', '5')
                tree.write(self.path, encoding='utf-8')
                with self.assertRaises(ValueError):
                    audit(expected, [self.path])

    def test_real_double_failure_is_rejected(self):
        source = self.path.parent / 'test_double.py'
        source.write_text("import pytest\n@pytest.fixture\ndef broken():\n    yield\n    assert False\ndef test_both(broken):\n    assert False\n", encoding='utf-8')
        env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
        run = subprocess.run([sys.executable, '-m', 'pytest', '-q',
                              f'--junitxml={self.path}', source.name],
                             cwd=source.parent, env=env, capture_output=True, timeout=30)
        self.assertEqual(run.returncode, 1, run.stderr)
        result = audit({('test_double', 'test_both')}, [self.path])
        self.assertFalse(result['ok'])
        self.assertEqual({case[-1] for case in result['nonpassing']}, {'error', 'failure'})
