from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, FilePath, ValidationError


class ConfigError(Exception):
    pass


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class STTConfig(Section):
    provider: str
    language: str = "fr"


class LLMConfig(Section):
    provider: str
    model: str
    system_prompt: FilePath


class GretaConfig(Section):
    host: str = "localhost"
    port: int = 61613


class Config(Section):
    stt: STTConfig
    llm: LLMConfig
    greta: GretaConfig = GretaConfig()


def load_config(path: Path) -> Config:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return Config.model_validate(data)
    except (OSError, yaml.YAMLError, ValidationError) as e:
        raise ConfigError(f"{path}: {e}") from None
