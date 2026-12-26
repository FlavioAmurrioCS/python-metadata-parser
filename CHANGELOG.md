# python-metadata-parser Change Log

## v0.2.0 - 2026-12-26

### Removed

- Support for Python 3.9 and 3.10. `python-metadata-parser` now requires Python 3.11 or newer. Users on Python 3.9 and 3.10 can stay on v0.1.3.

### Fixed

- `load_wheel_package` reads wheels with a `.data` folder, such as `ruff`. It raised a `KeyError` before.
- Non-ASCII text in metadata from files, wheels and URLs is read as UTF-8. It came out garbled before.

## v0.1.3 - 2025-10-20

Releases up to v0.1.3 came before this changelog. Their notes are on the
[GitHub releases page](https://github.com/FlavioAmurrioCS/python-metadata-parser/releases).
