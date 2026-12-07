"""Environment inspection routines. All checks are local and do not install packages."""

from __future__ import annotations

import ast
import importlib
import re
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from importlib import metadata
from pathlib import Path

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    message: str
    package: str | None = None
    details: str | None = None


@dataclass
class Report:
    python: str
    executable: str
    packages_checked: int
    findings: list[Finding]

    @property
    def healthy(self) -> bool:
        return not any(item.severity == "error" for item in self.findings)

    def to_dict(self) -> dict:
        return {
            "python": self.python,
            "executable": self.executable,
            "packages_checked": self.packages_checked,
            "healthy": self.healthy,
            "error_count": sum(item.severity == "error" for item in self.findings),
            "warning_count": sum(item.severity == "warning" for item in self.findings),
            "findings": [asdict(item) for item in self.findings],
        }


def _installed_distributions() -> dict[str, metadata.Distribution]:
    installed: dict[str, metadata.Distribution] = {}
    for dist in metadata.distributions():
        name = dist.metadata.get("Name")
        if name:
            installed[canonicalize_name(name)] = dist
    return installed


def _check_requirement(
    requirement: Requirement,
    installed: dict[str, metadata.Distribution],
    source: str,
) -> Finding | None:
    if requirement.marker and not requirement.marker.evaluate():
        return None
    name = canonicalize_name(requirement.name)
    dependency = installed.get(name)
    if dependency is None:
        return Finding(
            "missing-dependency", "error",
            f"{source} requires {requirement}, but it is not installed.",
            requirement.name, f"Missing distribution: {requirement.name}",
        )
    version_text = dependency.version
    try:
        version = Version(version_text)
    except InvalidVersion:
        return Finding(
            "invalid-version", "warning",
            f"{requirement.name} has an unparseable version: {version_text}",
            requirement.name,
        )
    if requirement.specifier and version not in requirement.specifier:
        return Finding(
            "version-conflict", "error",
            f"{source} requires {requirement}, but {requirement.name} {version} is installed.",
            requirement.name, f"Installed version: {version_text}",
        )
    return None


def check_dependencies(installed: dict[str, metadata.Distribution] | None = None) -> list[Finding]:
    """Check installed distributions' declared requirements and environment markers."""
    installed = installed if installed is not None else _installed_distributions()
    findings: list[Finding] = []
    for name, dist in sorted(installed.items()):
        for raw in dist.requires or []:
            try:
                requirement = Requirement(raw)
            except InvalidRequirement:
                findings.append(Finding(
                    "invalid-metadata", "warning",
                    f"{name} declares an invalid requirement: {raw}", name,
                ))
                continue
            finding = _check_requirement(requirement, installed, name)
            if finding:
                findings.append(finding)
    return findings


def check_requirements_file(
    path: str | Path,
    installed: dict[str, metadata.Distribution] | None = None,
) -> list[Finding]:
    """Validate a simple pip requirements file against the current environment.

    Package requirement lines, continuations, version specifiers, direct references
    and PEP 508 environment markers are supported. Pip options and nested include
    directives produce warnings because they are not interpreted.
    """
    requirements_path = Path(path).expanduser()
    installed = installed if installed is not None else _installed_distributions()
    findings: list[Finding] = []
    raw_lines = requirements_path.read_text(encoding="utf-8-sig").splitlines()
    logical_lines: list[tuple[int, str]] = []
    pending = ""
    pending_start = 1
    for number, raw in enumerate(raw_lines, 1):
        stripped = raw.strip()
        if not pending:
            pending_start = number
        if stripped.endswith("\\"):
            pending += stripped[:-1].strip() + " "
            continue
        logical_lines.append((pending_start, pending + stripped))
        pending = ""
    if pending:
        logical_lines.append((pending_start, pending))

    for number, raw in logical_lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        # A whitespace-prefixed hash starts a pip comment; URL fragments remain intact.
        line = re.split(r"\s+#", line, maxsplit=1)[0].strip()
        if not line:
            continue
        if line.startswith("-"):
            option = line.split(maxsplit=1)[0]
            findings.append(Finding(
                "unsupported-requirements-option", "warning",
                f"Requirements-file option on line {number} was not interpreted.",
                details=f"Unsupported pip option: {option}",
            ))
            continue
        try:
            requirement = Requirement(line)
        except InvalidRequirement:
            findings.append(Finding(
                "invalid-requirement", "warning",
                f"Could not parse requirement on line {number} of {requirements_path}.",
                details=line[:200],
            ))
            continue
        source = f"{requirements_path}:{number}"
        finding = _check_requirement(requirement, installed, source)
        if finding:
            findings.append(finding)
        if requirement.extras:
            findings.append(Finding(
                "unresolved-requirement-extras", "warning",
                f"{source} requests optional extras for {requirement.name}; their dependencies are not resolved.",
                requirement.name, f"Requested extras: {', '.join(sorted(requirement.extras))}",
            ))
        if requirement.url:
            findings.append(Finding(
                "unverified-direct-reference", "warning",
                f"{source} uses a direct reference; the installed package origin is not verified.",
                requirement.name,
            ))
    return findings


