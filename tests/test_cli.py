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
