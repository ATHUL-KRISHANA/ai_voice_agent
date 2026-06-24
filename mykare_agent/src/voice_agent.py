# agent.py

import logging
from datetime import datetime, date, time as dtime, timedelta, timezone
from dotenv import load_dotenv

from sqlalchemy.orm import Session
from livekit import agents
from livekit.agents import AgentServer, AgentSession, Agent, inference, room_io, TurnHandlingOptions, function_tool
from livekit.plugins import ai_coustics

from mykare_agent.db.session import SessionLocal
from mykare_agent.db.models import User, ConversationHistory, Slot
from mykare_agent.src.assistant import Assistant,SessionData

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

load_dotenv()




server = AgentServer()

@server.rtc_session(agent_name="clinic-receptionist")
async def clinic_agent(ctx: agents.JobContext):
    session_data = SessionData()

    session = AgentSession(
        stt=inference.STT(model="deepgram/nova-3", language="multi"),
        llm=inference.LLM(
            model="google/gemini-2.5-flash-lite",
            extra_kwargs={"max_completion_tokens": 1000},
        ),
        tts=inference.TTS(
            model="cartesia/sonic-3",
            voice="9626c31c-bec5-4cca-baa8-f8ba9e84c8bc",
        ),
        turn_handling=TurnHandlingOptions(
            turn_detection=inference.TurnDetector(),
        ),
    )

    await session.start(
        room=ctx.room,
        agent=Assistant(session_data),
        room_options=room_io.RoomOptions(
            audio_input=room_io.AudioInputOptions(
                noise_cancellation=ai_coustics.audio_enhancement(
                    model=ai_coustics.EnhancerModel.QUAIL_VF_S
                ),
            ),
        ),
    )

    await session.generate_reply(
        instructions="Greet the patient warmly, then immediately ask for their phone number to get started."
    )


