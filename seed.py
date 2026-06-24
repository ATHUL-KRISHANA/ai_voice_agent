# seed_slots.py
from datetime import date, time, timedelta
from mykare_agent.db.session import SessionLocal
from mykare_agent.db.models import Slot

# Slot times: 9 AM to 5 PM, every 10 minutes = 48 slots, we'll do 50
SLOT_TIMES = []
from datetime import datetime
start = datetime.strptime("09:00", "%H:%M")
for i in range(50):
    t = (start + timedelta(minutes=i * 10)).time()
    SLOT_TIMES.append(t)

def seed_slots(days_ahead: int = 30):
    db = SessionLocal()
    today = date.today()

    for day_offset in range(days_ahead):
        slot_date = today + timedelta(days=day_offset)

        # Skip if already seeded for this date
        existing = db.query(Slot).filter(Slot.date == slot_date).first()
        if existing:
            continue

        for i, slot_time in enumerate(SLOT_TIMES):
            slot = Slot(
                date=slot_date,
                time=slot_time,
                slot_number=i + 1,
                is_booked=False,
            )
            db.add(slot)

        db.commit()
        print(f"Seeded {len(SLOT_TIMES)} slots for {slot_date}")

    db.close()
    print("Done!")

if __name__ == "__main__":
    seed_slots(days_ahead=2)