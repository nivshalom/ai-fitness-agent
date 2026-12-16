"""Hand-authored fictional scenarios with generated daily records."""

from datetime import date, timedelta

from .models import CheckIn, Client, DailyLog, Message, Telemetry

DEMO_WEEK_END = date(2026, 6, 14)

CLIENTS = (
    Client(id="demo-shift", label="Early Shift", goal="Build a consistent walking routine around shift work.", focus="activity"),
    Client(id="demo-weekend", label="Weekend Builder", goal="Keep a consistent meal-logging habit on weekends.", focus="nutrition"),
    Client(id="demo-fresh", label="Fresh Start", goal="Build a simple baseline for activity and meal tracking.", focus="baseline"),
)
CLIENT_BY_ID = {client.id: client for client in CLIENTS}

# Each profile covers Monday–Sunday for two adjacent weeks. None represents a missing log.
_STEPS = {
    "demo-shift": (4800, 5200, 4100, 5900, 5200, 6300, 5800, 6400, 7100, None, 6200, 7800, 8400, 6700),
    "demo-weekend": (6500, 5900, 6500, None, 7200, 4900, 8100, 6300, 5500, 6400, 6200, 6900, 7900, 8100),
    "demo-fresh": (None,) * 11 + (3200, 0, None),
}
_MISSED_MEALS = {
    "demo-shift": {1, 8, 12},
    "demo-weekend": {5, 6, 12, 13},
    "demo-fresh": set(range(13)),
}
_WEIGHTS = {
    "demo-shift": {0: 78.1, 6: 77.9, 7: 78.0, 13: 77.7},
    "demo-weekend": {0: 69.8, 6: 70.0, 7: 69.9, 11: 70.1},
    "demo-fresh": {12: 82.0},
}
_UPDATES = {
    "demo-shift": (
        "A short walk after my early shift felt easier than an evening walk.",
        "My late shifts made Wednesday and Thursday less predictable.",
    ),
    "demo-weekend": (
        "Packing lunch on weekdays made tracking feel more automatic.",
        "I rarely opened the meal log on Saturday or Sunday.",
    ),
    "demo-fresh": (
        "I tried a short walk at lunch.",
        "I am still figuring out when to record meals.",
    ),
}


def _day(offset: int) -> date:
    return DEMO_WEEK_END + timedelta(days=offset)


def messages_for(client_id: str) -> tuple[Message, ...]:
    highlight, barrier = _UPDATES[client_id]
    return (
        Message(day=_day(-10), speaker="coach", text="What is one routine you want to practice this week?"),
        Message(day=_day(-4), speaker="participant", text=highlight),
        Message(day=_day(-2), speaker="participant", text=barrier),
    )


def checkins_for(client_id: str) -> tuple[CheckIn, ...]:
    highlight, barrier = _UPDATES[client_id]
    if client_id == "demo-fresh":
        return ()
    return (
        CheckIn(day=_day(-7), highlight="I tried keeping a daily log.", barrier="The routine is still new."),
        CheckIn(day=_day(-1), highlight=highlight, barrier=barrier),
    )


def telemetry_for(client_id: str) -> Telemetry:
    baseline = {"demo-shift": 1920, "demo-weekend": 2080, "demo-fresh": 1830}[client_id]
    rows = []
    for index, steps in enumerate(_STEPS[client_id]):
        meal_logged = index not in _MISSED_MEALS[client_id]
        rows.append(DailyLog(
            day=_day(index - 13),
            calories=baseline + (index % 4) * 40 if meal_logged else None,
            protein_g=101 + (index % 5) * 6 if meal_logged else None,
            steps=steps,
            weight_kg=_WEIGHTS[client_id].get(index),
        ))
    return Telemetry(client_id=client_id, days=tuple(rows))
