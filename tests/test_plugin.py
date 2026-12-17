from collections import defaultdict
from unittest import mock

import pytest

from pytest_fixture_report import plugin


def test_addoption():
    parser = mock.Mock()
    group = parser.getgroup.return_value

    plugin.pytest_addoption(parser)

    assert group.addoption.call_args_list == [
        mock.call(
            "--fixture-report",
            action="store_true",
            dest="fixture_report",
            help="Enable fixture reporting.",
        ),
        mock.call(
            "--fr-reports",
            action="store",
            dest="fixture_report_reports",
            default="spent,cumul,avg,most",
            help="Comma separated list of reports to run [spent, cumul, avg, most].",
        ),
        mock.call(
            "--fr-slowest",
            action="store",
            dest="fixture_report_slowest",
            default=25,
            help="Number of slow fixtures to report on [cumul, avg].",
        ),
        mock.call(
            "--fr-most",
            action="store",
            dest="fixture_report_most",
            default=25,
            help="Number of most called fixtures to report on [most].",
        ),
    ]


def test_fixture_setup(monkeypatch):
    fixture_time = defaultdict(list)
    monkeypatch.setattr(plugin.time, "perf_counter", mock.Mock(side_effect=[2.0, 3.4]))
    monkeypatch.setattr(plugin, "fixture_time", fixture_time)
    list(plugin.pytest_fixture_setup(mock.Mock(argname="fixture-name")))
    assert fixture_time == {"fixture-name": [1.4]}


@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("n_slow", [1, 4, 6])
@pytest.mark.parametrize("n_most", [2, 3, 5])
@pytest.mark.parametrize(
    "reports",
    ["spent,cumul,avg,most", "cumul,most", "spent", "cumul", "avg", "most"],
)
def test_terminal_summary(enabled, monkeypatch, n_slow, n_most, reports):
    fixture_time = {f"fixture{i}": list(range(i)) for i in range(1, 10)}
    monkeypatch.setattr(plugin, "fixture_time", fixture_time)
    terminalreporter = mock.Mock()
    config = mock.Mock()
    config.getvalue.side_effect = [
        enabled,
        n_slow,
        n_most,
        reports,
    ]
    plugin.pytest_terminal_summary(terminalreporter, config)

    expected_sections = []
    expected_lines = []
    if "spent" in reports:
        expected_sections.append("Time spent in fixtures 120.00s")

    if "cumul" in reports:
        expected_sections.append(f"Slowest {n_slow} fixtures (cumulative)")
        lines = [f"fixture{i}{' ' * 40}{sum(list(range(i))):.2f}s" for i in range(9, 1, -1)][:n_slow]
        expected_lines.extend(lines)

    if "avg" in reports:
        expected_sections.append(f"Slowest {n_slow} fixtures (average)")
        lines = [f"fixture{i}{' ' * 40}{sum(list(range(i))) / i:.2f}s" for i in range(9, 1, -1)][:n_slow]
        expected_lines.extend(lines)

    if "most" in reports:
        expected_sections.append(f"Most called {n_most} fixtures")
        lines = [f"fixture{i}{' ' * 40}{i}" for i in range(9, 1, -1)][:n_most]
        expected_lines.extend(lines)

    if enabled:
        assert terminalreporter.section.call_args_list == [mock.call(s) for s in expected_sections]
        assert terminalreporter.line.call_args_list == [mock.call(line) for line in expected_lines]
    else:
        assert terminalreporter.section.call_count == 0
        assert terminalreporter.line.call_count == 0
