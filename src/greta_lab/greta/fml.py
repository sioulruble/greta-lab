import re
from xml.sax.saxutils import escape

# Greta reports `end` this long after the audio ends, and the next sentence is
# only sent then (docs/greta-behaviour.md): it is the pause between sentences.
PAUSE = 0.1

SPAN = 'id="i1" start="s1:tm1" end="s1:tm2" importance="1.0"'
GREET = f'<performative {SPAN} type="greet"/>'
BEAT = f'<beat {SPAN} type="right"/>'

# Keywords stand in for intentions chosen by the LLM, to try gestures in a
# conversation. None of them moves the gaze: Greta leaves the eyes turned
# after a gaze intention ends (docs/greta-behaviour.md). Left and right are
# Camille's.
KEYWORDS = {
    "bonjour": GREET,
    "salut": GREET,
    "gauche": f'<deictic {SPAN} type="onmyleft"/>',
    "droite": f'<world {SPAN} ref_type="place" prop_type="here"/>',
}
# A beat on every sentence is too much: only long sentences get one.
BEAT_MIN_WORDS = 8

TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<fml-apml>
<bml>
<speech id="s1" start="0.0" language="english" voice="marytts" type="SAPI4" text="">
<description level="1" type="gretabml"><reference>tmp/from-fml-apml.pho</reference></description>
<tm id="tm1"/>{text}
<tm id="tm2"/>
<boundary type="LL" id="s1b" start="s1:tm2" end="s1:tm2+{pause}"/>
</speech>
</bml>
<fml>
{intention}
</fml>
</fml-apml>
"""


def intention(sentence: str) -> str:
    words = set(re.findall(r"\w+", sentence.lower()))
    if tag := next((t for word, t in KEYWORDS.items() if word in words), None):
        return tag
    return BEAT if len(sentence.split()) >= BEAT_MIN_WORDS else ""


def to_fml(sentence: str) -> str:
    return TEMPLATE.format(
        text=escape(sentence), pause=PAUSE, intention=intention(sentence)
    )
