from __future__ import annotations

import pytest

from detector_api.config import ConfigurationError, MCPServerConfig, Settings


def test_defaults_target_ai_detect_and_plagiarism_free():
    settings = Settings.from_env({})

    assert settings.ai_detect.command == "ai-detect-mcp"
    assert settings.ai_detect.args == ()
    assert settings.ai_detect.inherit_env is True
    assert settings.plagiarism_free.url == "https://plagiarism.free/mcp"
    assert settings.plagiarism_free.api_key is None
    assert settings.plagiarism_free.oauth_store_dir.name == ".oauth"
    assert settings.plagiarism_check.max_wait == 240.0
    assert settings.plagiarism_check.allow_credits is False
    assert settings.uploads.max_bytes == 10 * 1024 * 1024
    assert settings.cors_allow_origins == ()


def test_values_are_read_from_the_environment():
    settings = Settings.from_env(
        {
            "AI_DETECT_MCP_COMMAND": r"C:\ai\python.exe",
            "AI_DETECT_MCP_ARGS": '["-m", "ai_detect.server"]',
            "AI_DETECT_MCP_ENV": '{"NODE_ENV": "production"}',
            "AI_DETECT_MCP_CWD": r"C:\ai",
            "AI_DETECT_MCP_CALL_TIMEOUT": "12.5",
            "PLAGIARISM_FREE_API_KEY": " cle-secrete ",
            "PLAGIARISM_FREE_OAUTH_DIR": r"C:\jetons",
            "PLAGIARISM_FREE_POLL_INTERVAL": "1",
            "PLAGIARISM_FREE_MAX_WAIT": "90",
            "MAX_UPLOAD_MB": "2.5",
            "CORS_ALLOW_ORIGINS": "http://localhost:3000, https://app.example.com",
        }
    )

    assert settings.ai_detect.command == r"C:\ai\python.exe"
    assert settings.ai_detect.args == ("-m", "ai_detect.server")
    assert settings.ai_detect.extra_env == {"NODE_ENV": "production"}
    assert settings.ai_detect.cwd == r"C:\ai"
    assert settings.ai_detect.call_timeout == 12.5
    assert settings.plagiarism_free.api_key == "cle-secrete"
    assert str(settings.plagiarism_free.oauth_store_dir) == r"C:\jetons"
    assert settings.plagiarism_check.poll_interval == 1.0
    assert settings.plagiarism_check.max_wait == 90.0
    assert settings.uploads.max_bytes == int(2.5 * 1024 * 1024)
    assert settings.cors_allow_origins == ("http://localhost:3000", "https://app.example.com")


def test_api_key_is_hidden_from_repr():
    settings = Settings.from_env({"PLAGIARISM_FREE_API_KEY": "cle-secrete"})

    assert "cle-secrete" not in repr(settings)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("AI_DETECT_MCP_ARGS", "pas du json"),
        ("AI_DETECT_MCP_ARGS", '{"a": 1}'),
        ("AI_DETECT_MCP_ENV", '{"PORT": 3000}'),
        ("AI_DETECT_MCP_INHERIT_ENV", "peut-être"),
        ("AI_DETECT_MCP_CALL_TIMEOUT", "-1"),
        ("AI_DETECT_MCP_STARTUP_TIMEOUT", "lent"),
        ("PLAGIARISM_FREE_MAX_WAIT", "0"),
        ("MAX_UPLOAD_MB", "beaucoup"),
    ],
)
def test_invalid_values_are_rejected_with_a_clear_error(key, value):
    with pytest.raises(ConfigurationError, match=key):
        Settings.from_env({key: value})


def test_inherited_environment_includes_hf_token_and_extra_values():
    config = MCPServerConfig(name="x", command="x", extra_env={"EXTRA": "1"}, inherit_env=True)

    env = config.build_env({"HF_TOKEN": "jeton", "PATH": "/bin"})

    assert env == {"HF_TOKEN": "jeton", "PATH": "/bin", "EXTRA": "1"}


def test_non_inherited_environment_only_passes_extra_values():
    assert MCPServerConfig(name="x", command="x").build_env({"SECRET": "s"}) is None
    assert MCPServerConfig(name="x", command="x", extra_env={"A": "1"}).build_env({"SECRET": "s"}) == {
        "A": "1"
    }
