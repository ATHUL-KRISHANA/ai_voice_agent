# agent.py

import signal
import asyncio
import json
import logging
from datetime import datetime, date, time as dtime
from dotenv import load_dotenv

from sqlalchemy.orm import Session
from livekit import agents
from livekit.agents import AgentServer, AgentSession, Agent, inference, room_io, TurnHandlingOptions, function_tool
from livekit.plugins import ai_coustics

# Your existing DB imports
from mykare_agent.db.session import SessionLocal
from mykare_agent.db.models import User, ConversationHistory, Slot

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

load_dotenv()


# ─────────────────────────────────────────────
# DB helpers
# ─────────────────────────────────────────────

def get_or_create_user(db: Session, phno: str, name: str | None = None) -> User:
    user = db.query(User).filter(User.phno == phno).first()
    if not user:
        user = User(phno=phno, name=name)
        db.add(user)
        db.commit()
        db.refresh(user)
    elif name and not user.name:
        user.name = name
        db.commit()
    return user


def save_conversation(db: Session, user: User, summary: str, intent: str):
    conv = ConversationHistory(
        user_id=user.user_id,
        phno=user.phno,
        conversation_summary=summary,
        disease_or_event=intent,
        timestamp=datetime.utcnow(),
    )
    db.add(conv)
    db.commit()


def book_slot(db: Session, user: User, appt_date: date, appt_time: dtime) -> Slot | None:
    slot = (
        db.query(Slot)
        .filter(Slot.date == appt_date, Slot.time == appt_time, Slot.is_booked == False)
        .first()
    )
    if slot:
        slot.is_booked = True
        slot.booked_by = user.user_id
        slot.booked_at = datetime.utcnow()
        db.commit()
        db.refresh(slot)
    return slot


# ─────────────────────────────────────────────
# Collected info container (per session)
# ─────────────────────────────────────────────

class SessionData:
    def __init__(self):
        self.name: str | None = None
        self.phno: str | None = None
        self.appt_date: str | None = None   # "YYYY-MM-DD"
        self.appt_time: str | None = None   # "HH:MM"
        self.intent: str | None = None
        self.transcript_parts: list[str] = []


# ─────────────────────────────────────────────
# Agent
# ─────────────────────────────────────────────

class Assistant(Agent):
    def __init__(self, session_data: SessionData) -> None:
        self._data = session_data

        super().__init__(
            instructions="""You are a friendly medical clinic receptionist voice AI.
Your job is to help patients book appointments or answer general questions.

During the conversation you MUST collect:
1. Patient's full name
2. Phone number (10 digits)
3. Preferred appointment date (ask for day/month if unclear)
4. Preferred appointment time (morning/afternoon slots available 9 AM – 5 PM)
5. Reason for visit / chief complaint (e.g. fever, follow-up, dental pain)

Once you have all 5 pieces of information, call the `save_patient_info` tool to store them.
Keep responses short, warm, and clear. No markdown, no asterisks, no emojis.""",
        )

    # ── tool the LLM can call mid-conversation ──
    @function_tool()
    async def save_patient_info(
        self,
        name: str,
        phone_number: str,
        appointment_date: str,   # YYYY-MM-DD
        appointment_time: str,   # HH:MM  (24h)
        reason_for_visit: str,
    ) -> str:
        """
        Save the patient's appointment details to the database.
        Call this once you have collected all required information from the patient.

        Args:
            name: Patient's full name
            phone_number: Patient's 10-digit phone number
            appointment_date: Date in YYYY-MM-DD format
            appointment_time: Time in HH:MM 24-hour format
            reason_for_visit: Chief complaint or reason for the appointment
        """
        self._data.name = name
        self._data.phno = phone_number
        self._data.appt_date = appointment_date
        self._data.appt_time = appointment_time
        self._data.intent = reason_for_visit

        try:
            db = SessionLocal()
            appt_date_obj = date.fromisoformat(appointment_date)
            appt_time_obj = dtime.fromisoformat(appointment_time)

            user = get_or_create_user(db, phone_number, name)

            slot = book_slot(db, user, appt_date_obj, appt_time_obj)

            summary = (
                f"Patient {name} called on {datetime.utcnow().date()}. "
                f"Requested appointment on {appointment_date} at {appointment_time} "
                f"for: {reason_for_visit}. "
                f"Slot {'confirmed' if slot else 'not available — needs follow-up'}."
            )
            save_conversation(db, user, summary, reason_for_visit)
            db.close()

            if slot:
                return (
                    f"Done! I've booked slot #{slot.slot_number} for {name} "
                    f"on {appointment_date} at {appointment_time}."
                )
            else:
                return (
                    f"I've saved {name}'s details but that time slot was already taken. "
                    "Please offer an alternative time."
                )

        except Exception as e:
            logger.error(f"DB error in save_patient_info: {e}")
            return "I had trouble saving the details. Please try again or note them manually."


# ─────────────────────────────────────────────
# LiveKit server wiring
# ─────────────────────────────────────────────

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
        instructions="Greet the patient warmly and ask how you can help them today."
    )


if __name__ == "__main__":
    agents.cli.run_app(server)