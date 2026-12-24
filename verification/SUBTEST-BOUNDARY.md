# Native pytest subtest reporting boundary

**Exploratory compatibility check, not a general validator or a peer-reviewed study.**

Question: Does pytest 9.0.2 JUnit XML identify separately executed subtests well enough for Test Doctor's exact required-identity contract, without weakening the passing-suite count check?

Pytest 9 integrated subtests into its core; see [the 9.0.x subtest documentation](https://docs.pytest.org/en/9.0.x/how-to/subtests.html) and [upstream issue #13876](https://github.com/pytest-dev/pytest/issues/13876). In the tested version, both pytest's `subtests` fixture and unittest's `subTest` can report multiple outcomes under one parent testcase. This is a report-representation boundary, not an assertion that pytest failed to execute the subtests.

## Reproduction

Using the unchanged gate/runner source at `0d94c21f2e80451e0775b14b25c6fe54c91b40e9`:

```sh
python -m pip install -r requirements-dev.txt
python scripts/subtest_boundary.py > observation.json
```

The script creates isolated synthetic test functions, explicit parent identities (and separately collected parameter identities), and temporary XML files. It runs pytest with plugin autoload disabled, audits the XML, then executes the same selected test via the real runner, which creates a separate fresh XML report. It prints normalized observed suite counters, testcase identities/outcome tags and exit statuses; it does not publish hostnames or local filesystem paths from raw reports. Each interpreter executes nine cases in each of two JUnit families: pair/xunit2 and file/xunit1.

Pinned pytest 9.0.2, defusedxml 0.7.1; Linux x86-64, CPython 3.12.16 and 3.13.5. Across both interpreters: 36 native pytest invocations, 36 existing-report audits, 36 runner invocations (each launches pytest in a separate run). These are repeated configurations over the same small fixture family, not 36 independent real-world projects.

## Observed results

Each row below was observed in both identity modes on both interpreters (four configurations). The gate's expected manifest is maintained separately from the report.

| Fixture | pytest exit | suite tests | testcase elements | audit / runner exit |
|---|---:|---:|---:|---:|
| Plain passing test | 0 | 1 | 1 | 0 / 0 |
| Empty subtest loop | 0 | 1 | 1 | 0 / 0 |
| Two passing pytest subtests | 0 | 3 | 1 | 2 / 2 |
| One passing, one failing pytest subtest | 1 | 3 | 1 | 1 / 1 |
| One passing, one skipped pytest subtest | 0 | 3 | 1 | 1 / 1 |
| Two passing unittest subtests | 0 | 3 | 1 | 2 / 2 |
| One passing, one failing unittest subtest | 1 | 3 | 1 | 1 / 1 |
| One passing, one skipped unittest subtest | 0 | 3 | 1 | 1 / 1 |
| Two parametrized collected tests (control) | 0 | 2 | 2 | 0 / 0 |

Twelve configurations were accepted, eight passing-subtest configurations were rejected as invalid input, and sixteen nonpassing-subtest configurations were rejected with exit 1. In the latter, native pytest's failed-subtest case emitted two failure elements and the unittest equivalent emitted one; both had a nonpassing parent. The skipped-subtest controls returned pytest exit zero but the gate still rejected them. See the normalized results for [3.12](subtest-boundary-linux-py312.json) and [3.13](subtest-boundary-linux-py313.json).

## Interpretation and decision

The passing-parent mismatch cannot distinguish a genuine aggregate containing unitemized subtests from an inconsistent aggregate using the currently supported XML fields. Silently accepting arbitrary excess counts would remove an existing validation guarantee, without revealing the subtests' identities. Keep strict count checks. Use separately collected parametrized tests when coverage of each identity matters: the two parameters were represented independently and accepted. The empty-loop control is a reminder that even a successful parent report does not establish its internal assertions or loop coverage.

This is not evidence about every test reporter, every pytest version, remote execution, other operating systems, or test-source authenticity. It does not establish that individual subtests have run merely because the parent passed. No runtime behavior was changed.
