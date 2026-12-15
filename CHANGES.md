# Changelog

## 0.1.1 (2026-12-15)

- Use a full URL for the license link in the README, so it isn't broken on PyPI and getlektor.com

## 0.1.0 (2026-12-15)

First release.

- Run Pagefind over the output folder after each full build, using the binary from the `pagefind` package on PyPI
- Keep the bundle when Lektor prunes the output, and replace it in one go so stale index files don't pile up
- Template helpers `pagefind_assets()`, `pagefind_ui()` and `pagefind_url()` for the Component UI and the Default UI
- Settings in `configs/pagefind.ini`, a `no-pagefind` build flag and a `server` option for `lektor server`
