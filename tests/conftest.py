import textwrap
from pathlib import Path

import pytest
from lektor.builder import Builder
from lektor.db import Database
from lektor.project import Project

PAGE_TEMPLATE = """\
<!doctype html>
<html lang="en">
<head>
<title>{{ this.title }}</title>
{{ pagefind_assets() }}
</head>
<body>
{{ pagefind_ui() }}
<main data-pagefind-body>
<h1>{{ this.title }}</h1>
{{ this.body }}
</main>
</body>
</html>
"""


def write_file(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text), encoding="utf-8")


@pytest.fixture
def project_path(tmp_path):
    root = tmp_path / "site"
    write_file(root / "test.lektorproject", "[project]\nname = Test\n")
    write_file(
        root / "models/page.ini",
        """\
        [model]
        name = Page

        [fields.title]
        type = string

        [fields.body]
        type = markdown
        """,
    )
    write_file(root / "templates/page.html", PAGE_TEMPLATE)
    write_file(
        root / "content/contents.lr",
        "title: Home\n---\nbody: Welcome to the test site.\n",
    )
    write_file(
        root / "content/blog/contents.lr",
        "title: Blog\n---\nbody: Notes about pelicans and herons.\n",
    )
    write_file(
        root / "content/blog/first-post/contents.lr",
        "title: First post\n---\nbody: Flamingos are pink because of their diet.\n",
    )
    return root


@pytest.fixture
def write_config(project_path):
    def write(text: str) -> None:
        write_file(project_path / "configs/pagefind.ini", text)

    return write


@pytest.fixture
def output_path(tmp_path):
    return tmp_path / "output"


@pytest.fixture
def build(project_path, output_path, tmp_path):
    """Run a full build like "lektor build" does: build everything, then prune."""

    def build(prune=True, extra_flags=None):
        env = Project.from_file(str(project_path / "test.lektorproject")).make_env()
        builder = Builder(
            Database(env).new_pad(),
            str(output_path),
            buildstate_path=str(tmp_path / "buildstate"),
            extra_flags=extra_flags,
        )
        failures = builder.build_all()
        assert failures == 0
        if prune:
            builder.prune()
        return builder

    return build
