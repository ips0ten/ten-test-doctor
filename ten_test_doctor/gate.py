"""Research prototype: compare expected test identities with pytest xunit2 or xunit1 reports."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException

LIMIT = 2 * 1024 * 1024


def read_bounded(path):
    with Path(path).open('rb') as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError('input exceeds 2 MiB')
    return data


def load_expected(path, *, identity="pair"):
    fields = identity_fields(identity)
    items = json.loads(read_bounded(path))
    if not isinstance(items, list) or not items:
        raise ValueError('expected a nonempty list of identity tuples')
    if any(not isinstance(x, list) or len(x) != len(fields) or
           any(not isinstance(v, str) or not v for v in x) for x in items):
        raise ValueError('invalid expected identity')
    counts = Counter(map(tuple, items))
    if any(n != 1 for n in counts.values()):
        raise ValueError('duplicate expected identity')
    return set(counts)


def identity_fields(identity):
    if identity == "pair":
        return ("classname", "name")
    if identity == "file":
        return ("file", "classname", "name")
    raise ValueError("unsupported identity mode")


def verify_passing_counts(element, count):
    """Reject inconsistent optional aggregates in otherwise passing pytest results.

    Failed suites are already rejected by audit; their counts can legitimately
    differ from testcase cardinality (e.g. a call failure plus teardown error).
    """
    for field, expected in (("tests", count), ("failures", 0),
                            ("errors", 0), ("skipped", 0)):
        value = element.get(field)
        if value is None:
            continue
        if (not value.isascii() or not value.isdecimal() or
                (value.lstrip("0") or "0") != str(expected)):
            raise ValueError(f"inconsistent passing report count: {field}")


def _read_cases(path, *, identity="pair"):
    fields = identity_fields(identity)
    try:
        root = ET.fromstring(read_bounded(path), forbid_dtd=True,
                             forbid_entities=True, forbid_external=True)
    except LookupError as exc:
        # ElementTree raises LookupError for unknown XML encodings.
        raise ValueError("unsupported XML encoding") from exc
    if root.tag not in ('testsuites', 'testsuite'):
        raise ValueError('unsupported root element')
    suites = [root] if root.tag == 'testsuite' else list(root)
    if not suites or any(s.tag != 'testsuite' for s in suites):
        raise ValueError('expected flat pytest suites')
    total = 0
    all_passing = True
    for suite in suites:
        count = 0
        passing = True
        for case in suite:
            if case.tag == 'properties':
                continue
            if case.tag != 'testcase':
                raise ValueError('unsupported suite child')
            ident = tuple(case.get(field) for field in fields)
            if not all(ident):
                raise ValueError('missing test identity')
            tags = {x.tag for x in case}
            if tags - {'failure', 'error', 'skipped', 'system-out', 'system-err', 'properties'}:
                raise ValueError('unsupported testcase child')
            statuses = tags & {'failure', 'error', 'skipped'}
            # pytest may combine a skip with a call failure or a fixture error.
            # Preserve both outcomes; never reinterpret either as a pass.
            if len(statuses) > 1 and statuses not in (
                    {'failure', 'skipped'}, {'error', 'skipped'}):
                raise ValueError('conflicting testcase outcomes')
            count += 1
            passing = passing and not statuses
            yield ident, tuple(sorted(statuses)) or ('passed',)
        if passing:
            verify_passing_counts(suite, count)
        total += count
        all_passing = all_passing and passing
    if root.tag == 'testsuites' and all_passing:
        verify_passing_counts(root, total)


def read_report(path, *, identity="pair"):
    """Iterate identity/outcome pairs, with multiple rows for compound outcomes."""
    for ident, statuses in _read_cases(path, identity=identity):
        for status in statuses:
            yield ident, status


def audit(expected, paths, *, identity="pair"):
    """Audit reports against a nonempty set of validated identity tuples."""
    fields = identity_fields(identity)
    if not isinstance(expected, (set, frozenset)) or not expected:
        raise ValueError('expected a nonempty set of identity tuples')
    if any(not isinstance(item, tuple) or len(item) != len(fields) or
           any(not isinstance(value, str) or not value for value in item)
           for item in expected):
        raise ValueError('invalid expected identity')
    if not 1 <= len(paths) <= 64:
        raise ValueError('provide 1 to 64 reports')
    seen = Counter()
    nonpassing = []
    for path in paths:
        for ident, statuses in _read_cases(path, identity=identity):
            seen[ident] += 1
            for status in statuses:
                if status != 'passed':
                    nonpassing.append([*ident, status])
    result = {
        'expected': len(expected), 'reported': sum(seen.values()),
        'missing': sorted(expected - seen.keys()),
        'unexpected': sorted(seen.keys() - expected),
        'duplicates': sorted([*ident, n] for ident, n in seen.items() if n > 1),
        'nonpassing': sorted(nonpassing),
    }
    result['ok'] = not any(result[k] for k in ('missing', 'unexpected', 'duplicates', 'nonpassing'))
    return result


def write_json(result):
    """Emit UTF-8 JSON on the CLI, while supporting redirected text streams."""
    payload = json.dumps(result, ensure_ascii=True, indent=2) + '\n'
    binary = getattr(sys.stdout, 'buffer', None)
    if binary is None:
        sys.stdout.write(payload)
    else:
        binary.write(payload.encode('utf-8'))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--identity', choices=('pair', 'file'), default='pair',
                        help='file mode requires pytest xunit1 file attributes and triples')
    parser.add_argument('manifest')
    parser.add_argument('reports', nargs='+')
    args = parser.parse_args(argv)
    try:
        result = audit(load_expected(args.manifest, identity=args.identity), args.reports,
                       identity=args.identity)
    except (ValueError, OSError, ET.ParseError, DefusedXmlException, RecursionError) as exc:
        print('invalid input: ' + type(exc).__name__, file=sys.stderr)
        return 2
    write_json(result)
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
