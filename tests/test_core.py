from dataclasses import dataclass

from envdoctor.core import (
    check_dependencies,
    check_imports,
    check_project_imports,
    check_requirements_file,
)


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


def test_requirements_file_detects_missing_and_conflicting_packages(tmp_path):
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("present-lib>=2\nmissing-lib==1.0\n# comment\n")
    installed = {"present-lib": FakeDist("1.0", []), "other": FakeDist("1.0", [])}
    findings = check_requirements_file(requirements, installed)
    assert [item.code for item in findings] == ["version-conflict", "missing-dependency"]


def test_requirements_file_respects_markers_and_warns_about_pip_options(tmp_path):
    requirements = tmp_path / "requirements.txt"
    requirements.write_text(
        'missing-lib; python_version < "2"\n'
        "--index-url https://pypi.org/simple\n"
        "-r base.txt\n"
    )
    findings = check_requirements_file(requirements, {})
    assert [item.code for item in findings] == [
        "unsupported-requirements-option", "unsupported-requirements-option"
    ]


def test_requirements_file_supports_continuations_and_utf8_bom(tmp_path):
    requirements = tmp_path / "requirements.txt"
    requirements.write_text(
        "\ufeffpresent-lib>=1, \\\n!=3.0\n",
        encoding="utf-8",
    )
    installed = {"present-lib": FakeDist("2.0", [])}
    assert check_requirements_file(requirements, installed) == []



def test_requirements_file_warns_when_extras_and_direct_reference_origin_are_unverified(tmp_path):
    requirements = tmp_path / "requirements.txt"
    requirements.write_text(
        "demo[security]>=1\n"
        "demo @ https://example.invalid/demo-1.0.whl\n"
    )
    installed = {"demo": FakeDist("1.2", [])}
    findings = check_requirements_file(requirements, installed)
    assert [item.code for item in findings] == [
        "unresolved-requirement-extras", "unverified-direct-reference"
    ]

def test_requirements_file_reports_invalid_lines(tmp_path):
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("this is not a valid requirement !!!\n")
    findings = check_requirements_file(requirements, {})
    assert findings[0].code == "invalid-requirement"


def test_project_import_audit_finds_missing_external_import(tmp_path):
    (tmp_path / "app.py").write_text("import ghost_package\n")
    findings = check_project_imports(tmp_path, installed={}, package_map={})
    assert len(findings) == 1
    assert findings[0].code == "missing-project-import"
    assert findings[0].package == "ghost_package"


def test_project_import_audit_accepts_installed_distribution_mapping(tmp_path):
    (tmp_path / "app.py").write_text("import requests\n")
    installed = {"requests": FakeDist("2.0", [])}
    findings = check_project_imports(
        tmp_path, installed=installed, package_map={"requests": ["requests"]},
    )
    assert findings == []


def test_project_import_audit_detects_stdlib_shadowing(tmp_path):
    (tmp_path / "json.py").write_text("value = 1\n")
    (tmp_path / "app.py").write_text("import json\n")
    findings = check_project_imports(tmp_path, installed={}, package_map={})
    assert [item.code for item in findings] == ["module-shadowing"]


def test_project_import_audit_skips_virtual_environment_and_relative_imports(tmp_path):
    (tmp_path / "app.py").write_text("from .local_module import value\n")
    venv = tmp_path / ".venv" / "lib"
    venv.mkdir(parents=True)
    (venv / "broken.py").write_text("import ghost_from_venv\n")
    assert check_project_imports(tmp_path, installed={}, package_map={}) == []
