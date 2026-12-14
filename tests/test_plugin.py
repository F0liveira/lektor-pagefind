import json

import pytest
from lektor.builder import Builder
from lektor.db import Database
from lektor.project import Project

from lektor_pagefind import STAGING_DIR
from lektor_pagefind import STASH_DIR


def page_count(bundle):
    entry = json.loads((bundle / "pagefind-entry.json").read_text())
    return sum(lang["page_count"] for lang in entry["languages"].values())


def test_build_creates_index(build, output_path):
    build()
    bundle = output_path / "pagefind"
    assert (bundle / "pagefind.js").is_file()
    assert (bundle / "pagefind-component-ui.js").is_file()
    assert (bundle / "pagefind-ui.js").is_file()
    assert page_count(bundle) == 3
    assert not (output_path / STAGING_DIR).exists()
    assert not (output_path / STASH_DIR).exists()


def test_index_survives_rebuild_and_prune(build, output_path, project_path):
    build()
    bundle = output_path / "pagefind"
    first = sorted(p.name for p in (bundle / "fragment").iterdir())

    # nothing changed: Lektor builds nothing, prunes, and the bundle must stay
    build()
    assert (bundle / "pagefind.js").is_file()
    assert page_count(bundle) == 3
    assert sorted(p.name for p in (bundle / "fragment").iterdir()) == first

    # remove a page: it must disappear from the index and no stale fragments
    # from the old index should be left behind
    for f in (project_path / "content/blog/first-post").iterdir():
        f.unlink()
    (project_path / "content/blog/first-post").rmdir()
    build()
    build()
    assert not (output_path / "blog/first-post").exists()
    assert page_count(bundle) == 2
    assert len(list((bundle / "fragment").iterdir())) == 2


def test_prune_without_rebuild_keeps_index(build, output_path):
    builder = build()
    builder.prune()
    assert (output_path / "pagefind/pagefind.js").is_file()


def test_clean_removes_index(build, output_path):
    builder = build()
    builder.prune(all=True)
    assert not (output_path / "pagefind").exists()
    assert not (output_path / STASH_DIR).exists()


def test_custom_output_subdir(build, write_config, output_path):
    write_config("output_subdir = static/search\n")
    build()
    build()
    assert (output_path / "static/search/pagefind.js").is_file()
    assert not (output_path / "pagefind").exists()
    html = (output_path / "blog/first-post/index.html").read_text()
    assert 'href="../../static/search/pagefind-component-ui.css"' in html


def test_skip_flag(build, output_path):
    build(extra_flags=["no-pagefind"])
    assert not (output_path / "pagefind").exists()


def test_skip_flag_keeps_existing_index(build, output_path):
    build()
    build(extra_flags=["no-pagefind"])
    assert (output_path / "pagefind/pagefind.js").is_file()


def test_disabled(build, write_config, output_path):
    build()
    write_config("enabled = no\n")
    build()
    # a disabled plugin doesn't index, and the old bundle gets pruned
    assert not (output_path / "pagefind").exists()


def test_server_setting(project_path, output_path, tmp_path, write_config):
    write_config("server = no\n")
    env = Project.from_file(str(project_path / "test.lektorproject")).make_env()
    env.plugin_controller.emit("server-spawn", bindaddr=("127.0.0.1", 5000))
    builder = Builder(
        Database(env).new_pad(), str(output_path), buildstate_path=str(tmp_path / "bs")
    )
    builder.build_all()
    assert not (output_path / "pagefind").exists()
    env.plugin_controller.emit("server-stop")
    builder.build_all()
    assert (output_path / "pagefind/pagefind.js").is_file()


def test_pagefind_failure(build, write_config):
    write_config("extra_args = --no-such-option\n")
    with pytest.raises(Exception, match="pagefind failed"):
        build()


def test_pagefind_failure_in_server(project_path, output_path, tmp_path, write_config):
    write_config("extra_args = --no-such-option\n")
    env = Project.from_file(str(project_path / "test.lektorproject")).make_env()
    env.plugin_controller.emit("server-spawn", bindaddr=("127.0.0.1", 5000))
    builder = Builder(
        Database(env).new_pad(), str(output_path), buildstate_path=str(tmp_path / "bs")
    )
    builder.build_all()  # reported, not raised
    assert not (output_path / "pagefind").exists()


def test_template_helpers_relative_urls(build, output_path):
    build()
    home = (output_path / "index.html").read_text()
    assert '<link href="pagefind/pagefind-component-ui.css" rel="stylesheet">' in home
    assert '<script src="pagefind/pagefind-component-ui.js" type="module">' in home
    assert "<pagefind-modal-trigger></pagefind-modal-trigger>" in home
    assert "<pagefind-modal></pagefind-modal>" in home

    post = (output_path / "blog/first-post/index.html").read_text()
    assert 'src="../../pagefind/pagefind-component-ui.js"' in post


def test_default_ui(build, write_config, output_path, project_path):
    write_config("ui = default\nbase_url = /docs/\n")
    (project_path / "templates/page.html").write_text(
        "<html><body>"
        "{{ pagefind_ui(showSubResults=true) }}"
        "{{ pagefind_ui(ui='component', assets=false, compact=true) }}"
        "<main>{{ this.title }}</main>"
        "</body></html>"
    )
    build()
    html = (output_path / "index.html").read_text()
    assert '<link href="pagefind/pagefind-ui.css" rel="stylesheet">' in html
    assert '<script src="pagefind/pagefind-ui.js"></script>' in html
    assert '<div id="search"></div>' in html
    assert 'new PagefindUI({"element": "#search", "baseUrl": "/docs/", ' in html
    assert '"showSubResults": true' in html
    assert '<pagefind-config base-url="/docs/"></pagefind-config>' in html
    assert "<pagefind-modal-trigger compact></pagefind-modal-trigger>" in html


def test_absolute_url_style(build, output_path, project_path):
    (project_path / "test.lektorproject").write_text(
        "[project]\nname = Test\nurl_style = absolute\n"
    )
    build()
    post = (output_path / "blog/first-post/index.html").read_text()
    assert 'src="/pagefind/pagefind-component-ui.js"' in post


def test_plugin_metadata(project_path):
    env = Project.from_file(str(project_path / "test.lektorproject")).make_env()
    plugin = env.plugins["pagefind"]
    assert plugin.name == "Pagefind"
    assert plugin.description
