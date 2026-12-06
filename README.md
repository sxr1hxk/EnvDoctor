# EnvDoctor

**Diagnose Python environments before they break your application.**

EnvDoctor is a local-first CLI that checks installed distribution metadata for missing dependencies and incompatible versions, optionally verifies imports, and runs the active interpreter's `pip check`. It never installs, upgrades, or removes packages.

## Install

```bash
python -m pip install .
```

For development:

```bash
python -m pip install -e ".[dev]"
pytest
```

## Usage

Check dependency metadata and pip consistency:

```bash
envdoctor
```

Check imports used by your application:

```bash
envdoctor --import requests --import numpy.linalg
```

Get JSON for CI or other tooling:

```bash
envdoctor --json
```

Skip the subprocess-based pip check:

```bash
envdoctor --no-pip-check
```

Use strict mode to fail on warnings as well as errors:

```bash
envdoctor --strict
```

## Exit codes

- `0`: no errors found (or warnings only without `--strict`)
- `1`: errors found, or warnings found with `--strict`

## What it checks

- Missing installed distributions required by installed packages
- Installed versions that do not satisfy declared version specifiers
- Import failures for explicitly requested modules
- The active Python interpreter's `python -m pip check` result

Environment markers are evaluated for the current interpreter. Import checks can execute module-level code, so only pass modules you trust.

## Design

EnvDoctor is read-only: it inspects local metadata and executes pip's consistency check. It does not contact package indexes or modify the environment.

## License

MIT
