# greta-lab

Talk to Greta's agents through a Python pipeline built on [Pipecat](https://github.com/pipecat-ai/pipecat):
microphone → VAD → speech recognition → LLM → Greta. Greta does the voice, lip sync and animation.

## Setup

Clone next to `greta` (the `greta_client` package is taken from `../greta/clients/python`):

```
projets/
  greta/
  greta-lab/
```

```
uv sync
cp .env.example .env      # then fill in the keys
```

On Windows, Silero VAD (onnxruntime) needs a recent
[Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe) (14.40 or later).
