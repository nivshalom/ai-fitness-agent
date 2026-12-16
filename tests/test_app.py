import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


class DashboardTests(unittest.TestCase):
    def test_weekly_review_displays_evidence_and_accepts_session_edits(self):
        app = AppTest.from_file(str(APP), default_timeout=25)
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox[0].value, "demo-shift")

        app.sidebar.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "7,100")
        self.assertIn("walk", app.text_area[2].value)
        self.assertEqual(app.tabs[1].label, "Source evidence")

        app.text_area[0].set_value("Reviewed synthetic draft.")
        app.button(key="FormSubmitter:draft-editor-Save draft edits").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["reviewed_draft"].summary, "Reviewed synthetic draft.")

        app.selectbox[0].set_value("demo-fresh").run()
        self.assertFalse(app.metric)
        app.sidebar.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "1,600")
        self.assertNotEqual(app.text_area[0].value, "Reviewed synthetic draft.")


if __name__ == "__main__":
    unittest.main()
