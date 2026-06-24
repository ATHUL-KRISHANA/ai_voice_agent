# Backend Voice Agent

## Overview

This project is a backend voice agent built using **LiveKit Agents** and **PostgreSQL**. The system enables voice-based interactions, user management, conversation tracking, and appointment booking through available time slots.

## Tech Stack

- Python
- LiveKit Agents
- PostgreSQL
- SQLAlchemy
- UV Package Manager

---

## Database Structure

The application uses PostgreSQL with the following tables:

### Users
Stores user/patient information.

### Conversation History
Stores conversations between the user and the voice agent.

### Slots
Stores available appointment slots for booking.

---

## Setup Instructions

### 1. Configure Environment Variables

Create a `.env` file in the project root and add the required configuration values.

Example:

```env
DATABASE_URL=postgresql://username:password@localhost:5432/database_name

LIVEKIT_URL=your_livekit_url
LIVEKIT_API_KEY=your_api_key
LIVEKIT_API_SECRET=your_api_secret
```

---

### 2. Populate Appointment Slots

Before running the voice agent, populate the appointment slots by running:

```bash
uv run seed.py
```

This command creates appointment slots for the next **two days** and inserts them into the `slots` table.

---

### 3. Run the Voice Agent

Start the terminal version of the voice agent using:

```bash
uv run main.py console
```

The agent will start in console mode, allowing voice-agent interactions directly from the terminal.

---

## Application Workflow

1. Start PostgreSQL.
2. Configure the `.env` file.
3. Populate appointment slots:

```bash
uv run seed.py
```

4. Start the voice agent:

```bash
uv run main.py console
```

5. Begin interacting with the voice agent.

---

## Features

- User identification and registration
- Conversation history tracking
- Appointment slot management
- Appointment booking
- Voice-based interaction using LiveKit
- PostgreSQL-backed persistent storage

---

## Database Tables

| Table Name | Description |
|------------|-------------|
| users | Stores user/patient details |
| conversation_history | Stores chat and voice conversation history |
| slots | Stores available appointment slots |

---


---

## Notes

- Ensure PostgreSQL is running before starting the application.
- Run `seed.py` whenever new appointment slots need to be generated.
- LiveKit credentials must be configured correctly in the `.env` file.
- The application stores all user interactions in the `conversation_history` table for future reference.