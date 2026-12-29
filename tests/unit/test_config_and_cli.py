from __future__ import annotations

import sys
from pathlib import Path

import pytest

from mcp_shield import cli
from mcp_shield.config import expand, load_config
from mcp_shield.yaml_loader import ConfigurationError
from tests.conftest import POLICY, ROOT

DEMO = ROOT / "config" / "demo.yaml"

MINIMAL = f"""
version: 1
database: data.db
policy: '{POLICY.as_posix()}'
servers:
  notes: {{transport: stdio, command: "${{PYTHON}}", args: ['{(ROOT / "test_servers/notes_server.py").as_posix()}']}}
clients:
  - {{id: agent, role: analyst}}
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_paths_are_relative_to_the_file(tmp_path: Path) -> None:
    config = load_config(write(tmp_path, MINIMAL))
    assert config.database == (tmp_path / "data.db").resolve()
    assert config.servers["notes"].command == sys.executable  # type: ignore[union-attr]
    assert config.client("agent").role == "analyst"
    with pytest.raises(ConfigurationError):
        config.client("ghost")


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("version: 1", "version: 3", "version"),
        ("database: data.db", "database: data.db\ndatabse: x", "databse"),
        ("notes:", "my__notes:", "server id"),
        ("transport: stdio", "transport: carrier-pigeon", "transport"),
        ("clients:", "clients:\n  - {id: agent, role: operator}", "unique"),
        ("version: 1", "version: 1\ninspection: {block_at: informational}", "block_at"),
        ("${PYTHON}", "${NOT_SET_ANYWHERE}", "NOT_SET_ANYWHERE"),
    ],
)
def test_invalid_configuration_is_refused(tmp_path: Path, old: str, new: str, message: str) -> None:
    with pytest.raises(ConfigurationError, match=message):
        load_config(write(tmp_path, MINIMAL.replace(old, new, 1)))


def test_missing_file() -> None:
    with pytest.raises(ConfigurationError, match="cannot read"):
        load_config(Path("nowhere.yaml"))


def test_expand() -> None:
    assert expand("a-${X}", {"X": "1"}) == "a-1"


def test_validate_command(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    assert cli.main(["validate", "-c", str(DEMO)]) == 0
    assert "Valid" in capsys.readouterr().out
    bad = write(tmp_path, MINIMAL.replace("role: analyst", "role: ghost"))
    assert cli.main(["validate", "-c", str(bad)]) == 2
    assert "ghost" in capsys.readouterr().err


def test_reset_needs_confirmation(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = write(tmp_path, MINIMAL)
    assert cli.main(["reset-db", "-c", str(path)]) == 0
    (tmp_path / "data.db").write_text("x")
    assert cli.main(["reset-db", "-c", str(path)]) == 2
    assert (tmp_path / "data.db").exists()
    assert cli.main(["reset-db", "-c", str(path), "--yes"]) == 0
    assert not (tmp_path / "data.db").exists()


def test_token_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["token"]) == 0
    assert len(capsys.readouterr().out.strip()) >= 40


@pytest.mark.slow
def test_inspect_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["inspect", "-c", str(write(tmp_path, MINIMAL))]) == 0
    assert "notes/list_notes" in capsys.readouterr().out
    poisoned = MINIMAL.replace("notes", "untrusted")
    assert cli.main(["inspect", "-c", str(write(tmp_path, poisoned))]) == 1
    assert "INJ-003" in capsys.readouterr().out
