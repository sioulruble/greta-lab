# Greta's behaviour with several FML

Measured with `tools/probe_greta.py`, Greta in `minimal-headless-activemq`, real Azure TTS (2026-12-17).

| Case | What Greta does |
|---|---|
| Latency `speak` → `start` (10 runs) | short (2 words, 1.8 s of audio): median 0.37 s (0.30–0.55); medium (12 words, 4.7 s): 0.48 s (0.36–0.73); long (29 words, 9.8 s): 0.60 s (0.53–0.78) |
| 2nd FML sent while the 1st is speaking | **Overlap**: the 2nd starts 0.56 s after it is sent, both voices play at once |
| 2nd FML sent while the 1st is prepared | **Overlap**: preparation is one after the other (the 2nd starts 0.36 s after the 1st), playback is not |
| `end` when two FML overlap | Both get `end` at the same moment, when the last animation finishes: `end` is not per request |
| `end` of a single FML | Audio end + ≈ 0.5 s (the `boundary` of the FML) |
| `stop()` with 3 FML sent | The 2 playing get `stopped` at once; the 3rd (still being prepared) gets **no event at all** (`wait` times out). The next FML starts normally (0.58 s) |

**Decision for `GretaOutput`:** Greta does not queue, so the queue is kept in Python. A sentence is sent only once the previous one has ended. Only one FML is ever in Greta at a time, so `end` stays reliable.
Cost: each sentence after the first one starts ≈ 0.5 s (boundary) + ≈ 0.4 s (latency) after the previous audio ends. 5.3 decides how to reduce that gap (shorter boundary on sentences that are not the last one, or sending the next sentence slightly before the end).
After `stop()`, never wait for the event of a request that had not started yet: it may never come.

**Gaze:** an intention that turns the eyes (`performative-lookleft`, `world-place-hereleft/right`, `emotion-sadness`) leaves them turned after the FML ends: in the references of `greta/tests/` (`15-regard`, `07-emotion-tristesse`), the last frame still has the eyeball FAP set (up to 121 500, i.e. 70°). Seen in Unity as eyes stuck far to the side. `fml.py` therefore only uses intentions without gaze.
