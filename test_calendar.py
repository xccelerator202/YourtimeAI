from calendar_service import create_event


event = create_event(
    title="Test YourtimeAI",
    date="2026-09-05",
    start_time="20:00",
    duration_minutes=60
)

print("Event berhasil dibuat!")
print(event.get("htmlLink"))