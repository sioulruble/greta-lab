import os
from collections.abc import Callable
from typing import Any

from pipecat.processors.frame_processor import FrameProcessor
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.services.groq.llm import GroqLLMService
from pipecat.services.mistral.llm import MistralLLMService
from pipecat.transcriptions.language import Language

from greta_lab.config import ConfigError, LLMConfig, STTConfig

Factory = Callable[[Any], FrameProcessor]
FACTORIES: dict[str, dict[str, Factory]] = {"stt": {}, "llm": {}}


def register(kind: str, provider: str) -> Callable[[Factory], Factory]:
    def add(factory: Factory) -> Factory:
        FACTORIES[kind][provider] = factory
        return factory

    return add


def build(kind: str, config: STTConfig | LLMConfig) -> FrameProcessor:
    providers = FACTORIES[kind]
    if config.provider not in providers:
        known = ", ".join(sorted(providers))
        raise ConfigError(
            f"unknown {kind} provider {config.provider!r} (known: {known})"
        )
    return providers[config.provider](config)


def api_key(name: str) -> str:
    if key := os.environ.get(name):
        return key
    raise ConfigError(f"{name} is not set (add it to .env)")


@register("stt", "deepgram")
def deepgram(config: STTConfig) -> DeepgramSTTService:
    settings = DeepgramSTTService.Settings(language=Language(config.language))
    return DeepgramSTTService(api_key=api_key("DEEPGRAM_API_KEY"), settings=settings)


@register("llm", "groq")
def groq(config: LLMConfig) -> GroqLLMService:
    settings = GroqLLMService.Settings(
        model=config.model, system_instruction=config.system_prompt.read_text("utf-8")
    )
    return GroqLLMService(api_key=api_key("GROQ_API_KEY"), settings=settings)


@register("llm", "mistral")
def mistral(config: LLMConfig) -> MistralLLMService:
    settings = MistralLLMService.Settings(
        model=config.model, system_instruction=config.system_prompt.read_text("utf-8")
    )
    return MistralLLMService(api_key=api_key("MISTRAL_API_KEY"), settings=settings)
