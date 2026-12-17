from xml.sax.saxutils import escape

# Greta reports `end` this long after the audio ends, and the next sentence is
# only sent then (docs/greta-behaviour.md): it is the pause between sentences.
PAUSE = 0.1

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
</fml>
</fml-apml>
"""


def to_fml(sentence: str) -> str:
    return TEMPLATE.format(text=escape(sentence), pause=PAUSE)
