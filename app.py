from dotenv import load_dotenv
load_dotenv()

import asyncio
import os
import uuid
import nest_asyncio
import streamlit as st
from google.genai import types

from agent import get_runner, initialize_session_for_app, search_green_venues

# Fix asyncio loop for Streamlit
nest_asyncio.apply()

st.set_page_config(page_title="GreenEvent AI", page_icon="🌱", layout="wide")

# --- Session State Initialization (Per-Visitor Isolation) ---
if "user_id" not in st.session_state:
    st.session_state.user_id = str(uuid.uuid4())

if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())

if "messages" not in st.session_state:
    st.session_state.messages = []

if "venue_options" not in st.session_state:
    st.session_state.venue_options = []

if "queued_prompt" not in st.session_state:
    st.session_state.queued_prompt = None

if "agent_initialized" not in st.session_state:
    asyncio.run(initialize_session_for_app(st.session_state.session_id, st.session_state.user_id))
    st.session_state.agent_initialized = True
    st.session_state.messages.append({
        "role": "assistant",
        "content": "Hello! I am your Sustainable Event Orchestrator. Tell me about your upcoming event, or pick an example below."
    })


def reset_session():
    """Starts a fresh conversation with a new visitor session ID."""
    st.session_state.session_id = str(uuid.uuid4())
    st.session_state.messages = []
    st.session_state.venue_options = []
    st.session_state.queued_prompt = None
    st.session_state.pop("pending_confirmation", None)
    st.session_state.pop("approval_status", None)
    asyncio.run(initialize_session_for_app(st.session_state.session_id, st.session_state.user_id))
    st.session_state.agent_initialized = True
    st.session_state.messages.append({
        "role": "assistant",
        "content": "Hello! I am your Sustainable Event Orchestrator. Tell me about your upcoming event, or pick an example below."
    })


def _agent_step_label(author: str | None, tool_name: str | None = None) -> str:
    """Maps ADK agent or tool names to user-friendly progress labels."""
    tool_labels = {
        "ScoutingTeam": "Running VenueScout + TransportAgent in parallel...",
        "VenueScout": "Running VenueScout...",
        "TransportAgent": "Running TransportAgent...",
        "check_company_policy": "Running Company policy check...",
        "AuditorAgent": "Running AuditorAgent...",
        "confirm_venue_selection": "Requesting human approval...",
        "adk_request_confirmation": "Waiting for human approval...",
    }
    if tool_name and tool_name in tool_labels:
        return tool_labels[tool_name]
    if author in tool_labels:
        return tool_labels[author]
    if author:
        return f"Running {author}..."
    return "Running GreenEventOrchestrator..."


# --- Sidebar ---
with st.sidebar:
    st.header("How it works")
    st.markdown(
        """
1. **Orchestrator** receives your event details.
2. **VenueScout + TransportAgent** run in parallel to gather simulated venue and travel emissions.
3. **Company policy check** verifies the 100% vegan catering rule.
4. **AuditorAgent** calculates total emissions and recommends the best venue.
5. **Human approval** pauses so you can Approve or Reject the booking.
        """
    )
    st.divider()
    if st.button("🔄 Start over", use_container_width=True):
        reset_session()
        st.rerun()
    st.markdown("[GitHub Repository](https://github.com/git791/GreenAI-Agent)")


# --- Header ---
st.title("🌱 GreenEvent AI Orchestrator")
st.caption("Plan lower-carbon corporate events with a multi-agent AI orchestrator and human approval.")
st.info("**Demo data:** Venue options, certifications, energy ratings, and transport emissions are simulated for this prototype.")


# --- Example Prompts ---
EXAMPLE_PROMPTS = [
    ("Workshop in Berlin", "Plan a 2-day tech workshop in Berlin for 80 attendees from Munich."),
    ("Offsite in Bengaluru", "Organize a 1-day leadership offsite in Bengaluru for 45 attendees from Mumbai."),
    ("Summit in Amsterdam", "Host a 3-day sustainability summit in Amsterdam for 120 attendees from London."),
]

if "pending_confirmation" not in st.session_state:
    st.markdown("**Try an example prompt:**")
    example_cols = st.columns(len(EXAMPLE_PROMPTS))
    for col, (label, full_prompt) in zip(example_cols, EXAMPLE_PROMPTS):
        if col.button(label, use_container_width=True):
            st.session_state.queued_prompt = full_prompt
            st.rerun()


# --- Venue Comparison Cards ---
if st.session_state.venue_options:
    st.subheader("Venue Comparison (Demo Data)")
    venue_cols = st.columns(len(st.session_state.venue_options))
    for col, venue in zip(venue_cols, st.session_state.venue_options):
        with col:
            with st.container(border=True):
                st.markdown(f"**{venue['name']}**")
                st.caption(venue.get("city", ""))
                st.metric("Base Emissions", f"{venue['base_emissions_kg']} kgCO2e")
                st.write(f"**Certification:** {venue['certification']}")
                st.write(f"**Energy Rating:** {venue['energy_rating']}/100")


