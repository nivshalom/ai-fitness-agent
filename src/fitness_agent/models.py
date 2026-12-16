"""Data contracts shared by the source adapters, agent, and presentation layer."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
ClientId = Annotated[str, StringConstraints(pattern=r"^demo-[a-z]+$")]
Count = Annotated[int, Field(ge=0, strict=True)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Client(Record):
    id: ClientId
    label: Text
    goal: Text
    focus: Literal["activity", "nutrition", "baseline"]


class Message(Record):
    day: date
    speaker: Literal["participant", "coach"]
    text: Text


class CheckIn(Record):
    day: date
    highlight: Text
    barrier: Text


class DailyLog(Record):
    day: date
    calories: Annotated[int, Field(gt=0, le=20_000, strict=True)] | None = None
    protein_g: Count | None = None
    steps: Count | None = None
    weight_kg: Annotated[float, Field(gt=0, le=600, strict=True)] | None = None

    @model_validator(mode="after")
    def validate_nutrition_pair(self) -> "DailyLog":
        if (self.calories is None) != (self.protein_g is None):
            raise ValueError("Calories and protein must be logged together.")
        return self


class Telemetry(Record):
    client_id: ClientId
    days: tuple[DailyLog, ...]

    @model_validator(mode="after")
    def require_unique_dates(self) -> "Telemetry":
        if len({row.day for row in self.days}) != len(self.days):
            raise ValueError("Daily telemetry must have unique dates.")
        return self


class WeeklyMetrics(Record):
    starts: date
    ends: date
    nutrition_days: Count
    activity_days: Count
    weigh_ins: Count
    avg_calories: float | None
    avg_protein_g: float | None
    avg_steps: float | None
    weight_change_kg: float | None


class WeeklyContext(Record):
    client: Client
    current: WeeklyMetrics
    previous: WeeklyMetrics
    days: tuple[DailyLog, ...]
    recent_messages: tuple[Message, ...]
    check_in: CheckIn | None


class FeedbackDraft(Record):
    """Structured, editable draft fields. Wording still requires human review."""

    summary: Text
    observation: Text
    next_action: Text
    review_note: Text


class AgentResult(Record):
    context: WeeklyContext
    draft: FeedbackDraft
    sources: Literal["local", "integrations"]
    feedback: Literal["demo", "openai"]
    stages: tuple[str, ...]
