# Native pytest JUnit identity projection: exploratory boundary check

Test Doctor compares identities **as represented in the report**, not pytest's
native collection IDs. In particular, a visual escape written by pytest's XML
reporter can be indistinguishable from a literal string in a test name.
Adding the file attribute does not resolve ambiguity within the same file.

## Question and scope

Does keeping pytest's default parameter-ID escaping distinguish two synthetic
instances of the same test, while opting out of that escaping can make their
reported identities coincide? The source-level prediction was based on the
[pytest 9.0.2 JUnit reporter](https://github.com/pytest-dev/pytest/blob/9.0.2/src/_pytest/junitxml.py),
the [pytest parametrization guide](https://docs.pytest.org/en/9.0.x/how-to/parametrize.html),
and [XML 1.0 character constraints](https://www.w3.org/TR/xml/#charsets).
This is not a new XML format or a security evaluation.

The fixture uses two distinct explicit parameter IDs in one file and
independently records which case entered its test body. It selects each case
alone and then both. Before observing the report, it defines a singleton
manifest for the first case's predicted report identity. No manifest is
derived from the evaluated XML. The test covers default escaping and the
documented opt-out setting, both pair/xunit2 and file/xunit1. The ledger checks
actual selection, not broader assertion or test quality.

## Results (24 December 2026)

The 24 local native pytest executions and 24 auditor invocations used pytest
9.0.2, defusedxml 0.7.1, Linux x86-64 and CPython 3.12.16 / 3.13.5.
Test Doctor's exact reviewed source is tree
`e79fa8fa09e0b5d1f1a5413297584325b77c1d08` at
[5a88e67](https://github.com/ips0ten/ten-test-doctor/commit/5a88e67d07d800643d05d7d347eef34604b76863).
The two normalized 12-case receipts agree identically apart from the Python
version. All native pytest exits were zero.

| Escaping | First alone | Second alone | Both |
| --- | --- | --- | --- |
| Default (four cells per selection) | 4/4 accepted | 4/4 rejected | 4/4 rejected |
| Opt-out (four cells per selection) | 4/4 accepted | 4/4 accepted | 4/4 rejected |

In the opt-out cells, collection IDs are still distinct, while the two
reported names coincide. The second-alone case is therefore indistinguishable
from the expected first-alone case on the identity/status/count observations
used by this auditor. When both run, duplicate counting still rejects the
report. This is a limitation of the observable identity projection even with
a fresh, successfully parsed report; it is not a hostile test or a claim that
pytest fails to execute the selected test.

An independent reviewer replayed the 24-run native auditor panel, reproduced
both normalized receipts byte-for-byte, and checked every audit field. The
reviewer also ran a separate 24-cell protocol with another XML-disallowed
character: 24 native runs plus 24 fresh-report runner invocations. With the
default escaping a two-required-identity manifest accepted both executions
in 4/4 cells; the opt-out collapsed the identities and rejected duplicates
in 4/4 cells. Four additional duplicate-manifest audits rejected invalid
input. Those are separate exploratory checks; the retained receipts here
are only for the reproducible singleton-manifest auditor panel.

## Reproduce

From the repository root in a disposable, trusted environment, with Python
3.12 or 3.13, install the pinned runner and runtime dependencies and run:

```sh
python -m venv .venv-identity
. .venv-identity/bin/activate
python -m pip install 'pytest==9.0.2' 'defusedxml==0.7.1'
python scripts/junit_identity_receipt.py
```

See [Python 3.12](junit-identity-linux-py312.json) and
[Python 3.13](junit-identity-linux-py313.json) receipts. The script disables
automatic plugin loading, uses a disposable directory, and retains normalized
identities, manifest, ledger and audit results rather than raw XML timestamps
or hostnames. AI-assisted exploratory development and independent agent
replay, not human peer review. No Windows/macOS, other pytest versions,
plugins, untrusted suites or real repositories were evaluated in this panel.

## Practical recommendation

Use stable, distinct report-safe parameter IDs and the default pytest escaping.
Check the mapping from intended collected IDs to report identities before
adopting a manifest; a single-case report cannot reveal an unobserved
collision. If native collection identity is the requirement, collect and
validate it using a separately defined source-side witness in a trusted
workflow. This would be a separate feature; a report-only parser cannot
recover identity information lost by the producer. Do not rename or discard
reported cases to make a manifest pass.
