"""Join records by profile and compute summaries for adjacent seven-day windows."""

from datetime import date, timedelta
from statistics import mean

from .models import CheckIn, Client, DailyLog, Message, Telemetry, WeeklyContext, WeeklyMetrics
from .sources import SourceError


def _metrics(days: tuple[DailyLog, ...], ends: date) -> WeeklyMetrics:
    starts = ends - timedelta(days=6)
    week = [row for row in days if starts <= row.day <= ends]
    calories = [row.calories for row in week if row.calories is not None]
    protein = [row.protein_g for row in week if row.protein_g is not None]
    steps = [row.steps for row in week if row.steps is not None]
    weights = [row.weight_kg for row in week if row.weight_kg is not None]
    return WeeklyMetrics(
        starts=starts,
        ends=ends,
        nutrition_days=len(calories),
        activity_days=len(steps),
        weigh_ins=len(weights),
        avg_calories=round(mean(calories), 1) if calories else None,
        avg_protein_g=round(mean(protein), 1) if protein else None,
        avg_steps=round(mean(steps), 1) if steps else None,
        weight_change_kg=round(weights[-1] - weights[0], 2) if len(weights) >= 2 else None,
    )


def aggregate(
    client: Client,
    end: date,
    messages: tuple[Message, ...],
    checkins: tuple[CheckIn, ...],
    telemetry: Telemetry,
) -> WeeklyContext:
    if telemetry.client_id != client.id:
        raise SourceError("Tracking API returned the wrong demo profile.")

    current_start = end - timedelta(days=6)
    previous_end = current_start - timedelta(days=1)
    history_start = end - timedelta(days=13)
    days = tuple(sorted(
        (row for row in telemetry.days if history_start <= row.day <= end),
        key=lambda row: row.day,
    ))
    latest = max(
        (item for item in checkins if current_start <= item.day <= end),
        key=lambda item: item.day, default=None,
    )
    recent = sorted(
        (item for item in messages if history_start <= item.day <= end),
        key=lambda item: item.day,
    )
    return WeeklyContext(
        client=client, current=_metrics(days, end), previous=_metrics(days, previous_end),
        days=days, recent_messages=tuple(recent[-8:]), check_in=latest,
    )