# --- Display Chat History ---
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])


# --- Helper to Run Agent ---
async def run_agent(new_input=None):
    """Runs the ADK runner and streams text, progress, venue cards, and approval requests."""
    if not os.getenv("GOOGLE_API_KEY") and not os.getenv("GEMINI_API_KEY"):
        error_msg = "Missing `GOOGLE_API_KEY` in environment or `.env` file. Add your key and try again."
        st.error(error_msg)
        st.session_state.messages.append({"role": "assistant", "content": error_msg})
        return

    runner = get_runner()

    # If this is a resumption (approval), use the stored payload
    if new_input is None and "pending_confirmation" in st.session_state:
        tool_data = st.session_state.pending_confirmation
        confirmation_payload = {
            "confirmed": st.session_state.approval_status
        }
        new_input = types.Content(
            role="user",
            parts=[types.Part(
                function_response=types.FunctionResponse(
                    name=tool_data["function_name"],
                    id=tool_data["tool_id"],
                    response=confirmation_payload
                )
            )]
        )
        del st.session_state.pending_confirmation
        del st.session_state.approval_status
    elif isinstance(new_input, str):
        new_input = types.Content(role="user", parts=[types.Part(text=new_input)])

    status_box = st.status("Running GreenEventOrchestrator...", expanded=False)
    assistant_response_text = ""
    placeholder = st.empty()
    scouted_city = None

    try:
        response_stream = runner.run_async(
            user_id=st.session_state.user_id,
            session_id=st.session_state.session_id,
            new_message=new_input
        )

        async for event in response_stream:
            author = getattr(event, "author", None)
            if author:
                status_box.update(label=_agent_step_label(author), state="running")

            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.function_call:
                        call_name = part.function_call.name
                        call_args = part.function_call.args or {}
                        status_box.update(label=_agent_step_label(author, call_name), state="running")

                        if call_name == "ScoutingTeam" and isinstance(call_args, dict):
                            request_text = str(call_args.get("request", ""))
                            for city_candidate in ("Berlin", "Bengaluru", "Amsterdam", "London", "Munich", "Mumbai"):
                                if city_candidate.lower() in request_text.lower():
                                    scouted_city = city_candidate
                                    break

                        if call_name == "adk_request_confirmation":
                            if assistant_response_text:
                                st.session_state.messages.append({"role": "assistant", "content": assistant_response_text})
                            st.session_state.pending_confirmation = {
                                "function_name": call_name,
                                "tool_id": part.function_call.id,
                                "hint": call_args.get("hint", "Please approve this action."),
                            }
                            status_box.update(label="Waiting for human approval...", state="complete")
                            st.rerun()

                    if part.function_response:
                        resp_name = part.function_response.name
                        resp_data = part.function_response.response
                        if resp_name == "search_green_venues" and isinstance(resp_data, dict):
                            result = resp_data.get("result")
                            if isinstance(result, list):
                                st.session_state.venue_options = result

                    if part.text:
                        assistant_response_text += part.text
                        placeholder.markdown(assistant_response_text + "▌")

        if not st.session_state.venue_options and "EcoHub Loft" in assistant_response_text:
            st.session_state.venue_options = search_green_venues(scouted_city or "Bengaluru")

        status_box.update(label="Completed", state="complete")
    except Exception as exc:
        status_box.update(label="Agent run failed", state="error")
        error_msg = f"Could not complete the agent run: {exc}"
        st.error(error_msg)
        st.session_state.messages.append({"role": "assistant", "content": error_msg})
        return

    placeholder.markdown(assistant_response_text)
    if assistant_response_text:
        st.session_state.messages.append({"role": "assistant", "content": assistant_response_text})


# --- Handle Pending Approval ---
if "pending_confirmation" in st.session_state:
    with st.chat_message("assistant"):
        st.warning(f"✋ Approval Required: {st.session_state.pending_confirmation['hint']}")
        col1, col2 = st.columns(2)
        if col1.button("✅ Approve", use_container_width=True):
            st.session_state.approval_status = True
            asyncio.run(run_agent())
            st.rerun()
        if col2.button("❌ Reject", use_container_width=True):
            st.session_state.approval_status = False
            asyncio.run(run_agent())
            st.rerun()

# --- Handle Queued Example Prompt or Chat Input ---
elif st.session_state.queued_prompt:
    prompt = st.session_state.queued_prompt
    st.session_state.queued_prompt = None
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        asyncio.run(run_agent(prompt))
    st.rerun()

elif prompt := st.chat_input("Plan a 2-day workshop in Berlin for 80 attendees from Munich..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        asyncio.run(run_agent(prompt))
    st.rerun()
