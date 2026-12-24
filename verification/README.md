# Optional local pytest-xdist integration probe (24 December 2026)

The supported claim is limited to the synthetic fixtures here. Tested the
actual source runner `run_gate.py` at base commit
`bd0a97922069daa4d4a751ce0136ac93bcfbf3cf` with pytest 9.0.2,
pytest-xdist 3.9.0 and execnet 2.1.2 in two independently populated Linux
x86-64 virtual environments (CPython 3.12.16 and 3.13.5). No runtime code,
runtime dependency, or default CI matrix was changed.

There are 11 scenarios per identity mode, for 22 actual runner invocations
per interpreter. The two sets of normalized case results match exactly.

| Scenario | Expected and observed wrapper exit |
| --- | --- |
| Serial (-n 0), load, loadscope, loadgroup, worksteal (2 workers) | 0 |
| Select only 3 of 4 manifest identities | 1 |
| Replace one required identity with another, same passing count | 1 |
| Skip, fail | 1 |
| each: two executions per identity, with zero pytest exit | 1 |
| Synthetic worker exit, no restart | 1 |

All five valid scenarios passed and all six invalid scenarios were rejected
in both pair/xunit2 and file/xunit1 modes on each interpreter. The missing,
replacement, skip and each cases returned zero from pytest itself; identity
and case-outcome checks rejected them. Worker-crash tests deliberately stop
only their own synthetic process with code 17; the xdist controller returned
1, and the gate reported a nonpassing error for the required identity. The
body-start markers independently show which synthetic fixture entered its
body, not that its assertions passed. For crash cases, the ordering and
number of other tests that complete may depend on scheduling; the script
checks rejection and the target error, not exact worker assignment.

## Reproduce

From a disposable source checkout with Python 3.12 or 3.13 and normal
assertions enabled:

```sh
python -m venv .venv-xdist
. .venv-xdist/bin/activate
python -m pip install -r verification/requirements-xdist.txt
python scripts/xdist_receipt.py > /tmp/ten-xdist-replay.json
```

Compare the retained JSON for the corresponding interpreter. The script
disables automatic plugin loading, explicitly enables xdist, uses fresh
temporary fixture directories, a 20-second direct runner timeout, and a
35-second outer command timeout. Run it only on trusted local systems.
The normalized receipts retain the exact arguments, audit diagnostics and
fixture counts, not raw XML or process stderr. They are developer evidence,
not secure attestation.

## Native CI coverage

A separate [integration workflow](../.github/workflows/xdist-receipt.yml)
runs this same script, with assertions enabled, on the exact head of
pull requests from this repository using CPython 3.13.5 and pinned
dependencies. The matrix requests Ubuntu 24.04, Windows Server 2022 and
the current macOS hosted runner. Each job prints its receipt to the
Actions log on success; failures fail the job without suppressing output.
On 24 December 2026, [Actions run 51574742382](https://github.com/ips0ten/ten-test-doctor/actions/runs/51574742382) completed all three hosted jobs at exact head `dae3fc5407f0b04f4da717eb624b99a02516a9da`. The Ubuntu and Windows results are the original successful executions (carried forward after the retry), and the macOS job succeeded on attempt 2. Each log records CPython 3.13.5, pytest 9.0.2, pytest-xdist 3.9.0, defusedxml 0.7.1 and execnet 2.1.2.

| Hosted platform / job log | Valid accepted | Invalid rejected | Retained normalized receipt |
| --- | ---: | ---: | --- |
| [Ubuntu 24.04 x86-64](https://github.com/ips0ten/ten-test-doctor/actions/runs/51574742382/job/159401834523) | 10/10 | 12/12 | [Identical local receipt](xdist-linux-py313.json) |
| [Windows Server 2022 AMD64](https://github.com/ips0ten/ten-test-doctor/actions/runs/51574742382/job/159401834600) | 10/10 | 12/12 | [JSON](xdist-hosted-windows-amd64-py313.json) |
| [macOS arm64](https://github.com/ips0ten/ten-test-doctor/actions/runs/51574742382/job/159564724246) | 10/10 | 12/12 | [JSON](xdist-hosted-macos-arm64-py313.json) |

The 66 hosted invocations (22 per platform) are distinct from the 44 earlier local invocations. Each case's wrapper exit, audit outcome and pytest exit matched the expected result in both identity modes. The complete case arrays match exactly after JSON parsing; the hosted Windows and macOS receipts are normalized JSON extracted from the referenced job logs, not additional executions or cryptographic attestations. The normalized Ubuntu hosted receipt is byte-for-byte identical to the retained local Linux Python 3.13 receipt, so that file is linked instead of adding a duplicate. These receipts do not establish macOS core/wheel coverage or reproduce the separate JUnit identity study.

Official xdist documentation: [distribution modes](https://pytest-xdist.readthedocs.io/en/stable/distribution.html)
and [worker crashes](https://pytest-xdist.readthedocs.io/en/stable/crash.html).

Not verified: macOS Intel or other platform configurations, remote workers, worker restart
behavior, retries, other plugins/versions, large suites or whole-process-tree
containment. This is a closed manifest contract: intentionally running
every test on every worker in each mode is correctly rejected by this
particular manifest, not a defect of xdist.
