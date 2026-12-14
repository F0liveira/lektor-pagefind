import os
import stat

import pytest
from inifile import IniFile

from lektor_pagefind import _attrs
from lektor_pagefind import find_pagefind
from lektor_pagefind import PagefindConfig
from lektor_pagefind import PagefindError


@pytest.fixture
def ini(tmp_path):
    def make(text):
        path = tmp_path / "pagefind.ini"
        path.write_text(text, encoding="utf-8")
        return IniFile(str(path))

    return make


def test_defaults(ini):
    config = PagefindConfig.from_ini(ini(""))
    assert config == PagefindConfig()
    assert config.cli_args("out", "out/.tmp") == [
        "--site",
        "out",
        "--output-path",
        "out/.tmp",
    ]


def test_all_options(ini):
    config = PagefindConfig.from_ini(
        ini(
            """
            enabled = no
            server = false
            output_subdir = /static/search/
            root_selector = main
            exclude_selectors = nav, .sidebar
            glob = blog/**/*.html
            force_language = pt
            include_characters = <>$
            keep_index_url = yes
            verbose = true
            extra_args = --max-fragments 100 --logfile "pagefind log.txt"
            binary = pagefind_extended
            ui = Default
            base_url = /docs/
            """.replace("            ", "")
        )
    )
    assert not config.enabled
    assert not config.server
    assert config.output_subdir == "static/search"
    assert config.ui == "default"
    assert config.base_url == "/docs/"
    assert config.binary == "pagefind_extended"
    assert config.cli_args("out", "stage") == [
        "--site",
        "out",
        "--output-path",
        "stage",
        "--root-selector",
        "main",
        "--exclude-selectors",
        "nav, .sidebar",
        "--glob",
        "blog/**/*.html",
        "--force-language",
        "pt",
        "--include-characters",
        "<>$",
        "--keep-index-url",
        "--verbose",
        "--max-fragments",
        "100",
        "--logfile",
        "pagefind log.txt",
    ]


@pytest.mark.parametrize("subdir", ["..", "../up", "a/../b", ".hidden", "a/.b", "/"])
def test_bad_output_subdir(ini, subdir):
    with pytest.raises(PagefindError, match="output_subdir"):
        PagefindConfig.from_ini(ini(f"output_subdir = {subdir}\n"))


def test_bad_ui(ini):
    with pytest.raises(PagefindError, match="unknown ui"):
        PagefindConfig.from_ini(ini("ui = fancy\n"))


def test_find_pagefind_bundled():
    exe = find_pagefind()
    assert os.path.isfile(exe)


def test_find_pagefind_explicit(tmp_path):
    exe = tmp_path / "bin" / "my-pagefind"
    exe.parent.mkdir()
    exe.write_text("#!/bin/sh\n")
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    assert find_pagefind("bin/my-pagefind", root=str(tmp_path)) == str(exe)


def test_find_pagefind_missing(tmp_path):
    with pytest.raises(PagefindError, match="not found"):
        find_pagefind("no-such-pagefind", root=str(tmp_path))


def test_attrs():
    assert _attrs({"a": None, "b": False, "c": True, "data_x": 'say "hi"'}) == (
        ' c data-x="say &#34;hi&#34;"'
    )
