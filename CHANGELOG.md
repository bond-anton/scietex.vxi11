# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.1] - 2026-12-29

### Added

- Forgejo wiki mirrored from the documentation sources by
  `scripts/sync_wiki.py` and a Forgejo Actions workflow.
- Forgejo Actions workflows mirroring lint, tests and release: packages are
  published to the Forgejo package registry and to `pypi.buro-nts.ru`, and the
  Forgejo release is created from this changelog.

### Changed

- Documentation sources migrated from reStructuredText to MyST Markdown; the
  Read the Docs site is unchanged.

## [0.2.0] - 2026-12-28

### Added

- Sphinx documentation under `docs/`, published on Read the Docs, covering the
  VXI-11 standard, the implementation, usage, API reference and known
  deviations.
- Runnable examples under `examples/` with a README.
- `Documentation` project URL in `pyproject.toml`.

## [0.1.0] - 2026-12-28

### Added

- Hand-rolled XDR codec (`Packer`/`Unpacker`) with no runtime dependency.
- ONC RPC v2 client over TCP with RFC 5531 record marking.
- Portmapper `GETPORT` lookup for the VXI-11 core channel.
- VXI-11 core channel client: `create_link`, `device_write`, `device_read`,
  `device_clear`, `device_trigger`, `device_remote`, `device_local`,
  `destroy_link`.
- `Vxi11Device` high-level client: `open`, `close`, `write`, `read`, `query`,
  `clear`, `trigger`, `remote`, `local`.