def check_imports(modules: Iterable[str]) -> list[Finding]:
    """Attempt imports by module name and report failures without crashing."""
    findings = []
    for module in modules:
        if not module or not re.fullmatch(r"[A-Za-z_]\w*(\.[A-Za-z_]\w*)*", module):
            findings.append(Finding(
                "invalid-module-name", "warning",
                f"Skipped invalid module name: {module!r}", details="Use dotted Python identifiers.",
            ))
            continue
        try:
            importlib.import_module(module)
        except Exception as exc:  # Import-time exceptions are precisely what this check detects.  # noqa: BLE001
            findings.append(Finding(
                "broken-import", "error",
                f"Importing {module!r} failed: {type(exc).__name__}: {exc}",
                package=module, details=type(exc).__name__,
            ))
    return findings


def check_pip_consistency(timeout: float = 30.0) -> list[Finding]:
    """Run the current interpreter's pip check, with a bounded timeout."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "check"],
            capture_output=True, text=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired:
        return [Finding("pip-check-timeout", "warning", f"pip check exceeded {timeout:g}s.")]
    except OSError as exc:
        return [Finding("pip-check-unavailable", "warning", f"Could not run pip check: {exc}")]
    if result.returncode == 0:
        return []
    output = (result.stdout + "\n" + result.stderr).strip()
    return [Finding(
        "pip-check-failed", "error", "pip check reported dependency problems.",
        details=output[:4000] or f"Exit code: {result.returncode}",
    )]



PROJECT_SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "node_modules", "__pycache__",
    ".mypy_cache", ".pytest_cache", ".tox", "build", "dist",
}


def check_project_imports(
    project_path: str | Path,
    installed: dict[str, metadata.Distribution] | None = None,
    package_map: dict[str, list[str]] | None = None,
) -> list[Finding]:
    """Statically inspect project imports without executing project code.

    Static results are warnings because optional and dynamic imports cannot be
    resolved reliably from syntax alone.
    """
    root = Path(project_path).expanduser().resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"Project directory does not exist: {root}")
    installed = installed if installed is not None else _installed_distributions()
    package_map = package_map if package_map is not None else metadata.packages_distributions()
    installed_names = {canonicalize_name(name) for name in installed}
    stdlib = getattr(sys, "stdlib_module_names", set())
    module_roots = [root]
    if (root / "src").is_dir():
        module_roots.append(root / "src")
    local_modules: set[str] = set()
    for module_root in module_roots:
        local_modules.update(path.stem for path in module_root.glob("*.py"))
        local_modules.update(path.parent.name for path in module_root.glob("*/__init__.py"))

    findings: list[Finding] = []
    for source in sorted(root.rglob("*.py")):
        if any(part in PROJECT_SKIP_DIRS for part in source.relative_to(root).parts):
            continue
        if source.is_symlink():
            continue
        relative_name = source.relative_to(root).as_posix()
        try:
            tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        except (OSError, UnicodeError, SyntaxError) as exc:
            findings.append(Finding(
                "project-source-unreadable", "warning",
                f"Could not inspect {relative_name}: {type(exc).__name__}.",
                details=str(exc)[:300],
            ))
            continue

        imports: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".", 1)[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imports.add(node.module.split(".", 1)[0])

        for module in sorted(imports):
            local_paths = [
                module_root / f"{module}.py" for module_root in module_roots
            ] + [module_root / module / "__init__.py" for module_root in module_roots]
            local_path = next((path for path in local_paths if path.exists()), None)
            if local_path is not None:
                if module in stdlib or module in package_map:
                    findings.append(Finding(
                        "module-shadowing", "warning",
                        f"Project file shadows the imported module {module!r}.",
                        module, f"Import in {relative_name}; local path: {local_path.relative_to(root)}",
                    ))
                continue
            if module in stdlib or module in local_modules:
                continue
            distributions = package_map.get(module, [])
            if any(canonicalize_name(name) in installed_names for name in distributions):
                continue
            findings.append(Finding(
                "missing-project-import", "warning",
                f"Project imports {module!r}, but no matching installed distribution was found.",
                module, f"Import in {relative_name}; optional and dynamic imports may be false positives.",
            ))
    return findings


def diagnose(
    imports: Iterable[str] = (),
    include_pip_check: bool = True,
    requirements_file: str | Path | None = None,
    project_path: str | Path | None = None,
) -> Report:
    """Run environment checks and return a structured report."""
    installed = _installed_distributions()
    findings = check_dependencies(installed)
    if requirements_file is not None:
        findings.extend(check_requirements_file(requirements_file, installed))
    findings.extend(check_imports(imports))
    if project_path is not None:
        findings.extend(check_project_imports(project_path, installed))
    if include_pip_check:
        findings.extend(check_pip_consistency())
    return Report(
        python=sys.version.split()[0],
        executable=sys.executable,
        packages_checked=len(installed),
        findings=findings,
    )
