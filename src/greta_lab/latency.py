from greta_lab.events import (
    AgentSpeech,
    AnyEvent,
    LLMResponse,
    UserSpeechStopped,
)

Stages = dict[str, float]


class ReplyLatency:
    """Follows the events and gives, when Camille starts a reply, how long each
    stage took since the end of the user's turn."""

    def __init__(self) -> None:
        self._t_user_stopped: float | None = None
        self._t_first_text: float | None = None
        self._t_sent: float | None = None

    def update(self, event: AnyEvent) -> Stages | None:
        match event:
            case UserSpeechStopped():
                self._t_user_stopped = event.t
            case LLMResponse():
                self._t_first_text = event.t_first_text
            case AgentSpeech(state="sent"):
                self._t_sent = event.t
            case AgentSpeech(state="start"):
                return self._stages(event.t)
        return None

    def _stages(self, t_start: float) -> Stages | None:
        stopped, first_text, sent = (
            self._t_user_stopped,
            self._t_first_text,
            self._t_sent,
        )
        if stopped is None or sent is None:
            return None
        self._t_user_stopped = None
        stages = {"total": t_start - stopped}
        if first_text is not None and stopped <= first_text <= sent:
            stages |= {"llm": first_text - stopped, "wait": sent - first_text}
        return stages | {"greta": t_start - sent}


def describe(stages: Stages) -> str:
    parts = " + ".join(
        f"{name} {stages[key]:.2f}"
        for key, name in (("llm", "LLM"), ("wait", "wait"), ("greta", "Greta"))
        if key in stages
    )
    return f"{stages['total']:.2f} s = {parts}"
