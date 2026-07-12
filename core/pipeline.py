import aiohttp
import datetime
from loguru import logger
from zoneinfo import ZoneInfo

from pipecat.audio.vad.silero import SileroVADAnalyzer, VADParams
from pipecat.frames.frames import LLMRunFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import WorkerRunner
from pipecat.pipeline.task import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
    UserTurnStoppedMessage,
    AssistantTurnStoppedMessage,
)
from pipecat.processors.frameworks.rtvi import RTVIProcessor
from pipecat.turns.user_mute import MuteUntilFirstBotCompleteUserMuteStrategy
from pipecat.turns.user_stop import SpeechTimeoutUserTurnStopStrategy
from pipecat.turns.user_turn_strategies import UserTurnStrategies

from core.constants import CHHAPPAN_BHOG_PROMPT
from core.function_calling_utils import add_to_cart_from_api, add_to_cart_function, checkout_function, fetch_hamper_details_from_api, fetch_product_details_from_api, hamper_details_function, process_checkout_from_api, product_details_function
from core.services import create_llm, create_stt, create_transport, create_tts, TextTransformationProcessor
from runner import configure

async def build_and_run_bot():
    async with aiohttp.ClientSession() as session:
        (room_url, token) = await configure(session)

        call_transcript = [""]
        last_product_state = {
            "last_product": None
        }

        transport = create_transport(room_url, token)
        stt = create_stt()
        llm = create_llm(CHHAPPAN_BHOG_PROMPT)
        tts = create_tts()

        context = LLMContext(tools=[add_to_cart_function, checkout_function, hamper_details_function, product_details_function])
        user_aggregator, assistant_aggregator = LLMContextAggregatorPair(
            context,
            user_params=LLMUserAggregatorParams(
                vad_analyzer=SileroVADAnalyzer(
                    params=VADParams(
                        confidence=0.7,
                        start_secs=0.2,
                        stop_secs=0.4,
                        min_volume=0.6,
                    )
                ),
                user_mute_strategies=[MuteUntilFirstBotCompleteUserMuteStrategy()],
                user_turn_strategies=UserTurnStrategies(
                    stop=[SpeechTimeoutUserTurnStopStrategy(user_speech_timeout=0.1)]
                ),
                user_idle_timeout=5.0,
            ),
        )

        rtvi = RTVIProcessor()

        llm.register_function(
            "get_product_details", 
            lambda params: fetch_product_details_from_api(params, rtvi, last_product_state)
        )
        llm.register_function(
            "get_hamper_details", 
            lambda params: fetch_hamper_details_from_api(params, rtvi, last_product_state)
        )

        llm.register_function(
            "add_to_cart",
            lambda params: add_to_cart_from_api(params, rtvi, last_product_state)
        )

        llm.register_function(
            "process_checkout",
            lambda params: process_checkout_from_api(params, rtvi)
        )

        ttp = TextTransformationProcessor()

        pipeline = Pipeline(
            [
                transport.input(),
                stt,
                user_aggregator,
                llm,
                ttp,
                tts,
                transport.output(),
                assistant_aggregator,
            ]
        )

        params = PipelineParams(
            allow_interruptions=True,
            enable_metrics=True,
            enable_usage_metrics=True,
        )

        worker = PipelineWorker(pipeline, params=params)

        @worker.rtvi.event_handler("on_client_ready")
        async def on_client_ready(rtvi):
            await rtvi.set_bot_ready()

        @transport.event_handler("on_first_participant_joined")
        async def on_first_participant_joined(transport, participant):
            await transport.capture_participant_transcription(participant["id"])

        @transport.event_handler("on_participant_left")
        async def on_participant_left(transport, participant, reason):
            logger.info(f"Participant left: {participant}")
            await worker.cancel()

        @transport.event_handler("on_client_disconnected")
        async def on_client_disconnected(transport, client):
            logger.info("Client disconnected - terminating pipeline")
            await worker.cancel()
        
        @transport.event_handler("on_app_message")
        async def on_app_message(transport, message, sender):
            logger.debug(f"Received app message: {message}")
            # Frontend sends this on the user's very first unmute click
            logger.debug(message.get("data"))
            json_obj = message.get("data")
            logger.debug(json_obj.get('t'))
            if json_obj.get('t')== "user-ready":
                logger.info("User ready signal received — triggering intro")
                context.add_message(
                    {"role": "developer", "content": "Please introduce yourself to the user and talk in colloquial yet respectful hindi."}
                )
                await worker.queue_frames([LLMRunFrame()])

        @user_aggregator.event_handler("on_user_turn_stopped")
        async def on_user_turn_stopped(aggregator, strategy, message: UserTurnStoppedMessage):
            if not message.timestamp:
                return
            utc_time = datetime.datetime.fromisoformat(message.timestamp)
            ist_time = utc_time.astimezone(ZoneInfo("Asia/Kolkata"))
            line = f"[{ist_time.strftime('%Y-%m-%d %I:%M:%S %p')}] user: {message.content}"
            call_transcript[0] += f"\n{line}"
            logger.info(line)

        @assistant_aggregator.event_handler("on_assistant_turn_stopped")
        async def on_assistant_turn_stopped(aggregator, message: AssistantTurnStoppedMessage):
            if not message.timestamp:
                return
            utc_time = datetime.datetime.fromisoformat(message.timestamp)
            ist_time = utc_time.astimezone(ZoneInfo("Asia/Kolkata"))
            line = f"[{ist_time.strftime('%Y-%m-%d %I:%M:%S %p')}] assistant: {message.content}"
            call_transcript[0] += f"\n{line}"
            logger.info(line)

        runner = WorkerRunner()
        await runner.add_workers(worker)
        await runner.run()