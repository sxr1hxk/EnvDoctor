import json

from envdoctor.cli import main


def test_json_output(capsys, monkeypatch):
    from envdoctor import cli
    from envdoctor.core import Finding, Report

    monkeypatch.setattr(cli, "diagnose", lambda *a, **k: Report("3.12", "/python", 4, [
        Finding("missing-dependency", "error", "missing")
    ]))
    assert main(["--json", "--no-pip-check"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["healthy"] is False
    assert payload["error_count"] == 1
    assert payload["warning_count"] == 0
    assert payload["findings"][0]["code"] == "missing-dependency"


def test_healthy_environment_exit_code(monkeypatch):
    from envdoctor import cli
    from envdoctor.core import Report

    monkeypatch.setattr(cli, "diagnose", lambda *a, **k: Report("3.12", "/python", 4, []))
    assert main(["--no-pip-check"]) == 0


def test_warning_only_report_is_labelled_and_succeeds_by_default(capsys, monkeypatch):
    from envdoctor import cli
    from envdoctor.core import Finding, Report

    monkeypatch.setattr(cli, "diagnose", lambda *a, **k: Report(
        "3.12", "/python", 4, [Finding("unsupported-requirements-option", "warning", "skipped")]
    ))
    assert main(["--no-pip-check"]) == 0
    assert "EnvDoctor: warnings" in capsys.readouterr().out



def test_strict_mode_fails_on_warning_only_report(monkeypatch):
    from envdoctor import cli
    from envdoctor.core import Finding, Report

    monkeypatch.setattr(cli, "diagnose", lambda *a, **k: Report(
        "3.12", "/python", 4, [Finding("unsupported-requirements-option", "warning", "skipped")]
    ))
    assert main(["--strict", "--no-pip-check"]) == 1

def test_requirements_file_error_is_reported(tmp_path, capsys):
    assert main(["--requirements", str(tmp_path / "missing.txt"), "--no-pip-check"]) == 2
    assert "missing.txt" in capsys.readouterr().err
