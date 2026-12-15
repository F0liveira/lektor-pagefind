# lektor-pagefind

Add search to your [Lektor](https://www.getlektor.com/) site with [Pagefind](https://pagefind.app/).

![Searching a Lektor blog with Pagefind](https://raw.githubusercontent.com/F0liveira/lektor-pagefind/master/docs/demo.gif)

Pagefind indexes the HTML of a built site and writes a small static search bundle next to it, so search works on any static host with no server or external service. This plugin runs Pagefind for you after every Lektor build and gives you a couple of template helpers to drop the search UI into your pages.

The Pagefind binary comes from the [pagefind](https://pypi.org/project/pagefind/) package on PyPI, which gets installed with the plugin. No Node or npm needed.

## Installation

```
lektor plugins add pagefind
```

or add it to your `.lektorproject` file by hand:

```ini
[packages]
lektor-pagefind = 0.1.0
```

Lektor 3.3 and the 3.4 betas are supported, on Python 3.10 or newer.

## Usage

Build your site as usual:

```
lektor build -O public
```

After the build, Pagefind indexes the output folder and writes the bundle to `public/pagefind/`. You'll see a line like `Pagefind indexed 42 pages in 0.31s` at the end of the build.

To show a search box, add the assets and the UI to your templates, for example in `templates/layout.html`:

```html+jinja
<head>
  ...
  {{ pagefind_assets() }}
</head>
<body>
  <header>
    {{ pagefind_ui(assets=false) }}
  </header>
  <main data-pagefind-body>
    {% block body %}{% endblock %}
  </main>
</body>
```

By default this uses Pagefind's [Component UI](https://pagefind.app/docs/components/): a search button that opens a modal (also with Ctrl+K / Cmd+K).

The `data-pagefind-body` attribute tells Pagefind to only index what's inside that element, which keeps menus and footers out of the results. It's optional but worth adding. Have a look at [Configuring the index](https://pagefind.app/docs/indexing/) for `data-pagefind-ignore`, `data-pagefind-meta`, `data-pagefind-filter` and friends.

Your templates need a proper `<html>` element, Pagefind skips pages without one. Give it a `lang` attribute too: Pagefind uses it to build one index per language, which works nicely with Lektor alternatives.

### Template helpers

`pagefind_assets(ui=None)` renders the `<link>` and `<script>` tags for the UI.

`pagefind_ui(ui=None, assets=True, **options)` renders a search box, including the assets unless `assets=false`. Options depend on the UI:

- `ui="component"` (default): renders `<pagefind-modal-trigger>` and `<pagefind-modal>`. Options become attributes of the trigger, with underscores turned into dashes, e.g. `pagefind_ui(compact=true, shortcut="/")`.
- `ui="default"`: the older [Default UI](https://pagefind.app/docs/ui-usage/). Renders `<div id="search">` and the `new PagefindUI(...)` call. Options are passed to `PagefindUI` as they are, e.g. `pagefind_ui(ui="default", showSubResults=true)`. Use `element_id` to change the id of the div.

`pagefind_url(filename="")` gives you the URL of any file in the bundle, relative to the current page, e.g. `pagefind_url("pagefind.js")` if you want to use the [JS API](https://pagefind.app/docs/api/) or compose your own [components](https://pagefind.app/docs/components/):

```html+jinja
{{ pagefind_assets() }}
<pagefind-input></pagefind-input>
<pagefind-results></pagefind-results>
```

All helpers follow your project's `url_style`, so relative URLs work fine.

## Configuration

Everything is optional. Create `configs/pagefind.ini` if you need to change something:

```ini
# Set to false to turn indexing off without removing the plugin
enabled = true

# Also index when running "lektor server"
server = true

# Where the bundle goes, relative to the output folder
output_subdir = pagefind

# Passed on to Pagefind, see https://pagefind.app/docs/config-options/
root_selector = html
exclude_selectors = nav, .sidebar
glob = **/*.{html}
force_language = en
include_characters =
keep_index_url = false

# Print Pagefind's own output during the build
verbose = false

# Anything else you want to pass to the pagefind command
extra_args = --max-fragments 1000

# Use a different Pagefind binary (a name on PATH or a path relative to the project)
binary =

# Default UI for the template helpers: component or default
ui = component

# If the site lives in a subfolder, e.g. https://example.com/docs/
base_url = /docs/
```

Pagefind also reads a `pagefind.yml` (or `.toml`/`.json`) from the project folder, since that's where the plugin runs it from. Options set in `pagefind.ini` win. Don't set `site`, `output_subdir` or `output_path` there or in `extra_args`, the plugin takes care of those.

If you want the extended Pagefind build (better support for Chinese, Japanese and Thai), install `pagefind[extended]` in the same environment as Lektor, or point `binary` to `pagefind_extended`. The `PAGEFIND_BINARY_PATH` environment variable works too.

## Skipping the index

To build once without indexing, pass the `no-pagefind` flag:

```
lektor build -f no-pagefind
```

The existing bundle in the output folder is left alone.

## Dev server

`lektor server` runs a full build every time something changes, and the plugin reindexes after each of those builds. Pagefind is fast (well under a second for most Lektor sites), so search on the local preview stays up to date. If it gets in the way on a big site, set `server = false`.

When Pagefind fails during `lektor server`, the error is printed and the server keeps running. During `lektor build` it stops the build with an error, so you don't deploy a site with broken search.

## How the bundle survives pruning

Lektor removes files from the output folder it didn't build itself, which would include the Pagefind bundle. To avoid that, the plugin moves the bundle to a hidden folder (`.lektor-pagefind-keep`) while Lektor prunes and moves it back right after. `lektor clean` removes it along with everything else.

Pagefind writes each new index to `.lektor-pagefind-new` first and only replaces the old bundle when it succeeds, so old fragments don't pile up and a failed run doesn't leave you without search.

Both folders only exist for a moment during the build. If you have a page with the same path as `output_subdir` (`/pagefind/` by default), change one of them.

## Development

```
uv run noxfile.py
```

runs the tests on Python 3.10 to 3.14 against Lektor 3.3 and 3.4, plus ruff and a build check. For a quick run in your own venv: `pip install -e . lektor pytest && pytest`.

To try local changes on a real site, put a copy (or clone) of this repo in the site's `packages/` folder. That works with Lektor 3.4. Lektor 3.3 only picks up packages with a `setup.py` there, so on 3.3 install the plugin into Lektor's environment with `pip install -e` instead.

## License

BSD 3-Clause, see [LICENSE](https://github.com/F0liveira/lektor-pagefind/blob/master/LICENSE).
