import json
from pathlib import Path
import tempfile
import unittest
from gate import audit, load_expected, read_report, main
from defusedxml.common import DefusedXmlException


class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.expected = {('suite', 'a'), ('suite', 'b')}

    def file(self, text, name='report.xml'):
        path = self.root / name
        path.write_text(text, encoding='utf-8')
        return path

    def report(self, *cases, name='report.xml'):
        return self.file('<testsuites><testsuite>'+''.join(cases)+'</testsuite></testsuites>', name)

    def case(self, name, child=''):
        return f'<testcase classname="suite" name="{name}">{child}</testcase>'

    def test_complete(self):
        self.assertTrue(audit(self.expected, [self.report(self.case('a'),self.case('b'))])['ok'])

    def test_missing(self):
        self.assertEqual(audit(self.expected, [self.report(self.case('a'))])['missing'], [('suite','b')])

    def test_wrong_identity_same_count(self):
        result = audit(self.expected, [self.report(self.case('a'), self.case('c'))])
        self.assertFalse(result['ok'])
        self.assertEqual(result['unexpected'], [('suite','c')])
        self.assertEqual(result['reported'], result['expected'])

    def test_duplicate_shards(self):
        a = self.report(self.case('a'))
        self.assertEqual(audit(self.expected, [a,a])['duplicates'], [['suite','a',2]])

    def test_two_shards(self):
        a = self.report(self.case('a'))
        b = self.report(self.case('b'), name='b.xml')
        self.assertTrue(audit(self.expected, [a,b])['ok'])

    def test_skip_fail_error(self):
        for status in ('skipped','failure','error'):
            with self.subTest(status=status):
                r = audit(self.expected,[self.report(self.case('a',f'<{status}/>'),self.case('b'))])
                self.assertEqual(r['nonpassing'], [['suite','a',status]])
                self.assertFalse(r['ok'])

    def test_dtd_rejected(self):
        p = self.file('<!DOCTYPE testsuite [<!ENTITY x "x">]><testsuite/>')
        with self.assertRaises(DefusedXmlException): list(read_report(p))

    def test_unknown_retry_extension_rejected(self):
        p = self.report(self.case('a','<flakyFailure/>'))
        with self.assertRaises(ValueError): list(read_report(p))

    def test_duplicate_manifest_rejected(self):
        p = self.file(json.dumps([['s','a'],['s','a']]), 'manifest.json')
        with self.assertRaises(ValueError): load_expected(p)

    def test_empty_manifest_rejected(self):
        with self.assertRaises(ValueError): load_expected(self.file('[]'))

    def test_missing_name_rejected(self):
        with self.assertRaises(ValueError): list(read_report(self.report('<testcase classname="suite"/>')))

    def test_size_limit(self):
        with self.assertRaises(ValueError): list(read_report(self.file('x'*(2*1024*1024+1))))

    def test_invalid_xml_exit(self):
        manifest = self.file('[ ["suite","a"] ]','manifest.json')
        self.assertEqual(main([str(manifest),str(self.file('<bad'))]),2)

    def test_empty_report_is_not_success(self):
        self.assertFalse(audit(self.expected,[self.report()])['ok'])


if __name__ == '__main__': unittest.main()
