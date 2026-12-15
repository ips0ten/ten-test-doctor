"""Verify installed CLI from a directory outside the source checkout."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import site
import sys
import tempfile
import venv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wheel_dir')
    parser.add_argument('--offline-deps', action='store_true', help='reuse parent interpreter dependencies; not a clean dependency-install test')
    args = parser.parse_args()
    wheels = sorted(Path(args.wheel_dir).resolve().glob('*.whl'))
    if len(wheels) != 1:
        raise SystemExit('expected exactly one wheel')
    env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
    env.pop('PYTHONPATH', None)
    env.pop('PYTHONHOME', None)
    env.pop('PYTEST_ADDOPTS', None)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        venv.EnvBuilder(with_pip=True, system_site_packages=False).create(root / 'env')
        bin_dir = root / 'env' / ('Scripts' if os.name == 'nt' else 'bin')
        suffix = '.exe' if os.name == 'nt' else ''
        python = bin_dir / ('python' + suffix)
        install = [str(python), '-m', 'pip', 'install']
        if args.offline_deps:
            # The review machine already has dependencies in its parent venv.
            child_site = subprocess.check_output([str(python), '-c',
                'import sysconfig; print(sysconfig.get_path("purelib"))'],
                cwd=root, env=env, text=True).strip()
            (Path(child_site) / 'review_dependencies.pth').write_text(
                ''.join(str(Path(p).resolve()) + '\n' for p in site.getsitepackages()), encoding='utf-8')
            install += ['--no-deps', '--no-index']
        target = str(wheels[0]) if args.offline_deps else str(wheels[0]) + '[runner]'
        subprocess.run([*install, '--force-reinstall', target], cwd=root, env=env,
                       check=True, timeout=90)
        check = 'import pathlib,sys,ten_test_doctor; assert pathlib.Path(ten_test_doctor.__file__).is_relative_to(sys.prefix)'
        subprocess.run([str(python), '-c', check], cwd=root, env=env, check=True, timeout=15)
        (root / 'manifest.json').write_text(json.dumps([['test_sample','test_a']]), encoding='utf-8')
        (root / 'test_sample.py').write_text('def test_a(): pass\n', encoding='utf-8')
        (root / 'report.xml').write_text('<testsuite><testcase classname="test_sample" name="test_a"/></testsuite>', encoding='utf-8')
        cases = [
            ('ten-test-doctor', ['manifest.json', 'report.xml'], 0),
            ('ten-test-doctor-run', ['--timeout', '20', 'manifest.json', '--', 'test_sample.py'], 0),
        ]
        for name, args, expected in cases:
            run = subprocess.run([str(bin_dir / (name + suffix)), *args], cwd=root,
                                 env=env, capture_output=True, text=True, timeout=40)
            if run.returncode != expected or json.loads(run.stdout)['ok'] is not True:
                raise RuntimeError(f'{name} failed: {run.returncode} {run.stderr}')
            print(f'{name}: installed entry point passed')
        (root / 'manifest.json').write_text(json.dumps([['test_sample','test_missing']]), encoding='utf-8')
        for name, args, _ in cases:
            run = subprocess.run([str(bin_dir / (name + suffix)), *args], cwd=root,
                                 env=env, capture_output=True, text=True, timeout=40)
            if run.returncode != 1 or json.loads(run.stdout)['ok'] is not False:
                raise RuntimeError(f'{name} incorrectly accepted missing identity: {run.returncode}')
            print(f'{name}: missing identity rejected')


if __name__ == '__main__':
    main()
