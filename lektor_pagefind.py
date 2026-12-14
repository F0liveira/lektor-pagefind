"""Pagefind static search for Lektor."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import click
from jinja2.utils import htmlsafe_json_dumps
from lektor.context import get_ctx
from lektor.pluginsystem import Plugin
from lektor.reporter import reporter
from lektor.utils import process_extra_flags
from markupsafe import escape
from markupsafe import Markup

# Pagefind writes into a hidden staging folder first, which then replaces the
# old bundle, so stale fragments never pile up. The second folder is where the
# bundle waits while Lektor prunes the output. Lektor's pruner skips anything
# starting with a dot.
STAGING_DIR = ".lektor-pagefind-new"
STASH_DIR = ".lektor-pagefind-keep"

SKIP_FLAG = "no-pagefind"
UI_STYLES = ("component", "default")


class PagefindError(click.ClickException):
    pass


def _str(ini: Any, key: str, default: str | None = None) -> str | None:
    value = ini.get(key)
    if value is None:
        return default
    value = value.strip()
    return value or default


@dataclass(frozen=True)
class PagefindConfig:
    enabled: bool = True
    server: bool = True
    output_subdir: str = "pagefind"
    root_selector: str | None = None
    exclude_selectors: str | None = None
    glob: str | None = None
    force_language: str | None = None
    include_characters: str | None = None
    keep_index_url: bool = False
    verbose: bool = False
    extra_args: tuple[str, ...] = ()
    binary: str | None = None
    ui: str = "component"
    base_url: str | None = None

    @classmethod
    def from_ini(cls, ini: Any) -> PagefindConfig:
        output_subdir = _str(ini, "output_subdir", "pagefind").strip("/")
        parts = output_subdir.split("/")
        if any(p in ("", ".", "..") or p.startswith(".") for p in parts):
            raise PagefindError(
                f"pagefind: invalid output_subdir {output_subdir!r}, it must be a "
                "relative path inside the output folder"
            )
        ui = _str(ini, "ui", "component").lower()
        if ui not in UI_STYLES:
            raise PagefindError(
                f"pagefind: unknown ui {ui!r}, use one of: {', '.join(UI_STYLES)}"
            )
        return cls(
            enabled=ini.get_bool("enabled", True),
            server=ini.get_bool("server", True),
            output_subdir=output_subdir,
            root_selector=_str(ini, "root_selector"),
            exclude_selectors=_str(ini, "exclude_selectors"),
            glob=_str(ini, "glob"),
            force_language=_str(ini, "force_language"),
            include_characters=_str(ini, "include_characters"),
            keep_index_url=ini.get_bool("keep_index_url", False),
            verbose=ini.get_bool("verbose", False),
            extra_args=tuple(shlex.split(_str(ini, "extra_args", ""))),
            binary=_str(ini, "binary"),
            ui=ui,
            base_url=_str(ini, "base_url"),
        )

    def cli_args(self, site, output_path) -> list[str]:
        """Arguments for the pagefind binary (without the binary itself)."""
        args = ["--site", os.fspath(site), "--output-path", os.fspath(output_path)]
        for flag, value in (
            ("--root-selector", self.root_selector),
            ("--exclude-selectors", self.exclude_selectors),
            ("--glob", self.glob),
            ("--force-language", self.force_language),
            ("--include-characters", self.include_characters),
        ):
            if value is not None:
                args += [flag, value]
        if self.keep_index_url:
            args.append("--keep-index-url")
        if self.verbose:
            args.append("--verbose")
        args += self.extra_args
        return args


def find_pagefind(binary: str | None = None, root: str | None = None) -> str:
    """Locate the pagefind executable.

    An explicit binary wins (looked up on PATH, or as a path relative to
    the project). Otherwise use whatever the pagefind Python package
    finds, which honours PAGEFIND_BINARY_PATH and prefers the extended build.
    """
    if binary:
        found = shutil.which(binary)
        if found is None and root is not None:
            candidate = Path(root, binary)
            if candidate.is_file():
                found = str(candidate)
        if found is None:
            raise PagefindError(f"pagefind: binary {binary!r} not found")
        return found

    try:
        from pagefind.service import get_executable
    except ImportError:
        pass
    else:
        exe = get_executable()
        if exe is not None:
            return str(exe)

    found = shutil.which("pagefind_extended") or shutil.which("pagefind")
    if found is None:
        raise PagefindError(
            "pagefind: could not find the pagefind binary, "
            "install it with: pip install 'pagefind[bin]'"
        )
    return found


def _attrs(attrs: dict[str, Any]) -> str:
    out = []
    for key, value in attrs.items():
        if value is None or value is False:
            continue
        name = key.replace("_", "-")
        if value is True:
            out.append(f" {escape(name)}")
        else:
            out.append(f' {escape(name)}="{escape(value)}"')
    return "".join(out)


class PagefindPlugin(Plugin):
    name = "Pagefind"
    description = "Adds Pagefind static search to your Lektor site."

    def __init__(self, env, id):
        super().__init__(env, id)
        self.serving = False

    def get_pagefind_config(self) -> PagefindConfig:
        return PagefindConfig.from_ini(self.get_config())

    # Template helpers

    def on_setup_env(self, **extra):
        self.env.jinja_env.globals.update(
            pagefind_url=self.pagefind_url,
            pagefind_assets=self.pagefind_assets,
            pagefind_ui=self.pagefind_ui,
        )

    def pagefind_url(self, filename: str = "") -> str:
        """URL of a file in the Pagefind bundle, relative to the current page."""
        path = f"/{self.get_pagefind_config().output_subdir}/{filename.lstrip('/')}"
        ctx = get_ctx()
        if ctx is not None and ctx.source is not None:
            return ctx.url_to(path)
        return path

    def pagefind_assets(self, ui: str | None = None) -> Markup:
        """The link and script tags for the search UI."""
        ui = ui or self.get_pagefind_config().ui
        if ui == "component":
            css, js, js_type = (
                "pagefind-component-ui.css",
                "pagefind-component-ui.js",
                "module",
            )
        elif ui == "default":
            css, js, js_type = "pagefind-ui.css", "pagefind-ui.js", None
        else:
            raise ValueError(f"unknown Pagefind ui {ui!r}")
        css_url = escape(self.pagefind_url(css))
        js_url = escape(self.pagefind_url(js))
        type_attr = _attrs({"type": js_type})
        return Markup(
            f'<link href="{css_url}" rel="stylesheet">\n'
            f'<script src="{js_url}"{type_attr}></script>'
        )

    def pagefind_ui(self, ui: str | None = None, assets: bool = True, **options) -> Markup:
        """A ready to use search box.

        With the component UI (the default) this renders the modal search
        button, and keyword arguments become attributes of
        pagefind-modal-trigger. With ui="default" it renders a div and
        the PagefindUI() call, and keyword arguments are passed as options.
        """
        config = self.get_pagefind_config()
        ui = ui or config.ui
        html = [str(self.pagefind_assets(ui))] if assets else []
        if ui == "default":
            element_id = options.pop("element_id", "search")
            opts = {"element": f"#{element_id}"}
            if config.base_url:
                opts["baseUrl"] = config.base_url
            opts.update(options)
            html.append(f'<div id="{escape(element_id)}"></div>')
            html.append(
                "<script>window.addEventListener('DOMContentLoaded', function () {"
                f" new PagefindUI({htmlsafe_json_dumps(opts)}); }});</script>"
            )
        else:
            if config.base_url:
                base_attr = _attrs({"base_url": config.base_url})
                html.append(f"<pagefind-config{base_attr}></pagefind-config>")
            html.append(
                f"<pagefind-modal-trigger{_attrs(options)}></pagefind-modal-trigger>"
            )
            html.append("<pagefind-modal></pagefind-modal>")
        return Markup("\n".join(html))

    # Indexing

    def on_server_spawn(self, **extra):
        self.serving = True

    def on_server_stop(self, **extra):
        self.serving = False

    def should_index(self, config: PagefindConfig, extra_flags=None) -> bool:
        if SKIP_FLAG in (extra_flags or {}):
            return False
        if not config.enabled:
            return False
        return config.server or not self.serving

    def on_after_build_all(self, builder, **extra):
        config = self.get_pagefind_config()
        # flags can come from the environment or from the builder
        flags = {}
        for f in (extra.get("extra_flags"), getattr(builder, "extra_flags", None)):
            flags.update(process_extra_flags(f))
        if not self.should_index(config, flags):
            return
        try:
            self.build_index(builder.destination_path, config)
        except PagefindError as exc:
            if not self.serving:
                raise
            # Don't take the dev server down, just say what went wrong.
            reporter.report_generic(click.style(exc.format_message(), fg="red"))

    def build_index(self, destination_path, config: PagefindConfig) -> None:
        out = Path(destination_path)
        bundle = out / config.output_subdir
        staging = out / STAGING_DIR
        shutil.rmtree(staging, ignore_errors=True)
        shutil.rmtree(out / STASH_DIR, ignore_errors=True)

        cmd = [
            find_pagefind(config.binary, self.env.root_path),
            *config.cli_args(out, staging),
        ]
        start = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                cwd=self.env.root_path,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        except OSError as exc:
            raise PagefindError(f"pagefind: could not run {cmd[0]}: {exc}") from exc
        output = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0 or not (staging / "pagefind.js").is_file():
            shutil.rmtree(staging, ignore_errors=True)
            raise PagefindError(
                f"pagefind failed (exit code {proc.returncode}):\n{output.strip()}"
            )

        if config.verbose:
            for line in output.splitlines():
                reporter.report_generic(f"pagefind: {line}")

        shutil.rmtree(bundle, ignore_errors=True)
        bundle.parent.mkdir(parents=True, exist_ok=True)
        staging.rename(bundle)

        pages = re.search(r"Indexed (\d+) pages?", output)
        what = f"{pages.group(1)} pages" if pages else "the site"
        elapsed = time.monotonic() - start
        reporter.report_generic(f"Pagefind indexed {what} in {elapsed:.2f}s")

    # Keep the bundle away from Lektor's pruner.
    #
    # Lektor deletes every file in the output folder it doesn't know about,
    # and that includes our bundle. So it is moved to a hidden folder while
    # pruning and put back afterwards. On "lektor clean" (all=True) it goes
    # away together with everything else.

    def on_before_prune(self, builder, all=False, **extra):
        if all:
            return
        config = self.get_pagefind_config()
        if not config.enabled:
            return
        out = Path(builder.destination_path)
        bundle, stash = out / config.output_subdir, out / STASH_DIR
        if bundle.is_dir():
            shutil.rmtree(stash, ignore_errors=True)
            bundle.rename(stash)

    def on_after_prune(self, builder, all=False, **extra):
        out = Path(builder.destination_path)
        stash = out / STASH_DIR
        if not stash.is_dir():
            return
        if all:
            shutil.rmtree(stash, ignore_errors=True)
            return
        bundle = out / self.get_pagefind_config().output_subdir
        shutil.rmtree(bundle, ignore_errors=True)
        bundle.parent.mkdir(parents=True, exist_ok=True)
        stash.rename(bundle)
