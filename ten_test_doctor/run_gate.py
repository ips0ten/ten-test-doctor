"""Run trusted pytest arguments once and validate a fresh report and exit code."""
import argparse
import math
from pathlib import Path
import subprocess
import sys
import tempfile

from .gate import audit, load_expected, ET, DefusedXmlException, write_json


def positive_seconds(value):
    try:
        seconds = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timeout must be a positive finite number") from exc
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("timeout must be a positive finite number")
    return seconds


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--identity', choices=('pair', 'file'), default='pair')
    parser.add_argument('--timeout', type=positive_seconds, metavar='SECONDS',
                        help='optional pytest process timeout; not process-tree containment')
    parser.add_argument('manifest')
    parser.add_argument('pytest_args', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    extra = args.pytest_args
    if extra and extra[0] == '--':
        extra = extra[1:]
    try:
        expected = load_expected(args.manifest, identity=args.identity)
        with tempfile.TemporaryDirectory(prefix='ten-test-doctor-') as directory:
            report = Path(directory) / 'report.xml'
            family = 'xunit1' if args.identity == 'file' else 'xunit2'
            cmd = [sys.executable, '-m', 'pytest', '-o', f'junit_family={family}',
                   f'--junitxml={report}', *extra]
            try:
                completed = subprocess.run(cmd, stdout=sys.stderr, stderr=sys.stderr,
                                           check=False, timeout=args.timeout)
            except subprocess.TimeoutExpired:
                # Never audit a report from an interrupted run, even if it exists.
                result = {'pytest_exit_code': None, 'report': None, 'ok': False,
                          'error': 'pytest process timed out', 'timeout_seconds': args.timeout}
            else:
                result = {'pytest_exit_code': completed.returncode, 'report': None, 'ok': False}
                if report.is_file():
                    result['report'] = audit(expected, [report], identity=args.identity)
                    result['ok'] = completed.returncode == 0 and result['report']['ok']
                else:
                    result['error'] = 'fresh report missing'
    except (ValueError, OSError, ET.ParseError, DefusedXmlException, RecursionError) as exc:
        print('invalid input or execution: ' + type(exc).__name__, file=sys.stderr)
        return 2
    write_json(result)
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
