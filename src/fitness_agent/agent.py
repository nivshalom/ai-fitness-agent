"""Run the weekly collection, aggregation, and drafting workflow."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from time import perf_counter
from typing import Literal

from .aggregate import aggregate
from .feedback import DemoFeedback, FeedbackEngine, FeedbackError, OpenAIFeedback
from .fixtures import CLIENT_BY_ID, DEMO_WEEK_END
from .models import AgentResult
from .sources import FixtureSources, SourceError, Sources

logger = logging.getLogger(__name__)
SourceMode = Literal["local", "integrations"]
FeedbackMode = Literal["demo", "openai"]


class AgentError(RuntimeError):
    """A failed stage of the weekly workflow."""

    def __init__(self, stage: str, detail: str) -> None:
        self.stage = stage
        super().__init__(f"{stage} — {detail}")


class WeeklyAgent:
    def __init__(
        self, sources: Sources, engine: FeedbackEngine, source_mode: SourceMode, feedback_mode: FeedbackMode,
    ) -> None:
        self.sources = sources
        self.engine = engine
        self.source_mode = source_mode
        self.feedback_mode = feedback_mode

    def run(self, client_id: str) -> AgentResult:
        if client_id not in CLIENT_BY_ID:
            raise AgentError("Select profile", "Choose one of the bundled demo profiles.")

        stages: list[str] = []

        @contextmanager
        def stage(name: str) -> Iterator[None]:
            started = perf_counter()
            try:
                yield
            except (SourceError, FeedbackError) as error:
                logger.warning("stage=%s profile=%s status=failed", name, client_id)
                raise AgentError(name, str(error)) from None
            logger.info(
                "stage=%s profile=%s status=complete elapsed_ms=%.0f",
                name, client_id, (perf_counter() - started) * 1000,
            )
            stages.append(name)

        with stage("Collect messages"):
            messages = self.sources.messages.messages(client_id)
        with stage("Collect check-ins"):
            checkins = self.sources.checkins.checkins(client_id)
        with stage("Collect telemetry"):
            tracking = self.sources.tracking.telemetry(client_id)
        with stage("Build weekly context"):
            context = aggregate(CLIENT_BY_ID[client_id], DEMO_WEEK_END, messages, checkins, tracking)
        with stage("Draft feedback"):
            draft = self.engine.draft(context)

        return AgentResult(
            context=context, draft=draft, sources=self.source_mode, feedback=self.feedback_mode, stages=tuple(stages),
        )


@contextmanager
def open_agent(
    source_mode: SourceMode = "local", feedback_mode: FeedbackMode = "demo",
) -> Iterator[WeeklyAgent]:
    fixtures = FixtureSources()
    engine = DemoFeedback() if feedback_mode == "demo" else OpenAIFeedback()
    if source_mode == "local":
        yield WeeklyAgent(Sources(fixtures, fixtures, fixtures), engine, source_mode, feedback_mode)
        return

    from .integrations import BrowserCheckIns, HttpTracking, fixture_server

    try:
        with fixture_server() as port:
            sources = Sources(fixtures, BrowserCheckIns(port), HttpTracking(port))
            yield WeeklyAgent(sources, engine, source_mode, feedback_mode)
    except SourceError as error:
        raise AgentError("Start fixture service", str(error)) from None
