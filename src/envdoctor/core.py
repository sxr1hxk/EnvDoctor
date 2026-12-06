"""Environment inspection routines. All checks are local and do not install packages."""

from __future__ import annotations

import importlib
import re
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from importlib import metadata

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
            "findings": [asdict(item) for item in self.findings],
        }


def _installed_distributions() -> dict[str, metadata.Distribution]:
    installed: dict[str, metadata.Distribution] = {}
    for dist in metadata.distributions():
        name = dist.metadata.get("Name")
        if name:
            installed[canonicalize_name(name)] = dist
    return installed


def check_dependencies(installed: dict[str, metadata.Distribution] | None = None) -> list[Finding]:
    """Check declared requirements against installed versions and Python markers."""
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
            if requirement.marker and not requirement.marker.evaluate():
                continue
            target = canonicalize_name(requirement.name)
            dependency = installed.get(target)
            if dependency is None:
                findings.append(Finding(
                    "missing-dependency", "error",
                    f"{name} requires {requirement}, but it is not installed.",
                    name, f"Missing distribution: {requirement.name}",
                ))
                continue
            version_text = dependency.version
            try:
                version = Version(version_text)
            except InvalidVersion:
                findings.append(Finding(
                    "invalid-version", "warning",
                    f"{requirement.name} has an unparseable version: {version_text}",
                    requirement.name,
                ))
                continue
            if requirement.specifier and version not in requirement.specifier:
                findings.append(Finding(
                    "version-conflict", "error",
                    f"{name} requires {requirement}, but {requirement.name} {version} is installed.",
                    name, f"Installed version: {version_text}",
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


def diagnose(imports: Iterable[str] = (), include_pip_check: bool = True) -> Report:
    """Run environment checks and return a structured report."""
    installed = _installed_distributions()
    findings = check_dependencies(installed)
    findings.extend(check_imports(imports))
    if include_pip_check:
        findings.extend(check_pip_consistency())
    return Report(
        python=sys.version.split()[0],
        executable=sys.executable,
        packages_checked=len(installed),
        findings=findings,
    )
