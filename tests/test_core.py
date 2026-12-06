from dataclasses import dataclass

from envdoctor.core import check_dependencies, check_imports


@dataclass
class FakeDist:
    version: str
    requires: list[str]


def test_reports_missing_dependency():
    findings = check_dependencies({"app": FakeDist("1.0", ["missing-lib>=2"])})
    assert [item.code for item in findings] == ["missing-dependency"]
    assert findings[0].severity == "error"


def test_reports_version_conflict():
    installed = {
        "app": FakeDist("1.0", ["lib>=2"]),
        "lib": FakeDist("1.5", []),
    }
    findings = check_dependencies(installed)
    assert len(findings) == 1
    assert findings[0].code == "version-conflict"


def test_honors_environment_markers():
    installed = {"app": FakeDist("1.0", ['missing-lib; python_version < "2"'])}
    assert check_dependencies(installed) == []


def test_import_check_reports_missing_module():
    findings = check_imports(["envdoctor_module_that_does_not_exist_123"])
    assert len(findings) == 1
    assert findings[0].code == "broken-import"


def test_import_check_skips_invalid_names():
    findings = check_imports(["not a module"])
    assert findings[0].code == "invalid-module-name"


def test_import_check_accepts_valid_module():
    assert check_imports(["json"]) == []
