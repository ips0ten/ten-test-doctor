import json
from pathlib import Path
import tempfile
import unittest
from gate import audit, load_expected, read_report, main

class FileIdentityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.a = ('test_pkg/test_case.py', 'test_pkg.test_case', 'test_same')
        self.b = ('test_pkg.test_case.py', 'test_pkg.test_case', 'test_same')
        self.expected = {self.a, self.b}

    def file(self, name, content):
        p = self.root / name
        p.write_text(content, encoding='utf-8')
        return p

    def report(self, *cases):
        return self.file('report.xml', '<testsuite>' + ''.join(cases) + '</testsuite>')

    def case(self, ident, child=''):
        f, c, n = ident
        return f'<testcase file="{f}" classname="{c}" name="{n}">{child}</testcase>'

    def test_distinguishes_paths(self):
        p = self.report(self.case(self.a), self.case(self.b))
        self.assertTrue(audit(self.expected, [p], identity='file')['ok'])
        self.assertFalse(audit({self.a[1:]}, [p])['ok'])

    def test_duplicate_path_cannot_replace_missing(self):
        r = audit(self.expected, [self.report(self.case(self.a), self.case(self.a))], identity='file')
        self.assertEqual(r['missing'], [self.b])
        self.assertEqual(r['duplicates'], [[*self.a, 2]])
        self.assertFalse(r['ok'])

    def test_missing_file_fails_closed(self):
        p = self.report('<testcase classname="test_pkg.test_case" name="test_same"/>')
        with self.assertRaises(ValueError): list(read_report(p, identity='file'))

    def test_wrong_file_rejected(self):
        r = audit(self.expected, [self.report(self.case(self.a), self.case(('other.py', *self.b[1:])))], identity='file')
        self.assertEqual(r['unexpected'], [('other.py', *self.b[1:])])

    def test_failure_rejected(self):
        r = audit(self.expected, [self.report(self.case(self.a, '<failure/>'), self.case(self.b))], identity='file')
        self.assertEqual(r['nonpassing'], [[*self.a, 'failure']])
        self.assertFalse(r['ok'])

    def test_manifest_mode_and_duplicate_validation(self):
        p = self.file('manifest.json', json.dumps([self.a, self.b]))
        self.assertEqual(load_expected(p, identity='file'), self.expected)
        with self.assertRaises(ValueError): load_expected(p)
        p = self.file('manifest.json', json.dumps([self.a, self.a]))
        with self.assertRaises(ValueError): load_expected(p, identity='file')

    def test_unicode_literal_path(self):
        ident = ('tests/اختبار.py', 'suite', 'case')
        self.assertTrue(audit({ident}, [self.report(self.case(ident))], identity='file')['ok'])

    def test_cli_rejects_pair_manifest_in_file_mode(self):
        p = self.file('manifest.json', json.dumps([self.a[1:]]))
        self.assertEqual(main(['--identity', 'file', str(p), str(self.report(self.case(self.a)))]), 2)

    def test_invalid_mode(self):
        with self.assertRaises(ValueError): load_expected('unused', identity='unknown')
