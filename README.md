# Ten Test Doctor

Experimental, AI-assisted CI validation toolkit from Ten. **Review candidate, not a production release.**

Ten Test Doctor checks whether a collection of JUnit XML test results matches an independently maintained manifest of required test identities. It rejects missing, unexpected, repeated, failed, errored, or skipped cases. The optional runner executes pytest once, checks its actual process exit code, and audits a fresh report generated in a temporary directory.

## Requirements

Python 3.11+ (verified on Linux with Python 3.13.5). Runtime dependency: `defusedxml==0.7.1`. To use the runner, install pytest (`pytest==9.0.2` used in development).

```sh
python -m pip install -r requirements-dev.txt
python -B -m unittest discover -s tests -v
```

## Install the review package

This alpha source (`0.1.0a5`) is available in [pull request #1](https://github.com/ips0ten/ten-test-doctor/pull/1). No GitHub Release or PyPI package has been published. Install from the reviewed source checkout:

```sh
python -m pip install .
ten-test-doctor --help
```

For the optional pytest runner, use `python -m pip install ".[runner]"` and `ten-test-doctor-run --help`. Both installed commands accept the same arguments as the source-checkout commands below. No generic `gate` module is installed into the environment.

Build a wheel and smoke-test it outside the source checkout:

```sh
python -m pip install -r requirements-dev.txt
python -m pip wheel --no-deps --wheel-dir dist .
python scripts/smoke_wheel.py dist
python scripts/smoke_wire_wheel.py dist
```

When either CLI entry point emits JSON, stdout uses UTF-8 even if `PYTHONIOENCODING` selects another encoding. The wire-format smoke test checks successful and missing-test results under UTF-8, UTF-16LE and CP500.

For a disconnected review environment with preinstalled dependencies, add `--offline-deps` to the smoke command. This tests the installed package and entry points but not clean dependency installation. GitHub Actions runs the wheel and wire smoke tests with dependency installation.

## Audit existing JUnit XML reports

In the default `pair` mode, `manifest.json` is a JSON list of unique `[classname, name]` pairs:

```json
[["test_sample", "test_a"]]
```

```sh
python gate.py manifest.json reports/report.xml
```

The optional `file` mode uses `[file, classname, name]` triples and requires JUnit XML `file` attributes (for pytest, configure `junit_family=xunit1`). This avoids some identity collisions that are not representable in xunit2 output. The manifest must be maintained independently of the report being evaluated. For direct Python calls, `audit(expected, paths, identity=...)` requires a nonempty `set` or `frozenset` of valid identity tuples; invalid inputs raise `ValueError`.

For otherwise passing suites and their `testsuites` wrapper, optional `tests`, `failures`, `errors`, and `skipped` attributes must agree with the detailed cases. Missing attributes remain supported; contradictory or malformed counts are invalid input (exit 2). Already nonpassing suites remain rejected without enforcing count equality, since pytest can emit multiple entries for a failed test with a teardown error. A pytest testcase combining a skip with a call failure or fixture error is counted once in `reported` and lists both outcomes in `nonpassing` (exit 1, never a pass). The low-level `read_report` iterator emits an identity/outcome pair for each outcome, so use `audit` to count testcase elements. Other compound outcome combinations remain unsupported (exit 2). This is not a generic JUnit schema validator or a report-authenticity check.

```sh
python gate.py --identity file manifest-file.json reports/xunit1.xml
```

## Execute pytest and validate a fresh report

```sh
python run_gate.py --timeout 120 manifest.json -- tests/
python run_gate.py --identity file --timeout 120 manifest-file.json -- tests/
```

Exit codes: `0` match and successful execution, `1` mismatch, failed test or timeout, `2` invalid input or execution error. `--timeout` is optional and accepts a finite positive number of seconds.

The wrapper's exit status is separate from `pytest_exit_code` in the JSON result. Exit `2` can leave stdout empty and put the diagnostic on stderr. Check the wrapper status and whether stdout is present before parsing it; exit `1` can still carry a JSON result.

## Safety and known limits

- Run only **trusted** test suites: `run_gate.py` runs pytest with the provided arguments. It is not a sandbox.
- Timeout applies to the direct pytest process, **not** its whole descendant tree. Descendants can survive or keep inherited pipes open.
- A non-strict XPASS (an expected failure that unexpectedly passes) is represented as an ordinary passing testcase by pytest XML. To reject XPASS for markers that inherit the policy, pass `-o xfail_strict=true` to pytest (or configure that setting in the project). An explicit `@pytest.mark.xfail(strict=False)` overrides the project policy; review those markers separately. The gate cannot infer non-strict XPASS from XML alone.
- pytest 9.0.2 subtests (including unittest `subTest`) may increase a passing suite's count without emitting separate testcase identities. The gate fails closed on that mismatch (exit 2); it cannot verify which individual subtests ran. Use separately collected parametrized cases when each identity is required. See the [native subtest boundary study](verification/SUBTEST-BOUNDARY.md).
- Report identities are not necessarily unique native pytest collection IDs. In a [native boundary check](verification/JUNIT-IDENTITY.md), opting out of default parameter-ID escaping made different test instances in the same file produce the same JUnit identity, even in file mode. Keep default escaping, use stable report-safe IDs, and validate the intended-to-reported identity mapping independently.
- This tool does **not** attest the test source, protect against forged XML, or guarantee that a manifest is complete. A stale XML file supplied directly to `gate.py` cannot be distinguished from a fresh one. Prefer `run_gate.py` for fresh-report checks.
- Supports a narrow subset of pytest JUnit XML with `testsuite` or `testsuites` roots, a maximum of 64 reports and 2 MiB per input file. DTDs and external entities are rejected. Other reporters may emit unsupported metadata.
- [GitHub Actions run 49817576490](https://github.com/ips0ten/ten-test-doctor/actions/runs/49817576490) passed all six jobs at commit `048eecc`: Ubuntu, macOS, and Windows on Python 3.11 and 3.13, including the unit suite, wheel build, installed-wheel smoke, and UTF-8 wire checks. The earlier run below is historical.
- [GitHub Actions run 49528408559](https://github.com/ips0ten/ten-test-doctor/actions/runs/49528408559) tested commit `bae6014`: all four Ubuntu and macOS jobs passed unit, wheel, and wire checks on Python 3.11 and 3.13. Both Windows jobs failed during the unit suite and skipped wheel and wire checks. This result applies to that commit only.
- [GitHub Actions run 51574742404](https://github.com/ips0ten/ten-test-doctor/actions/runs/51574742404) tested PR merge commit `5c30445` (head `dae3fc5`, base `1e195a1`, identical tree to the head): four Ubuntu/Windows jobs passed 61 unit tests each, wheel build, installed-wheel smoke and wire checks on Python 3.11 and 3.13. Both macOS jobs were cancelled before test steps, including after retry; no current macOS core/wheel result.
- A limited [pytest-xdist integration probe](verification/README.md) verified 44 synthetic local runs on Linux and a further 66 hosted fixture runs across Linux x86-64, Windows AMD64 and macOS arm64 at head `dae3fc5`, with pytest 9.0.2 and xdist 3.9.0. Remote workers, macOS Intel and other platform configurations, worker restarts, malicious processes, high-load timing, and long-run performance remain unverified. The separate JUnit identity study was not run on macOS.
- The code is AI-assisted and currently awaits independent copyright/security review and any required Ten dot approval. Apache or other third-party source code was not intentionally copied into this candidate.

## License

MIT; see `LICENSE`. Copyright (c) 2026 Ten. Rights review is pending before an approved release.

## Background / scope

- [dorny/test-reporter #820](https://github.com/dorny/test-reporter/issues/820#issuecomment-5830724255) records a request for expected-test validation that the maintainer closed as out of scope. Test Doctor is a separate, opt-in check for trusted pytest runs with a project-owned manifest. It complements, rather than replaces, a report dashboard.
- https://github.com/pytest-dev/pytest-xdist/issues/1417
- https://github.com/pytest-dev/pytest-timeout/issues/189
- https://github.com/junit-team/junit-framework/issues/5409

These are motivation and adjacent examples, **not** evidence that this prototype is unique or that any upstream maintainers endorse it.

Unknown XML encoding declarations are treated as invalid input (exit 2), not an unhandled parser exception. UTF-16 was verified locally. This is a parser error-handling fix, not a new XML dialect or security isolation feature.
