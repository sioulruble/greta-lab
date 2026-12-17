# CLAUDE.md

greta-lab: a Python orchestrator for Greta, on Pipecat (mic → VAD → ASR → LLM → Greta).
Greta (`../greta`) is the "body": it keeps TTS (Azure), lip sync and animation. This repository
only sends text, driven through `greta_client` (ActiveMQ/STOMP, path dependency).

## Commands

```
uv sync                                  # install (Pipecat version pinned in pyproject.toml + uv.lock)
uv run greta-lab configs/minimal.yaml    # run a bot (from 5.4)
uv run pytest                            # unit tests (no Greta needed)
uv run ruff format && uv run ruff check
```

Greta must be running with ActiveMQ: `run minimal-visual-activemq` (Unity in Play mode) for a real
session, `run minimal-headless-activemq` for tools and tests. Only one Greta at a time.
Use a **headset**: Greta plays audio outside Python, there is no echo cancellation.

## Code rules

1. **Code and comments in English.**
2. **Minimalist.** As little code as possible to do the thing properly. No abstraction "for later": an interface appears only when there are two implementations.
3. **Few comments:** only the *why* that the code cannot say. No docstring repeating the signature, no per-line comments.
4. **Elegant:** precise names, short functions, type hints everywhere, no global state, `pathlib`, `async` end to end. `ruff format` + `ruff check` clean.
5. **Modular:** one component = one module with one responsibility. Services are built by a factory chosen in the YAML (`registry.py`), never hard-imported in the pipeline.
6. **At the end of every response that changes files, Claude lists the files touched** (created / modified / deleted), one line per file.
7. Python with **uv only**; no `.bat`; keys in `.env` (ignored), only `.env.example` is versioned.
8. One step = one branch = one merge (`build/`, `config/`, `feat/`, `fix/`, `docs/`, `test/`), never a phase number in the name.

**Git: the user runs every command that modifies the repository.** Claude reads `status` / `diff` / `log` and suggests the exact commands.

**We own the data model, not the plumbing:** our events (`events.py`, pydantic) are what we log, replay and analyse. Pipecat frames are only a transport.

**Pipecat upgrades are deliberate:** change the pinned version, re-run the tests, note any break. Every time Pipecat gets in the way, add a line to `docs/pipecat-limits.md`.
