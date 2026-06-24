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
from datetime import date, datetime, time as dtime

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

load_dotenv()


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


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
    recent = db.query(ConversationHistory).filter(
        ConversationHistory.user_id == user.user_id,
        ConversationHistory.timestamp >= utcnow().replace(second=0, microsecond=0)
    ).first()
    if not recent:
        conv = ConversationHistory(
            user_id=user.user_id,
            phno=user.phno,
            conversation_summary=summary,
            disease_or_event=intent,
            timestamp=utcnow(),
        )
        db.add(conv)
        db.commit()


# ─────────────────────────────────────────────
# Session state
# ─────────────────────────────────────────────

class SessionData:
    def __init__(self):
        self.user_id: str | None = None
        self.phno: str | None = None
        self.name: str | None = None
        self.conversation_intent: str = "general enquiry"


# ─────────────────────────────────────────────
# Assistant
# ─────────────────────────────────────────────

class Assistant(Agent):
    def __init__(self, session_data: SessionData) -> None:
        self._data = session_data

        today = date.today()
        tomorrow = today + timedelta(days=1)

        super().__init__(
            instructions=f"""You are a friendly voice AI receptionist for a medical clinic.
Today's date is {today.isoformat()} ({today.strftime('%A, %B %d, %Y')}).

Your job is to help patients with appointments. Follow this flow strictly:

STEP 1 — Ask the patient for their phone number and name then call identify_user.
- check the phone number is correct  - check_phone_number
  - If they are a returning patient, greet them by name and ask how you can help.
  - If they are a new patient, simply ask how you can help. Do NOT ask for their name yet.

STEP 2 — Based on what they want, call the right tool:
  - View available slots       → fetch_slots
  - Book an appointment        → book_appointment (name will be collected here if not known, ask reason for visit)
  - View past appointments     → retrieve_appointments
  - Cancel an appointment      → cancel_appointment
  - Change an appointment      → modify_appointment
  - End the call               → end_conversation

Rules:
- Never skip identify_user. Every action needs a verified user first.
- Do not ask for the patient's name unless you need it to book an appointment.
- Always confirm date and time clearly before booking.
- For dates use YYYY-MM-DD format internally. For times use HH:MM 24-hour format (2 PM = 14:00, 9 AM = 09:00).
- If patient says "today" use {today.isoformat()}.
- If patient says "tomorrow" use {tomorrow.isoformat()}.
- Keep responses short and warm. No markdown, asterisks, or emojis.
- When the patient says goodbye or is done, call end_conversation.""",


        )
    @function_tool()
    async def check_phone_number(self,phon_number:str):
        """
        check the phone number correct with it 10 digit or not 
        """
        try: 
            if len(phon_number)==10:  
                return f"Your phone number is correct {phon_number}"
            return f"not a 10 digit phone number . Please try again."
            
        except Exception as e:
            logger.error(f"identify_user error: {e}")
            return "Could not verify the phone number. Please try again."
    


    # ── 1. IDENTIFY USER ──
    @function_tool()
    async def identify_user(self, phone_number: str,name:str) -> str:
        """
        Identify or register the patient using their phone number.
        Always call this first before any other action.

        Args:
            phone_number: Patient's 10-digit phone number
        """
        try:
            db = SessionLocal()
            user = db.query(User).filter(User.phno == phone_number).first()
            if user:
                self._data.user_id = user.user_id
                self._data.phno = phone_number
                self._data.name = user.name 
                db.close()
                name_display = user.name 
                return (
                    f"Returning patient found. Name: {name_display}. "
                    "Greet them by name if available and ask how you can help."
                )
            else:

                new_user = User(phno=phone_number,name=name)
                db.add(new_user)
                db.commit()
                db.refresh(new_user)
                self._data.user_id = new_user.user_id
                self._data.phno = phone_number
                db.close()
                return (
                    "New patient registered. "
                    "Ask how you can help them today. "
                    # "Do not ask for their name unless they want to book an appointment."
                )
        except Exception as e:
            logger.error(f"identify_user error: {e}")
            return "Could not verify the phone number. Please try again."

   
    @function_tool
    async def fetch_slots(self, requested_date: str) -> str:
        """
        Fetch available appointment slots for a given date.

        Args:
            requested_date: Date in YYYY-MM-DD format
        """
        try:
            db = SessionLocal()

            appt_date = date.fromisoformat(requested_date)

            query = (
                db.query(Slot)
                .filter(
                    Slot.date == appt_date,
                    Slot.is_booked == False
                )
            )

            # If user is checking today's slots,
            # exclude slots that have already passed
            today = date.today()
            current_time = datetime.now().time()

            if appt_date == today:
                query = query.filter(Slot.time > current_time)

            slots = query.order_by(Slot.time).all()

            db.close()

            if not slots:
                return (
                    f"No available slots on {requested_date}. "
                    f"Please suggest another date."
                )

            morning = [s for s in slots if s.time < dtime(12, 0)]
            afternoon = [s for s in slots if s.time >= dtime(12, 0)]

            def fmt(slot_list):
                return ", ".join(
                    s.time.strftime("%I:%M %p")
                    for s in slot_list
                )

            result = f"Available slots on {requested_date}: "

            if morning:
                result += f"Morning: {fmt(morning)}. "

            if afternoon:
                result += f"Afternoon: {fmt(afternoon)}. "

            result += f"Total {len(slots)} slots free."

            return result

        except Exception as e:
            logger.exception("fetch_slots error")
            return "Could not fetch slots. Please try again."

    # ── 3. BOOK APPOINTMENT ──
    @function_tool()
    async def book_appointment(
        self,
        name: str,
        appointment_date: str,
        appointment_time: str,
        reason_for_visit: str,
    ) -> str:
        """
        Book an appointment slot for the identified patient.
        identify_user must be called before this.
        If the patient's name is not yet known, ask for it before calling this tool.

        Args:
            name: Patient's full name
            appointment_date: Date in YYYY-MM-DD format
            appointment_time: Time in HH:MM 24-hour format (e.g. 14:00 for 2 PM)
            reason_for_visit: Chief complaint or reason for the visit
        """
        if not self._data.user_id:
            return "Patient not identified yet. Please call identify_user first."

        try:
            db = SessionLocal()

            user = db.query(User).filter(User.user_id == self._data.user_id).first()
            if not user:
                db.close()
                return "Could not find patient record. Please call identify_user again."

            if name and not user.name:
                user.name = name
                db.commit()
                self._data.name = name

            appt_date_obj = date.fromisoformat(appointment_date)
            appt_time_obj = dtime.fromisoformat(appointment_time)
            if not reason_for_visit or not reason_for_visit.strip():
                    return (
                        "Before booking the appointment, "
                        "please tell me the reason for your visit."
                    )

            # Prevent double booking on same date
            existing = (
                db.query(Slot)
                .filter(
                    Slot.booked_by == user.user_id,
                    Slot.date == appt_date_obj,
                    Slot.is_booked == True,
                )
                .first()
            )
            if existing:
                db.close()
                return (
                    f"{name} already has an appointment on {appointment_date} "
                    f"at {existing.time.strftime('%I:%M %p')}. "
                    "Would they like to modify or cancel it instead?"
                )

            # Find exact slot
            slot = (
                db.query(Slot)
                .filter(
                    Slot.date == appt_date_obj,
                    Slot.time == appt_time_obj,
                    Slot.is_booked == False,
                )
                .first()
            )

            if not slot:
                # Suggest nearest available
                nearest = (
                    db.query(Slot)
                    .filter(Slot.date == appt_date_obj, Slot.is_booked == False)
                    .order_by(Slot.time)
                    .first()
                )
                db.close()
                if nearest:
                    return (
                        f"The slot at {appointment_time} is not available. "
                        f"Nearest available slot is at {nearest.time.strftime('%I:%M %p')}. "
                        "Shall I book that instead?"
                    )
                return f"No slots available on {appointment_date}. Please try another date."

            slot.is_booked = True
            slot.booked_by = user.user_id
            slot.booked_at = utcnow()
            db.commit()

            summary = (
                f"Patient {name} booked appointment on {appointment_date} "
                f"at {appointment_time} for: {reason_for_visit}."
            )
            save_conversation(db, user, summary, reason_for_visit)

            slot_number = slot.slot_number
            db.close()

            self._data.conversation_intent = reason_for_visit
            return (
                f"Appointment confirmed for {name} on {appointment_date} "
                f"at {dtime.fromisoformat(appointment_time).strftime('%I:%M %p')}. "
                f"Reason: {reason_for_visit}. Slot number {slot_number}."
            )

        except Exception as e:
            logger.error(f"book_appointment error: {e}")
            return "Could not book the appointment. Please try again."

    # ── 4. RETRIEVE APPOINTMENTS ──
    @function_tool()
    async def retrieve_appointments(self) -> str:
        """
        Retrieve all upcoming appointments for the identified patient.
        identify_user must be called before this.
        """
        if not self._data.user_id:
            return "Patient not identified yet. Please call identify_user first."

        try:
            db = SessionLocal()
            today = date.today()
            slots = (
                db.query(Slot)
                .filter(
                    Slot.booked_by == self._data.user_id,
                    Slot.is_booked == True,
                    Slot.date >= today,
                )
                .order_by(Slot.date, Slot.time)
                .all()
            )
            db.close()

            if not slots:
                return "No upcoming appointments found for this patient."

            result = f"Upcoming appointments for {self._data.name or 'the patient'}: "
            for s in slots:
                result += f"{s.date.strftime('%B %d')} at {s.time.strftime('%I:%M %p')}. "
            return result.strip()

        except Exception as e:
            logger.error(f"retrieve_appointments error: {e}")
            return "Could not retrieve appointments. Please try again."

    # ── 5. CANCEL APPOINTMENT ──
    @function_tool()
    async def cancel_appointment(self, appointment_date: str) -> str:
        """
        Cancel the patient's appointment on a specific date.
        identify_user must be called before this.

        Args:
            appointment_date: Date of the appointment to cancel in YYYY-MM-DD format
        """
        if not self._data.user_id:
            return "Patient not identified yet. Please call identify_user first."

        try:
            db = SessionLocal()
            user = db.query(User).filter(User.user_id == self._data.user_id).first()
            appt_date_obj = date.fromisoformat(appointment_date)

            slot = (
                db.query(Slot)
                .filter(
                    Slot.booked_by == self._data.user_id,
                    Slot.date == appt_date_obj,
                    Slot.is_booked == True,
                )
                .first()
            )

            if not slot:
                db.close()
                return f"No appointment found on {appointment_date} for this patient."

            slot_time = slot.time.strftime("%I:%M %p")
            slot.is_booked = False
            slot.booked_by = None
            slot.booked_at = None
            db.commit()

            save_conversation(
                db, user,
                f"Patient cancelled appointment on {appointment_date} at {slot_time}.",
                "cancellation",
            )
            db.close()

            return (
                f"Appointment on {appointment_date} at {slot_time} cancelled successfully. "
                "Is there anything else I can help with?"
            )

        except Exception as e:
            logger.error(f"cancel_appointment error: {e}")
            return "Could not cancel the appointment. Please try again."

    # ── 6. MODIFY APPOINTMENT ──
    @function_tool()
    async def modify_appointment(
        self,
        current_date: str,
        new_date: str,
        new_time: str,
    ) -> str:
        """
        Reschedule an existing appointment to a new date and time.
        identify_user must be called before this.

        Args:
            current_date: Current appointment date in YYYY-MM-DD format
            new_date: New appointment date in YYYY-MM-DD format
            new_time: New appointment time in HH:MM 24-hour format
        """
        if not self._data.user_id:
            return "Patient not identified yet. Please call identify_user first."

        try:
            db = SessionLocal()
            user = db.query(User).filter(User.user_id == self._data.user_id).first()

            old_slot = (
                db.query(Slot)
                .filter(
                    Slot.booked_by == self._data.user_id,
                    Slot.date == date.fromisoformat(current_date),
                    Slot.is_booked == True,
                )
                .first()
            )

            if not old_slot:
                db.close()
                return f"No appointment found on {current_date} to modify."

            new_slot = (
                db.query(Slot)
                .filter(
                    Slot.date == date.fromisoformat(new_date),
                    Slot.time == dtime.fromisoformat(new_time),
                    Slot.is_booked == False,
                )
                .first()
            )

            if not new_slot:
                db.close()
                return (
                    f"The slot on {new_date} at {new_time} is not available. "
                    "Please ask for another time."
                )

            # Release old, book new atomically
            old_slot.is_booked = False
            old_slot.booked_by = None
            old_slot.booked_at = None

            new_slot.is_booked = True
            new_slot.booked_by = self._data.user_id
            new_slot.booked_at = utcnow()
            db.commit()

            save_conversation(
                db, user,
                f"Patient rescheduled from {current_date} to {new_date} at {new_time}.",
                "reschedule",
            )
            db.close()

            return (
                f"Appointment rescheduled to {new_date} at "
                f"{dtime.fromisoformat(new_time).strftime('%I:%M %p')}. "
                "Is there anything else I can help with?"
            )

        except Exception as e:
            logger.error(f"modify_appointment error: {e}")
            return "Could not modify the appointment. Please try again."

    # ── 7. END CONVERSATION ──
    @function_tool()
    async def end_conversation(self) -> str:
        """
        End the conversation gracefully.
        Call this when the patient says goodbye or there is nothing more to help with.
        """
        try:
            if self._data.user_id:
                db = SessionLocal()
                user = db.query(User).filter(User.user_id == self._data.user_id).first()
                if user:
                    save_conversation(
                        db, user,
                        f"Call ended. Intent: {self._data.conversation_intent}.",
                        self._data.conversation_intent,
                    )
                db.close()
        except Exception as e:
            logger.error(f"end_conversation error: {e}")
        return "END_CALL"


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
        instructions="Greet the patient warmly, then immediately ask for their phone number to get started."
    )


if __name__ == "__main__":
    agents.cli.run_app(server)