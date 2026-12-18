import re
from textwrap import dedent

import pytest

pytest_plugins = ["pytester"]

TESTS = """
import pytest

@pytest.fixture
def once():
    return 1

@pytest.fixture
def often():
    return 2

def test_one(once, often):
    pass

def test_two(often):
    pass

def test_three(often):
    pass

def test_four(often):
    pass
"""


def report_lines(result: pytest.RunResult, heading: str) -> list[str]:
    """Return the lines of one report section, stripped of padding."""
    lines = result.outlines
    start = next(i for i, line in enumerate(lines) if heading in line) + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("=")), len(lines))
    return [re.sub(r"\s{2,}", "  ", line.strip()) for line in lines[start:end] if line.strip()]


def test_disabled_by_default(pytester):
    pytester.makepyfile(TESTS)

    result = pytester.runpytest()

    result.assert_outcomes(passed=4)
    assert "Time spent in fixture setup" not in result.stdout.str()


def test_reports(pytester):
    pytester.makepyfile(TESTS)

    result = pytester.runpytest("--fixture-report", "--fr-slowest=10", "--fr-most=2")

    result.assert_outcomes(passed=4)
    result.stdout.re_match_lines(
        [
            r"=+ Time spent in fixture setup \d+\.\d\ds =+",
            r"=+ Slowest 10 fixtures \(cumulative\) =+",
            r"=+ Slowest 10 fixtures \(average\) =+",
            r"=+ Most called 2 fixtures =+",
        ],
    )
    assert report_lines(result, "Most called 2 fixtures") == ["often  4", "once  1"]


HEADINGS = {
    "spent": "Time spent in fixture setup",
    "cumul": "(cumulative)",
    "avg": "(average)",
    "most": "Most called 25 fixtures",
}


@pytest.mark.parametrize("reports", ["spent, most", "cumul,avg"])
def test_selected_reports(pytester, reports):
    pytester.makepyfile(TESTS)

    result = pytester.runpytest("--fixture-report", f"--fr-reports={reports}")

    output = result.stdout.str()
    selected = {report.strip() for report in reports.split(",")}
    for report, heading in HEADINGS.items():
        assert (heading in output) == (report in selected), report


def test_same_named_fixtures_are_reported_separately(pytester):
    pytester.makeconftest(
        """
        import pytest

        @pytest.fixture
        def db():
            return "root"
        """,
    )
    pytester.makepyfile(test_root="def test_root(db): pass")
    package = pytester.mkpydir("pkg")
    (package / "conftest.py").write_text(
        dedent("""
        import pytest

        @pytest.fixture
        def db():
            return "pkg"
        """),
    )
    (package / "test_pkg.py").write_text("def test_pkg(db): pass\ndef test_pkg_again(db): pass\n")

    result = pytester.runpytest("--fixture-report", "--fr-reports=most")

    result.assert_outcomes(passed=3)
    assert sorted(report_lines(result, "Most called 25 fixtures")) == ["db (<root>)  1", "db (pkg)  2"]


@pytest.mark.parametrize("option", ["--fr-slowest=abc", "--fr-most=abc"])
def test_invalid_number(pytester, option):
    pytester.makepyfile(TESTS)

    result = pytester.runpytest("--fixture-report", option)

    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(["*invalid int value: 'abc'*"])


def test_unknown_report(pytester):
    pytester.makepyfile(TESTS)

    result = pytester.runpytest("--fixture-report", "--fr-reports=spent,slow")

    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(["*--fr-reports: unknown report(s) slow, choose from spent, cumul, avg, most.*"])


def test_in_process_runs_do_not_accumulate(pytester):
    pytester.makepyfile(TESTS)

    first = pytester.runpytest_inprocess("--fixture-report", "--fr-reports=most")
    second = pytester.runpytest_inprocess("--fixture-report", "--fr-reports=most")

    assert report_lines(first, "Most called 25 fixtures") == ["often  4", "once  1"]
    assert report_lines(second, "Most called 25 fixtures") == ["often  4", "once  1"]


def test_xdist_workers_report_to_controller(pytester):
    pytester.makepyfile(TESTS)

    result = pytester.runpytest("-n", "2", "--fixture-report", "--fr-reports=spent,most")

    result.assert_outcomes(passed=4)
    result.stdout.re_match_lines([r"=+ Time spent in fixture setup \d+\.\d\ds =+"])
    assert report_lines(result, "Most called 25 fixtures") == ["often  4", "once  1"]


def test_without_xdist(pytester):
    pytester.makepyfile(TESTS)

    # The optional xdist hook must not break sessions where pytest-xdist is not loaded.
    result = pytester.runpytest("-p", "no:xdist", "--fixture-report", "--fr-reports=most")

    result.assert_outcomes(passed=4)
    assert report_lines(result, "Most called 25 fixtures") == ["often  4", "once  1"]


def test_failed_fixture_setup_is_timed(pytester):
    pytester.makepyfile(
        """
        import pytest

        @pytest.fixture
        def broken():
            raise RuntimeError("setup failed")

        def test_broken(broken):
            pass
        """,
    )

    result = pytester.runpytest("--fixture-report", "--fr-reports=most")

    result.assert_outcomes(errors=1)
    assert report_lines(result, "Most called 25 fixtures") == ["broken  1"]
