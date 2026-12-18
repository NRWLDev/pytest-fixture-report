from __future__ import annotations

import operator
import time
import typing as t
from collections import Counter, defaultdict

import pytest

if t.TYPE_CHECKING:
    from collections.abc import Generator

    from xdist.workermanage import WorkerController

REPORTS = ("spent", "cumul", "avg", "most")

# Setup durations per fixture, keyed by the fixture's defining location (baseid) and name, so fixtures sharing a name
# in different modules or conftest files are timed separately.
FixtureTimes = defaultdict[tuple[str, str], list[float]]
fixture_times_key = pytest.StashKey[FixtureTimes]()
WORKER_OUTPUT_KEY = "fixture_report_times"


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("pytest-fixture-report options")
    group.addoption(
        "--fixture-report",
        action="store_true",
        dest="fixture_report",
        help="Enable fixture setup time reporting.",
    )
    group.addoption(
        "--fr-reports",
        action="store",
        dest="fixture_report_reports",
        default="spent,cumul,avg,most",
        help=f"Comma separated list of reports to run [{', '.join(REPORTS)}].",
    )
    group.addoption(
        "--fr-slowest",
        action="store",
        type=int,
        dest="fixture_report_slowest",
        default=25,
        help="Number of slow fixtures to report on [cumul, avg].",
    )
    group.addoption(
        "--fr-most",
        action="store",
        type=int,
        dest="fixture_report_most",
        default=25,
        help="Number of most called fixtures to report on [most].",
    )


def _selected_reports(config: pytest.Config) -> list[str]:
    return [report.strip() for report in config.getvalue("fixture_report_reports").split(",")]


def pytest_configure(config: pytest.Config) -> None:
    unknown = sorted(set(_selected_reports(config)) - set(REPORTS))
    if unknown:
        msg = f"--fr-reports: unknown report(s) {', '.join(unknown)}, choose from {', '.join(REPORTS)}."
        raise pytest.UsageError(msg)

    # Stored on the config rather than the module, so in-process runs (pytest.main, pytester) start empty.
    config.stash[fixture_times_key] = defaultdict(list)


@pytest.hookimpl(hookwrapper=True)
def pytest_fixture_setup(fixturedef: pytest.FixtureDef, request: pytest.FixtureRequest) -> Generator[None, None, None]:
    start = time.perf_counter()
    yield
    end = time.perf_counter()

    request.config.stash[fixture_times_key][(fixturedef.baseid, fixturedef.argname)].append(end - start)


def pytest_sessionfinish(session: pytest.Session) -> None:
    # Under pytest-xdist, fixtures run in the workers: send their timings to the controller, which reports them.
    workeroutput = getattr(session.config, "workeroutput", None)
    if workeroutput is not None:
        workeroutput[WORKER_OUTPUT_KEY] = [
            [baseid, argname, durations]
            for (baseid, argname), durations in session.config.stash[fixture_times_key].items()
        ]


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: WorkerController) -> None:
    """Merge a pytest-xdist worker's timings into the controller's (hook only called when pytest-xdist is installed)."""
    fixture_times = node.config.stash[fixture_times_key]
    for baseid, argname, durations in node.workeroutput.get(WORKER_OUTPUT_KEY, []):
        fixture_times[(baseid, argname)].extend(durations)


def _labels(fixture_times: FixtureTimes) -> dict[tuple[str, str], str]:
    """Label fixtures by name, adding the defining location only for names defined in more than one place."""
    name_counts = Counter(argname for _, argname in fixture_times)
    return {
        (baseid, argname): argname if name_counts[argname] == 1 else f"{argname} ({baseid or '<root>'})"
        for baseid, argname in fixture_times
    }


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter, config: pytest.Config) -> None:
    enabled = config.getvalue("fixture_report")

    if not enabled:
        return

    n_slowest = config.getvalue("fixture_report_slowest")
    n_most = config.getvalue("fixture_report_most")
    reports = _selected_reports(config)
    fixture_times = config.stash[fixture_times_key]
    labels = _labels(fixture_times)

    if "spent" in reports:
        terminalreporter.section(
            f"Time spent in fixture setup {sum([sum(x) for x in fixture_times.values()]):.2f}s",
        )

    if "cumul" in reports:
        # Sort fixtures on cumulative time taken:
        slowest_first = sorted(
            {labels[k]: sum(v) for k, v in fixture_times.items()}.items(),
            key=operator.itemgetter(1),
            reverse=True,
        )
        terminalreporter.section(f"Slowest {n_slowest} fixtures (cumulative)")
        for fixt, tottime in slowest_first[:n_slowest]:
            terminalreporter.line(f"{fixt:48}{tottime:.2f}s")

    if "avg" in reports:
        # Sort fixtures on slowed single call duration:
        slowest_first = sorted(
            {labels[k]: sum(v) / len(v) for k, v in fixture_times.items()}.items(),
            key=operator.itemgetter(1),
            reverse=True,
        )
        terminalreporter.section(f"Slowest {n_slowest} fixtures (average)")
        for fixt, calltime in slowest_first[:n_slowest]:
            terminalreporter.line(f"{fixt:48}{calltime:.2f}s")

    if "most" in reports:
        # Sort fixtures on times called:
        most_called_first = sorted(
            {labels[k]: len(v) for k, v in fixture_times.items()}.items(),
            key=operator.itemgetter(1),
            reverse=True,
        )
        terminalreporter.section(f"Most called {n_most} fixtures")
        for fixt, calltime in most_called_first[:n_most]:
            terminalreporter.line(f"{fixt:48}{calltime}")
