"""Streamlit dashboard for the synthetic weekly check-in review."""

import streamlit as st
from pydantic import ValidationError

from fitness_agent.agent import AgentError, open_agent
from fitness_agent.fixtures import CLIENT_BY_ID, DEMO_WEEK_END
from fitness_agent.models import AgentResult, FeedbackDraft, WeeklyMetrics

st.set_page_config(page_title="AI Fitness Agent", page_icon="📋", layout="wide")


def _average(value: float | None, suffix: str = "") -> str:
    return f"{value:,.0f}{suffix}" if value is not None else "—"


def _delta(current: float | None, previous: float | None) -> str | None:
    if current is None or previous is None:
        return None
    return f"{current - previous:+,.0f} vs prior week"


def show_metrics(current: WeeklyMetrics, previous: WeeklyMetrics) -> None:
    steps, nutrition, protein, progress = st.columns(4)
    steps.metric(
        "Average daily steps", _average(current.avg_steps),
        _delta(current.avg_steps, previous.avg_steps) if min(current.activity_days, previous.activity_days) >= 5 else None,
        delta_color="off", help=f"{current.activity_days}/7 days logged this week.",
    )
    nutrition.metric("Meal logging", f"{current.nutrition_days} / 7 days")
    protein.metric("Average protein", _average(current.avg_protein_g, " g"), help="Average across logged days.")
    change = current.weight_change_kg
    progress.metric(
        "Logged weight change", f"{change:+.1f} kg" if change is not None else "—",
        help=f"First to last measurement in the week. {current.weigh_ins} measurement(s) recorded.",
    )


def show_result(result: AgentResult, run_number: int) -> None:
    context = result.context
    show_metrics(context.current, context.previous)
    st.caption("Averages use logged days. An em dash indicates insufficient data.")
    draft, evidence, workflow = st.tabs(["Feedback draft", "Source evidence", "Workflow"])

    with draft:
        st.subheader("Review feedback")
        st.caption("Save edits for this session, then download a copy.")
        with st.form("draft-editor"):
            edits = {}
            for field, label in (
                ("summary", "Summary"), ("observation", "Observation"),
                ("next_action", "Next action"), ("review_note", "Reviewer note"),
            ):
                edits[field] = st.text_area(
                    label, value=getattr(result.draft, field), key=f"{run_number}-{field}", max_chars=600,
                )
            if st.form_submit_button("Save draft edits"):
                try:
                    st.session_state["reviewed_draft"] = FeedbackDraft.model_validate(edits)
                    st.success("Draft edits saved for this session.")
                except ValidationError:
                    st.error("Complete all four fields before saving.")

        reviewed = st.session_state.get("reviewed_draft", result.draft)
        st.download_button(
            "Download draft JSON", reviewed.model_dump_json(indent=2),
            file_name=f"{context.client.id}-draft.json", mime="application/json",
        )

    with evidence:
        st.subheader("Activity and nutrition")
        rows = [
            {"Date": row.day, "Steps": row.steps, "Calories": row.calories, "Protein (g)": row.protein_g,
             "Weight (kg)": row.weight_kg}
            for row in context.days
        ]
        if rows:
            st.line_chart(rows, x="Date", y="Steps", height=220)
            st.dataframe(rows, hide_index=True)

        st.subheader("Questionnaire")
        if context.check_in:
            st.caption(context.check_in.day.isoformat())
            st.markdown("**Highlight**")
            st.text(context.check_in.highlight)
            st.markdown("**Barrier**")
            st.text(context.check_in.barrier)
        else:
            st.info("No check-in was submitted for this week.")

        st.subheader("Recent messages")
        for message in context.recent_messages:
            with st.chat_message("user" if message.speaker == "participant" else "assistant"):
                st.caption(f"{message.speaker.title()} · {message.day.isoformat()}")
                st.text(message.text)

    with workflow:
        st.subheader("Completed stages")
        for stage in result.stages:
            st.write(f"✓ {stage}")
        if result.sources == "integrations":
            st.caption("Messages: in-process fixture · Check-ins: Playwright portal · Telemetry: loopback HTTP API")
        else:
            st.caption("Messages, check-ins, and telemetry: in-process fixtures")
        st.caption("Draft engine: OpenAI Responses API" if result.feedback == "openai" else "Draft engine: deterministic demo")


def main() -> None:
    st.title("AI Fitness Agent")
    st.write("Weekly coaching review")
    st.caption("Synthetic demo workspace")
    with st.sidebar:
        st.header("Configure a run")
        client_id = st.selectbox(
            "Demo profile", tuple(CLIENT_BY_ID), format_func=lambda key: CLIENT_BY_ID[key].label,
        )
        source_mode = st.radio(
            "Sources", ("local", "integrations"),
            format_func={"local": "Local fixtures", "integrations": "Browser + local HTTP"}.get,
        )
        feedback_mode = st.radio(
            "Feedback engine", ("demo", "openai"),
            format_func={"demo": "Deterministic demo", "openai": "OpenAI API"}.get,
        )
        if source_mode == "integrations":
            st.caption("Requires the Playwright Chromium install described in the README.")
        if feedback_mode == "openai":
            st.info("Running this mode sends synthetic context to OpenAI and can incur API charges.")

        run = st.button("Run weekly review", type="primary")

    st.header(CLIENT_BY_ID[client_id].label)
    st.write(CLIENT_BY_ID[client_id].goal)
    st.caption(f"Demo week ending {DEMO_WEEK_END:%B %d, %Y}")

    settings = (client_id, source_mode, feedback_mode)
    if run:
        previous_run = st.session_state.get("run_number", 0)
        for field in FeedbackDraft.model_fields:
            st.session_state.pop(f"{previous_run}-{field}", None)
        st.session_state.pop("agent_result", None)
        st.session_state.pop("reviewed_draft", None)
        st.session_state.pop("agent_error", None)
        st.session_state["run_settings"] = settings
        try:
            with st.spinner("Collecting evidence and drafting feedback…"):
                with open_agent(source_mode, feedback_mode) as agent:
                    st.session_state["agent_result"] = agent.run(client_id)
            st.session_state["run_number"] = previous_run + 1
        except AgentError as error:
            st.session_state["agent_error"] = str(error)

    if st.session_state.get("run_settings") == settings:
        if error := st.session_state.get("agent_error"):
            st.error(error)
            return
        if result := st.session_state.get("agent_result"):
            show_result(result, st.session_state["run_number"])
            return
    st.info("Run the weekly review to see the draft, source evidence, and completed stages.")


main()
