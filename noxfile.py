# /// script
# dependencies = ["nox"]
# ///
import glob
from collections.abc import Iterable

import nox

nox.options.default_venv_backend = "uv|venv"
nox.options.sessions = ["pytest", "lint", "build"]

pyproject = nox.project.load_toml("pyproject.toml")
dev_dependencies = pyproject.get("dependency-groups", {}).get("dev", [])


@nox.session(python=["3.10", "3.11", "3.12", "3.13", "3.14"])
@nox.parametrize(
    "pins",
    [
        nox.param(("lektor==3.3.*",), id="lektor33"),
        nox.param(("lektor==3.4.*,>=3.4.0b1",), id="lektor34"),
    ],
)
def pytest(s: nox.Session, pins: Iterable[str]) -> None:
    """Run the tests."""
    s.install(".", *dev_dependencies, *pins)
    s.run("pytest", *s.posargs)


@nox.session
def lint(s: nox.Session) -> None:
    """Run ruff."""
    s.install("ruff")
    s.run("ruff", "check", ".")
    s.run("ruff", "format", "--check", ".")


@nox.session
def build(s: nox.Session) -> None:
    """Build the sdist and wheel and check them with twine."""
    s.install("build", "twine")
    s.run("python", "-m", "build", "--outdir", "dist", ".")
    s.run("twine", "check", "--strict", *glob.glob("dist/*"))


if __name__ == "__main__":
    nox.main()
