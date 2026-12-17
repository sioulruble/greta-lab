from pathlib import Path

import pytest

from greta_lab.config import ConfigError, load_config
from greta_lab.registry import build

PROMPT = "prompt.md"


def write_config(tmp_path: Path, text: str) -> Path:
    (tmp_path / PROMPT).write_text("Tu es Camille.", encoding="utf-8")
    path = tmp_path / "config.yaml"
    path.write_text(text.replace(PROMPT, (tmp_path / PROMPT).as_posix()), "utf-8")
    return path


def config_text(stt: str = "deepgram", llm: str = "groq", extra: str = "") -> str:
    return (
        f"stt: {{ provider: {stt}, language: fr }}\n"
        f"llm: {{ provider: {llm}, model: m, system_prompt: {PROMPT} }}\n{extra}"
    )


def test_valid_config(tmp_path: Path) -> None:
    config = load_config(write_config(tmp_path, config_text()))
    assert config.stt.provider == "deepgram"
    assert config.greta.port == 61613


def test_unknown_key(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="tts"):
        load_config(write_config(tmp_path, config_text(extra="tts: { provider: x }")))


def test_missing_prompt(tmp_path: Path) -> None:
    path = write_config(tmp_path, config_text())
    (tmp_path / PROMPT).unlink()
    with pytest.raises(ConfigError, match="system_prompt"):
        load_config(path)


def test_unknown_provider(tmp_path: Path) -> None:
    config = load_config(write_config(tmp_path, config_text(llm="nope")))
    with pytest.raises(ConfigError, match="'nope'.*groq, mistral"):
        build("llm", config.llm)


def test_missing_api_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    config = load_config(write_config(tmp_path, config_text()))
    with pytest.raises(ConfigError, match="GROQ_API_KEY"):
        build("llm", config.llm)


def test_builds_services(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("DEEPGRAM_API_KEY", "GROQ_API_KEY", "MISTRAL_API_KEY"):
        monkeypatch.setenv(name, "test")
    for llm in ("groq", "mistral"):
        config = load_config(write_config(tmp_path, config_text(llm=llm)))
        assert build("stt", config.stt) and build("llm", config.llm)
