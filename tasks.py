"""Collection of useful commands for code management.

To view a list of available commands:

$ invoke --list
"""

import invoke  # ty: ignore[import-not-found]


@invoke.task
def install(context) -> None:
    """Install production requirements."""
    context.run("uv sync --no-dev")


@invoke.task
def install_dev(context) -> None:
    """Install development requirements."""
    context.run("uv sync")
    context.run("uv run prek install")
    context.run("uv run prek install-hooks")


@invoke.task
def check_style(context) -> None:
    """Run style checks."""
    context.run("ruff check .")


@invoke.task
def tests(context) -> None:
    """Run pytest unit tests."""
    context.run("pytest -x -s")


@invoke.task
def tests_coverage(context) -> None:
    """Run pytest unit tests with coverage."""
    # Start coverage before pytest, which loads the plugin through its entry point before pytest-cov starts measuring.
    context.run("coverage run -m pytest -x")
    context.run("coverage xml")
    context.run("coverage report")


@invoke.task
def release(context) -> None:
    """Generate changelog and tag for release."""
    context.run("git-cliff --config pyproject.toml --unreleased")
    context.run("git-cliff --config pyproject.toml --unreleased --bump --prepend CHANGELOG.md")
    result = context.run("git-cliff --bumped-version")
    x = result.stdout.splitlines()[0].lstrip("v")
    context.run(f"bumpversion {x}")
