import json
import os
import re
from loguru import logger

from pipecat.frames.frames import Frame
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.services.google.tts import GoogleTTSService
from pipecat.services.groq.llm import GroqLLMService
from pipecat.transcriptions.language import Language
from pipecat.transports.daily.transport import DailyParams, DailyTransport

def create_transport(room_url, token):
    daily_params = DailyParams(
        audio_out_enabled=True,
        audio_in_enabled=True,
        video_out_enabled=False
    )
    
    return DailyTransport(room_url, token, "Chatbot", daily_params)

def create_stt():
    return DeepgramSTTService(
        api_key=os.getenv("DEEPGRAM_API_KEY"),
        settings=DeepgramSTTService.Settings(
            model="nova-3-general",
            language="hi",
            punctuate=True,
            smart_format=True,
            extra={"language": "hi"}
        ),
    )

def create_llm(system_instruction):
    return GroqLLMService(
        api_key=os.getenv("GROQ_API_KEY_THREE"),
        settings=GroqLLMService.Settings(
            model="openai/gpt-oss-120b",
            system_instruction=system_instruction,
        )
    )

def create_tts():
    account_info = json.load(open("./google-credentials_three.json", "r"))
    creds_json = json.dumps(account_info)
    return GoogleTTSService(
        credentials=creds_json,
        settings=GoogleTTSService.Settings(
            voice="hi-IN-Chirp3-HD-Kore",
            language=Language.HI_IN,
        ),
    )

def clean_text(text):
    # Remove brackets and their content (optional — remove only brackets: uncomment line below)
    text = re.sub(r'\[.*?\]|\(.*?\)|\{.*?\}', '', text)

    # Remove emojis
    emoji_pattern = re.compile(
        "["
        u"\U0001F600-\U0001F64F"  # emoticons
        u"\U0001F300-\U0001F5FF"  # symbols & pictographs
        u"\U0001F680-\U0001F6FF"  # transport & map symbols
        u"\U0001F1E0-\U0001F1FF"  # flags
        u"\U00002700-\U000027BF"  # dingbats
        u"\U000024C2-\U0001F251"
        "]+", flags=re.UNICODE)
    text = emoji_pattern.sub(r'', text)

    # Remove newlines and tabs
    text = text.replace('\n', '').replace(
        '\t', '').replace("”", '').replace("*", '').replace("-", ' ').replace("...", '')

    # Optional: collapse multiple spaces
    text = re.sub(' +', ' ', text)

    return text


class TextTransformationProcessor(FrameProcessor):
    def __init__(self):
        super().__init__()

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)

        if hasattr(frame, "text") and frame.text:
            original_text = frame.text
            transformed_text = clean_text(original_text)

            # Only update the frame if text was actually changed
            if transformed_text != original_text:
                logger.debug(
                    f"Text transformed: '{original_text}' -> '{transformed_text}'")
                frame.text = transformed_text

        # Pass the frame (modified or not) to the next processor
        await self.push_frame(frame, direction)

    async def cleanup(self) -> None:
        await super().cleanup()