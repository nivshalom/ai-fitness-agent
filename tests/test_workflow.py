import json
import os
import subprocess
import sys
import unittest
from datetime import timedelta
from unittest.mock import Mock, patch

from pydantic import ValidationError

from fitness_agent.agent import AgentError, open_agent
from fitness_agent.aggregate import aggregate
from fitness_agent.feedback import FeedbackError, OpenAIFeedback, prompt_context
from fitness_agent.fixtures import CLIENT_BY_ID, DEMO_WEEK_END, checkins_for, messages_for, telemetry_for
from fitness_agent.models import DailyLog, Telemetry
from fitness_agent.sources import SourceError


class AggregationTests(unittest.TestCase):
    def test_adjacent_weeks_and_coverage(self):
        client = CLIENT_BY_ID["demo-shift"]
        rows = telemetry_for(client.id).days
        telemetry = Telemetry(client_id=client.id, days=tuple(reversed(rows)))
        context = aggregate(client, DEMO_WEEK_END, messages_for(client.id), checkins_for(client.id), telemetry)

        self.assertEqual(context.current.starts, DEMO_WEEK_END - timedelta(days=6))
        self.assertEqual(context.previous.ends, DEMO_WEEK_END - timedelta(days=7))
        self.assertEqual(context.current.activity_days, 6)
        self.assertEqual(context.current.nutrition_days, 5)
        self.assertEqual(context.current.avg_steps, 7100)
        self.assertEqual(context.previous.avg_steps, 5328.6)
        self.assertEqual(context.current.weight_change_kg, -0.3)
        self.assertEqual(context.check_in.day, DEMO_WEEK_END - timedelta(days=1))
        self.assertEqual(context.days, rows)

    def test_sparse_data_preserves_zero_and_missing_values(self):
        with open_agent() as agent:
            result = agent.run("demo-fresh")
        self.assertIsNone(result.context.check_in)
        self.assertEqual(result.context.current.activity_days, 2)
        self.assertEqual(result.context.current.avg_steps, 1600)
        self.assertIsNone(result.context.previous.avg_steps)
        self.assertIsNone(result.context.current.weight_change_kg)
        self.assertIn("missing", result.draft.review_note.lower())

    def test_duplicate_dates_and_incomplete_nutrition_are_rejected(self):
        day = DailyLog(day=DEMO_WEEK_END, steps=0)
        with self.assertRaises(ValidationError):
            Telemetry(client_id="demo-shift", days=(day, day))
        with self.assertRaises(ValidationError):
            DailyLog(day=DEMO_WEEK_END, calories=1900)

    def test_context_excludes_future_and_older_records(self):
        client = CLIENT_BY_ID["demo-shift"]
        message = messages_for(client.id)[0]
        before, after = DEMO_WEEK_END - timedelta(days=14), DEMO_WEEK_END + timedelta(days=1)
        messages = (message.model_copy(update={"day": before}), message.model_copy(update={"day": after}))
        checkin = checkins_for(client.id)[0]
        checkins = (checkin, checkin.model_copy(update={"day": after}))
        logs = Telemetry(client_id=client.id, days=(DailyLog(day=after, steps=8000),))
        context = aggregate(client, DEMO_WEEK_END, messages, checkins, logs)
        self.assertEqual(context.recent_messages, ())
        self.assertIsNone(context.check_in)
        self.assertEqual(context.days, ())
        self.assertIsNone(context.current.avg_steps)

    def test_cross_profile_payload_is_rejected(self):
        client = CLIENT_BY_ID["demo-shift"]
        with self.assertRaisesRegex(SourceError, "wrong demo profile"):
            aggregate(client, DEMO_WEEK_END, (), (), telemetry_for("demo-fresh"))


class AgentTests(unittest.TestCase):
    def test_local_mode_runs_full_workflow_and_varies_drafts(self):
        with open_agent() as agent:
            results = [agent.run(profile) for profile in CLIENT_BY_ID]
            self.assertEqual(results[0], agent.run("demo-shift"))
        self.assertEqual(len({result.draft.next_action for result in results}), 3)
        self.assertTrue(all(len(result.stages) == 5 for result in results))

    def test_source_failure_stops_the_agent_with_a_stage(self):
        with open_agent() as agent:
            with patch.object(agent.sources.checkins, "checkins", side_effect=SourceError("Portal unavailable.")):
                with self.assertLogs("fitness_agent.agent", level="WARNING") as captured:
                    with self.assertRaises(AgentError) as failure:
                        agent.run("demo-shift")
        self.assertEqual(failure.exception.stage, "Collect check-ins")
        self.assertNotIn("Portal unavailable", captured.output[0])

    def test_prompt_uses_summaries_and_omits_profile_identifier(self):
        with open_agent() as agent:
            context = agent.run("demo-shift").context
        raw = prompt_context(context)
        payload = json.loads(raw)
        self.assertNotIn(context.client.id, raw)
        self.assertNotIn(context.client.label, raw)
        self.assertEqual(payload["current_week"]["nutrition_days"], 5)
        self.assertTrue(payload["recent_messages"])
        self.assertNotIn("days", payload)

    def test_cli_batch_produces_machine_readable_reports(self):
        run = subprocess.run(
            [sys.executable, "-B", "-m", "fitness_agent", "--all", "--verbose"],
            capture_output=True, text=True, check=True, timeout=15,
        )
        payload = json.loads(run.stdout)
        self.assertEqual(len(payload["reports"]), 3)
        self.assertEqual(payload["errors"], [])
        self.assertIn("status=complete", run.stderr)

    @patch.dict(os.environ, {"OPENAI_API_KEY": ""})
    def test_provider_requires_credentials_only_when_selected(self):
        with self.assertLogs("fitness_agent.agent", level="WARNING"):
            with open_agent(feedback_mode="openai") as agent, self.assertRaisesRegex(AgentError, "OPENAI_API_KEY"):
                agent.run("demo-shift")


@unittest.skipUnless(os.getenv("FITNESS_TEST_OPENAI") == "1", "Enable with FITNESS_TEST_OPENAI=1.")
class ProviderContractTests(unittest.TestCase):
    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-key", "OPENAI_MODEL": "fixture-model"})
    @patch("openai.OpenAI")
    def test_provider_uses_structured_output_and_handles_incomplete_results(self, openai):
        with open_agent() as agent:
            report = agent.run("demo-shift")
        sdk = openai.return_value.__enter__.return_value
        sdk.responses.parse.return_value = Mock(status="completed", output_parsed=report.draft)
        provider = OpenAIFeedback()
        self.assertEqual(provider.draft(report.context), report.draft)
        options = sdk.responses.parse.call_args.kwargs
        self.assertFalse(options["store"])
        self.assertEqual(options["model"], "fixture-model")
        self.assertIs(options["text_format"], type(report.draft))
        self.assertNotIn(report.context.client.id, options["input"])

        sdk.responses.parse.return_value = Mock(status="incomplete", output_parsed=None)
        with self.assertRaises(FeedbackError):
            provider.draft(report.context)


if __name__ == "__main__":
    unittest.main()
