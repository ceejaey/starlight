from __future__ import annotations

from pathlib import Path

import pytest

from openapi_mcp.config import ConfigError, load_settings


@pytest.fixture(autouse=True)
def _clear_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "OPENAPI_SPECS_DIR",
        "OPENAPI_MCP_TRANSPORT",
        "OPENAPI_MCP_HOST",
        "OPENAPI_MCP_PORT",
        "OPENAPI_MCP_PATH",
        "OPENAPI_MCP_ENV_FILE",
    ):
        monkeypatch.delenv(key, raising=False)


def test_requires_specs_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError, match="OPENAPI_SPECS_DIR is required"):
        load_settings([])


def test_cli_overrides_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fixtures_dir: Path,
) -> None:
    other_dir = tmp_path / "other_specs"
    other_dir.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAPI_SPECS_DIR", str(other_dir))

    settings = load_settings(["--specs-dir", str(fixtures_dir), "--transport", "http"])
    assert settings.specs_dir == fixtures_dir.resolve()
    assert settings.transport == "http"
    assert settings.host == "127.0.0.1"
    assert settings.port == 8000
    assert settings.path == "/mcp"


def test_env_file_loaded_and_process_env_wins(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fixtures_dir: Path,
) -> None:
    env_file = tmp_path / "custom.env"
    env_file.write_text(
        "\n".join(
            [
                f"OPENAPI_SPECS_DIR={fixtures_dir}",
                "OPENAPI_MCP_TRANSPORT=http",
                "OPENAPI_MCP_PORT=9999",
            ]
        )
    )

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAPI_MCP_PORT", "1234")  # process env wins

    settings = load_settings(["--env-file", str(env_file)])
    assert settings.specs_dir == fixtures_dir.resolve()
    assert settings.transport == "http"
    assert settings.port == 1234
    assert settings.env_file == env_file


def test_default_env_file_picked_up(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fixtures_dir: Path,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(f"OPENAPI_SPECS_DIR={fixtures_dir}\n")

    monkeypatch.chdir(tmp_path)
    settings = load_settings([])
    assert settings.specs_dir == fixtures_dir.resolve()
    assert settings.env_file == Path(".env")


def test_invalid_port_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fixtures_dir: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAPI_SPECS_DIR", str(fixtures_dir))
    monkeypatch.setenv("OPENAPI_MCP_PORT", "0")
    with pytest.raises(ConfigError, match="Invalid port"):
        load_settings([])


def test_specs_dir_must_exist(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    missing = tmp_path / "missing"
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError, match="does not exist"):
        load_settings(["--specs-dir", str(missing)])
