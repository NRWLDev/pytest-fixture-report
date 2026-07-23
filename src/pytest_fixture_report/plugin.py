import operator
import time
from collections import defaultdict
from collections.abc import Generator

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("pytest-fixture-report options")
    group.addoption(
        "--fixture-report",
        action="store_true",
        dest="fixture_report",
        help="Enable fixture reporting.",
    )
    group.addoption(
        "--fr-reports",
        action="store",
        dest="fixture_report_reports",
        default="spent,cumul,avg,most",
        help="Comma separated list of reports to run [spent, cumul, avg, most].",
    )
    group.addoption(
        "--fr-slowest",
        action="store",
        dest="fixture_report_slowest",
        default=25,
        help="Number of slow fixtures to report on [cumul, avg].",
    )
    group.addoption(
        "--fr-most",
        action="store",
        dest="fixture_report_most",
        default=25,
        help="Number of most called fixtures to report on [most].",
    )


fixture_time: defaultdict[str, list[float]] = defaultdict(list)


@pytest.hookimpl(hookwrapper=True)
def pytest_fixture_setup(fixturedef: pytest.FixtureDef) -> Generator[None, None, None]:
    start = time.perf_counter()
    yield
    end = time.perf_counter()

    fixture_time[fixturedef.argname].append(end - start)


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter, config: pytest.Config) -> None:
    enabled = config.getvalue("fixture_report")

    if not enabled:
        return

    n_slowest = int(config.getvalue("fixture_report_slowest"))
    n_most = int(config.getvalue("fixture_report_most"))
    reports = config.getvalue("fixture_report_reports").split(",")

    if "spent" in reports:
        terminalreporter.section(
            f"Time spent in fixtures {sum([sum(x) for x in fixture_time.values()]):.2f}s",
        )

    if "cumul" in reports:
        # Sort fixtures on cumulative time taken:
        slowest_first = sorted(
            {k: sum(v) for k, v in fixture_time.items()}.items(),
            key=operator.itemgetter(1),
            reverse=True,
        )
        terminalreporter.section(f"Slowest {n_slowest} fixtures (cumulative)")
        for fixt, tottime in slowest_first[:n_slowest]:
            terminalreporter.line(f"{fixt:48}{tottime:.2f}s")

    if "avg" in reports:
        # Sort fixtures on slowed single call duration:
        slowest_first = sorted(
            {k: sum(v) / len(v) for k, v in fixture_time.items()}.items(),
            key=operator.itemgetter(1),
            reverse=True,
        )
        terminalreporter.section(f"Slowest {n_slowest} fixtures (average)")
        for fixt, calltime in slowest_first[:n_slowest]:
            terminalreporter.line(f"{fixt:48}{calltime:.2f}s")

    if "most" in reports:
        # Sort fixtures on times called:
        most_called_first = sorted(
            {k: len(v) for k, v in fixture_time.items()}.items(),
            key=operator.itemgetter(1),
            reverse=True,
        )
        terminalreporter.section(f"Most called {n_most} fixtures")
        for fixt, calltime in most_called_first[:n_most]:
            terminalreporter.line(f"{fixt:48}{calltime}")
