import json

from typer.testing import CliRunner

from cloudleak.cli import app

runner = CliRunner()


def test_scan_json_with_no_checks_prints_empty_list():
    result = runner.invoke(app, ["scan", "--regions", "all", "--format", "json"])
    assert result.exit_code == 0
    assert json.loads(result.stdout) == []
