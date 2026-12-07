# EnvDoctor

**Diagnose Python environments before they break your application.**

EnvDoctor is a local-first CLI for finding broken Python environments. It checks installed package metadata, validates a project's requirements file, optionally verifies imports, and runs the active interpreter's `pip check`. It never installs, upgrades, or removes packages.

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

Check installed package metadata and pip consistency:

```bash
envdoctor
```

Compare a project's requirements with the active environment:

```bash
envdoctor --requirements requirements.txt
```

Check imports used by your application:

```bash
envdoctor --import requests --import numpy.linalg
```

Combine checks and emit JSON for CI:

```bash
envdoctor --requirements requirements.txt --import my_package --json
```

Skip the subprocess-based pip check:

```bash
envdoctor --no-pip-check
```

Use strict mode to fail on warnings as well as errors:

```bash
envdoctor --strict
```

## What it checks

- Missing installed distributions required by installed packages
- Installed versions that do not satisfy declared version specifiers
- Missing or incompatible packages declared in a simple pip requirements file
- PEP 508 environment markers for the current interpreter
- Import failures for explicitly requested modules
- The active Python interpreter's `python -m pip check` result

The requirements-file reader supports package requirement lines, version specifiers, direct references and environment markers. Pip options and nested include directives are not interpreted and produce warnings so they are not silently ignored. Direct-reference requirements are parsed, but EnvDoctor only verifies that the named distribution is installed; it does not verify the installed package's download origin. Requested extras produce a warning because optional extra dependencies are not resolved. This is not a full replacement for pip's requirements-file parser.

Import checks can execute module-level code, so only pass modules you trust.

## Exit codes

- `0`: no errors found (or warnings only without `--strict`)
- `1`: errors found, or warnings found with `--strict`
- `2`: a requested input file could not be read

## Design

EnvDoctor is read-only: it inspects local metadata, reads the requirements file you specify, and executes pip's consistency check. It does not contact package indexes or modify the environment.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, tests, and the pull request process. Please report reproducible bugs with your Python version and a minimal example.

## License

MIT
