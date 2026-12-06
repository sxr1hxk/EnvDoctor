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
    assert payload["findings"][0]["code"] == "missing-dependency"


def test_healthy_environment_exit_code(monkeypatch):
    from envdoctor import cli
    from envdoctor.core import Report

    monkeypatch.setattr(cli, "diagnose", lambda *a, **k: Report("3.12", "/python", 4, []))
    assert main(["--no-pip-check"]) == 0


def test_requirements_file_error_is_reported(tmp_path, capsys):
    from envdoctor import cli

    assert main(["--requirements", str(tmp_path / "missing.txt"), "--no-pip-check"]) == 2
    assert "No such file" in capsys.readouterr().err or "missing.txt" in capsys.readouterr().err
}
