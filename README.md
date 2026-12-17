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
# create .env with DEEPGRAM_API_KEY=..., GROQ_API_KEY=... (and MISTRAL_API_KEY=... for Mistral)
```

On Windows, Silero VAD (onnxruntime) needs a recent
[Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe) (14.40 or later).

## Run

Start Greta with ActiveMQ (`run minimal-visual-activemq` in `greta`, Unity in Play mode), then:

```
uv run greta-lab configs/minimal.yaml           # add --rerun to watch it live in Rerun
```

Each run writes `sessions/<date-time>/`: `events.jsonl` (one event per line, the reference record)
and `session.json` (config and versions). To look at a session (the latest by default):

```
uv run python tools/show_session.py [sessions/<date-time>]    # timeline in the terminal
uv run greta-lab-view [sessions/<date-time>]                   # Rerun: turns, texts, latency per stage
```

Use a headset: Greta plays the audio outside Python, so there is no echo cancellation.
The conversation history only holds the sentences Greta started saying: after an interruption,
a sentence cut in the middle is kept whole (Greta reports only the start and end of a sentence).
