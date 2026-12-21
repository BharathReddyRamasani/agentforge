"""Testing tool: executes generated test suites with timeout and parses results."""

import re
from dataclasses import dataclass

from app.core.config import settings
from pathlib import Path
from app.tools.isolated import run_isolated, source_payload


@dataclass
class TestSuiteResult:
    total: int
    passed: int
    failed: int
    errors: int
    status: str
    output: str
    timed_out: bool = False


def parse_pytest_output(output: str) -> tuple[int, int, int, int]:
    total = passed = failed = errors = 0
    m = re.search(r"(\d+) passed", output)
    if m:
        passed = int(m.group(1))
    m = re.search(r"(\d+) failed", output)
    if m:
        failed = int(m.group(1))
    m = re.search(r"(\d+) error", output)
    if m:
        errors = int(m.group(1))
    total = passed + failed + errors
    return total, passed, failed, errors


def run_pytest_tests(tests_dir: str, cwd: str, timeout: int | None = None) -> TestSuiteResult:
    """Run pytest on a generated test suite in a sandboxed subprocess."""
    timeout = timeout or settings.sandbox_timeout
    try:
        output = run_isolated("tests", source_payload(Path(cwd), ("backend", "tests")), timeout)
    except (RuntimeError, OSError, ValueError) as exc:
        output = str(exc)
        total, passed, failed, errors = parse_pytest_output(output)
        return TestSuiteResult(total, passed, failed, errors, "failed", output)
    total, passed, failed, errors = parse_pytest_output(output)
    status = "passed" if passed > 0 and not failed and not errors else "failed"
    return TestSuiteResult(total, passed, failed, errors, status, output)
