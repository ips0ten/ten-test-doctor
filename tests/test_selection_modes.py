"""Integration checks for pytest modes that succeed without running a test."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SelectionModesTests(unittest.TestCase):
    def test_nonexecuting_modes_do_not_pass_the_gate(self):
        fixture = (
            "from pathlib import Path\n"
            "import pytest\n\n"
            "@pytest.fixture\n"
            "def prepared():\n"
            "    Path('prepared.marker').touch()\n\n"
            "def test_a(prepared):\n"
            "    Path('executed.marker').touch()\n"
        )
        families = (
            ('pair', ['test_sample', 'test_a']),
            ('file', ['test_sample.py', 'test_sample', 'test_a']),
        )
        cases = (
            ((), 0, True, True),
            (('--setup-only',), 2, True, False),
            (('--collect-only',), 1, False, False),
        )
        env = dict(os.environ)
        env.pop('PYTEST_ADDOPTS', None)
        env.pop('PYTEST_PLUGINS', None)
        env['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'

        for identity, required in families:
            for flags, expected_code, prepared, executed in cases:
                with self.subTest(identity=identity, flags=flags), tempfile.TemporaryDirectory() as tmp:
                    cwd = Path(tmp)
                    (cwd / 'test_sample.py').write_text(fixture, encoding='utf-8')
                    (cwd / 'manifest.json').write_text(json.dumps([required]), encoding='utf-8')
                    result = subprocess.run(
                        [sys.executable, str(ROOT / 'run_gate.py'), '--identity', identity,
                         'manifest.json', '--', *flags, 'test_sample.py'],
                        cwd=cwd, env=env, capture_output=True, timeout=30,
                    )
                    self.assertEqual(result.returncode, expected_code, result.stderr.decode(errors='replace'))
                    self.assertEqual((cwd / 'prepared.marker').exists(), prepared)
                    self.assertEqual((cwd / 'executed.marker').exists(), executed)
                    if expected_code == 2:
                        self.assertEqual(result.stdout, b'')
                    else:
                        audit = json.loads(result.stdout)
                        self.assertEqual(audit['pytest_exit_code'], 0)
                        self.assertEqual(audit['ok'], executed)
                        self.assertEqual(audit['report']['missing'], [] if executed else [required])
