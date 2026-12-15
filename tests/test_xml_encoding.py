import contextlib
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from ten_test_doctor import gate, run_gate


class XmlEncodingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.manifest = self.root / 'manifest.json'
        self.manifest.write_text('[ ["suite", "a"] ]', encoding='utf-8')
        self.report = self.root / 'report.xml'

    def test_unknown_encoding_is_invalid_input(self):
        self.report.write_bytes(b'<?xml version="1.0" encoding="invalid-codec"?><testsuite/>')
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gate.main([str(self.manifest), str(self.report)]), 2)
        self.assertIn('invalid input', err.getvalue())
        self.assertNotIn('Traceback', err.getvalue())

    def test_utf16_is_supported(self):
        self.report.write_bytes(('<?xml version="1.0" encoding="UTF-16"?>'
                                 '<testsuite tests="1"><testcase classname="suite" name="a"/></testsuite>').encode('utf-16'))
        self.assertTrue(gate.audit({('suite', 'a')}, [self.report])['ok'])

    def test_runner_rejects_unknown_encoding(self):
        def simulate(cmd, **kwargs):
            path = next(x.split('=', 1)[1] for x in cmd if x.startswith('--junitxml='))
            Path(path).write_bytes(b'<?xml version="1.0" encoding="invalid-codec"?><testsuite/>')
            return subprocess.CompletedProcess(cmd, 0)
        err = io.StringIO()
        with patch.object(run_gate.subprocess, 'run', side_effect=simulate), contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(run_gate.main([str(self.manifest)]), 2)
        self.assertIn('invalid input or execution', err.getvalue())
        self.assertNotIn('Traceback', err.getvalue())
