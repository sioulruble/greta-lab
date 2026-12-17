from greta_client import GretaClient
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.transports.local.audio import (
    LocalAudioTransport,
    LocalAudioTransportParams,
)
from pipecat.workers.runner import WorkerRunner

from greta_lab.clock import Clock
from greta_lab.config import Config
from greta_lab.greta.output import GretaOutput
from greta_lab.observers.rerun_view import spawn_view
from greta_lab.observers.session_log import SessionLog, new_session_dir
from greta_lab.registry import build


async def run(config: Config, rerun: bool = False) -> None:
    stt, llm = build("stt", config.stt), build("llm", config.llm)
    transport = LocalAudioTransport(LocalAudioTransportParams(audio_in_enabled=True))
    aggregators = LLMContextAggregatorPair(
        LLMContext(),
        user_params=LLMUserAggregatorParams(vad_analyzer=SileroVADAnalyzer()),
    )
    async with GretaClient(config.greta.host, config.greta.port) as greta:
        pipeline = Pipeline(
            [
                transport.input(),
                stt,
                aggregators.user(),
                llm,
                GretaOutput(greta, language=config.stt.language),
                aggregators.assistant(),
            ]
        )
        directory = new_session_dir()
        view = spawn_view(directory.name) if rerun else None
        log = SessionLog(directory, config, Clock(), view.log if view else None)
        runner = WorkerRunner()
        await runner.add_workers(PipelineWorker(pipeline, observers=[log]))
        try:
            await runner.run()
        finally:
            log.close()
