"""Local API contract and synthetic duplicate-report regression cases."""
from pathlib import Path
import tempfile
import unittest

from ten_test_doctor.gate import audit


class AuditContractTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.report = Path(tmp.name) / 'report.xml'

    def write(self, xml):
        self.report.write_text(xml, encoding='utf-8')
        return [self.report]

    def test_empty_expected_is_invalid_even_for_empty_report(self):
        with self.assertRaises(ValueError):
            audit(set(), self.write('<testsuite/>'))

    def test_wrong_shape_is_invalid(self):
        paths = self.write('<testsuite/>')
        for expected, mode in [({('s',)}, 'pair'), ({('s', 'a')}, 'file'),
                               ({('s', '')}, 'pair'), ({('s', 1)}, 'pair'),
                               ({'sa'}, 'pair'), ([('s', 'a')], 'pair')]:
            with self.subTest(expected=expected, mode=mode), self.assertRaises(ValueError):
                audit(expected, paths, identity=mode)

    def test_frozen_manifest_remains_accepted(self):
        paths = self.write('<testsuite><testcase classname="s" name="a"/></testsuite>')
        self.assertTrue(audit(frozenset({('s', 'a')}), paths)['ok'])

    def test_retry_fake_pass_cannot_mask_failure_in_either_order(self):
        ok = '<testcase classname="s" name="a"/>'
        failed = '<testcase classname="s" name="a"><failure/></testcase>'
        for entries in (ok + failed, failed + ok):
            with self.subTest(entries=entries):
                paths = self.write('<testsuite tests="1" failures="1">' + entries + '</testsuite>')
                result = audit({('s', 'a')}, paths)
                self.assertFalse(result['ok'])
                self.assertEqual(result['duplicates'], [['s', 'a', 2]])
                self.assertEqual(result['nonpassing'], [['s', 'a', 'failure']])

    def test_ambiguous_passing_retry_rejected(self):
        case = '<testcase classname="s" name="a"/>'
        with self.assertRaises(ValueError):
            audit({('s', 'a')}, self.write('<testsuite tests="1">' + case * 2 + '</testsuite>'))
        result = audit({('s', 'a')}, self.write('<testsuite tests="2">' + case * 2 + '</testsuite>'))
        self.assertFalse(result['ok'])
        self.assertEqual(result['duplicates'], [['s', 'a', 2]])


if __name__ == '__main__':
    unittest.main()
