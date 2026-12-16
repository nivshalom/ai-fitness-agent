import os
import unittest

from fitness_agent.agent import open_agent
from fitness_agent.fixtures import telemetry_for
from fitness_agent.integrations import HttpTracking, fixture_server
from fitness_agent.sources import SourceError


class TrackingIntegrationTests(unittest.TestCase):
    def test_reads_and_validates_telemetry_over_loopback_http(self):
        with fixture_server() as port:
            tracking = HttpTracking(port)
            self.assertEqual(tracking.telemetry("demo-shift"), telemetry_for("demo-shift"))
            with self.assertRaisesRegex(SourceError, "unexpected response"):
                tracking.telemetry("demo-unknown")


@unittest.skipUnless(os.getenv("FITNESS_TEST_BROWSER") == "1", "Enable with FITNESS_TEST_BROWSER=1.")
class BrowserWorkflowTests(unittest.TestCase):
    def test_browser_and_http_match_direct_sources_including_empty_checkins(self):
        with open_agent("integrations") as live, open_agent() as local:
            for profile in ("demo-shift", "demo-fresh"):
                with self.subTest(profile=profile):
                    expected = local.run(profile)
                    actual = live.run(profile)
                    self.assertEqual(actual.context, expected.context)
                    self.assertEqual(actual.draft, expected.draft)
                    self.assertEqual(actual.sources, "integrations")


if __name__ == "__main__":
    unittest.main()
