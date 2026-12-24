"""Backward-compatible source checkout entry point."""
from ten_test_doctor.gate import audit, load_expected, read_report, main

if __name__ == '__main__':
    raise SystemExit(main())
