# # model.py
# from sqlalchemy import Column, String, Integer, Boolean, DateTime, Text, ForeignKey, Date, Time
# from sqlalchemy.orm import declarative_base, relationship
# from datetime import datetime
# import uuid
# from mykare_agent.db.base import Base


# class User(Base):
#     """Table 1: Master user details"""
#     __tablename__ = "users"

#     user_id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
#     name = Column(String(100), nullable=True)
#     phno = Column(String(20), unique=True, nullable=False)
#     created_at = Column(DateTime, default=datetime.utcnow)

#     # Relationships
#     conversations = relationship("ConversationHistory", back_populates="user")
#     appointments = relationship("Slot", back_populates="booked_by_user")


# class ConversationHistory(Base):
#     """Table 2: User conversation history and summaries"""
#     __tablename__ = "conversation_history"

#     id = Column(Integer, primary_key=True, autoincrement=True)
#     user_id = Column(String, ForeignKey("users.user_id"), nullable=False)
#     phno = Column(String(20), ForeignKey("users.phno"), nullable=False)
#     conversation_summary = Column(Text, nullable=True)
#     disease_or_event = Column(String(255), nullable=True)
#     # medicine_feedback = Column(Text, nullable=True)
#     timestamp = Column(DateTime, default=datetime.utcnow)

#     # Relationship
#     user = relationship("User", back_populates="conversations")


# class Slot(Base):
#     """Table 3: Daily slot list — 50 slots per day"""
#     __tablename__ = "slots"

#     id = Column(Integer, primary_key=True, autoincrement=True)
#     date = Column(Date, nullable=False)
#     time = Column(Time, nullable=False)
#     slot_number = Column(Integer, nullable=False)        # 1 to 50
#     is_booked = Column(Boolean, default=False)
#     booked_by = Column(String, ForeignKey("users.user_id"), nullable=True)
#     booked_at = Column(DateTime, nullable=True)

#     # Relationship
#     booked_by_user = relationship("User", back_populates="appointments")

# model.py
from sqlalchemy import Column, String, Integer, Boolean, DateTime, Text, ForeignKey, Date, Time
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid
from mykare_agent.db.base import Base


class User(Base):
    """Table 1: Master user details"""
    __tablename__ = "users"

    user_id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(100), nullable=True)
    phno = Column(String(20), unique=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    conversations = relationship(
        "ConversationHistory",
        foreign_keys="[ConversationHistory.user_id]",
        back_populates="user"
    )
    appointments = relationship("Slot", back_populates="booked_by_user")


class ConversationHistory(Base):
    """Table 2: User conversation history and summaries"""
    __tablename__ = "conversation_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, ForeignKey("users.user_id"), nullable=False)
    phno = Column(String(20), ForeignKey("users.phno"), nullable=False)
    conversation_summary = Column(Text, nullable=True)
    disease_or_event = Column(String(255), nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)

    # Relationship — use user_id as the join key
    user = relationship(
        "User",
        foreign_keys=[user_id],
        back_populates="conversations"
    )


class Slot(Base):
    """Table 3: Daily slot list — 50 slots per day"""
    __tablename__ = "slots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(Date, nullable=False)
    time = Column(Time, nullable=False)
    slot_number = Column(Integer, nullable=False)        # 1 to 50
    is_booked = Column(Boolean, default=False)
    booked_by = Column(String, ForeignKey("users.user_id"), nullable=True)
    booked_at = Column(DateTime, nullable=True)

    # Relationship
    booked_by_user = relationship("User", back_populates="appointments")