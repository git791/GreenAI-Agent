# GreenAI-Agent (GreenEvent AI Orchestrator)

> **Capstone Project for the Google AI Agents Intensive (2025)**
> **Track:** Agents for Good

**Live Demo:** [Open on Streamlit Community Cloud](https://greenai-agent-pgttexvww7m2bpeschkc6n.streamlit.app/) | **Source:** [git791/GreenAI-Agent](https://github.com/git791/GreenAI-Agent)

> **Note:** Venue and emissions data are simulated in this prototype.

GreenEvent AI is a multi-agent corporate event planner built with Google Gen AI ADK, Gemini 3.5 Flash Lite, and Streamlit. It gathers venue and travel emissions in parallel, checks internal company policy, calculates total footprint, and pauses for human approval before finalizing a booking.

![GreenEvent AI Orchestrator UI](assets/app_home.png)

## Agent Flow Overview

```mermaid
flowchart TD
    U[User] --> O[Orchestrator: GreenEventOrchestrator]
    O --> P[VenueScout + TransportAgent, in parallel]
    O --> C[Company policy check]
    P --> A[AuditorAgent]
    C --> A
    A --> H[Human approval: Approve or Reject]
```

## Example Prompt and Expected Output

**Prompt:**
```text
Plan a 2-day tech workshop in Berlin for 80 attendees from Munich.
```

**Expected Output:**
- **Progress indicator:** Shows `GreenEventOrchestrator`, `VenueScout + TransportAgent` running in parallel, `Company policy check`, and `AuditorAgent`.
- **Venue comparison cards:** Displays `EcoHub Loft` (LEED Gold, 95/100, 120 kgCO2e), `GreenSpire Hotel` (Green Key, 88/100, 200 kgCO2e), and `Industrial Space` (None, 40/100, 550 kgCO2e).
- **Recommendation & policy note:** Summarizes total emissions (venue + simulated rail/coach travel for 80 attendees), notes the mandatory **100% Vegan Catering** company policy, and writes: `I have selected EcoHub Loft with <total> kg emissions.`
- **Human approval pause:** Displays **Approve** and **Reject** buttons before confirming the venue.

---

## What Problem Does It Solve?

Planning a corporate event usually means comparing venue sustainability claims, estimating attendee travel emissions, and checking internal company rules across separate spreadsheets and emails. That manual process is slow and easy to get wrong. GreenEvent AI brings these checks into one automated workflow while keeping a human in control of the final decision.

## Who Does It Serve?

- **Corporate event planners and operations teams** who want a fast, repeatable way to compare lower-carbon venues.
- **Sustainability and ESG leads** who need company policies (such as vegan catering rules) enforced automatically in event planning.
- **AI engineers and builders** exploring multi-agent orchestration, parallel tool execution, and human-in-the-loop approvals with Google ADK.

## Why This Approach?

- **Parallel scouting cuts wait time:** Venue lookup and transport estimation do not depend on each other, so `ParallelAgent` runs them together.
- **Dedicated auditor for math:** `AuditorAgent` uses `BuiltInCodeExecutor` to sum emissions rather than relying on plain text arithmetic.
- **Human-in-the-loop safety:** `confirm_venue_selection` pauses execution with ADK's resumable confirmation flow so no venue is finalized without explicit user approval.
- **Honest prototype scope:** Venue listings (`search_green_venues`), transport calculations (`estimate_transport_emissions`), and the catering policy (`check_company_policy`) are simulated locally so the full multi-agent workflow can be tested without paid external APIs. `InMemoryMemoryService` is wired into the ADK `Runner` for session/memory plumbing, while the policy check currently reads from `check_company_policy` rather than querying `memory_service`.

---

## Architecture

The application has two main layers:

1. **Streamlit UI (`app.py`):**
   - Loads environment variables with `python-dotenv` (`load_dotenv()`).
   - Generates a unique `uuid4()` `user_id` and `session_id` per visitor in `st.session_state` so visitors do not share chat history.
   - Displays a sidebar ("How it works", "Start over", GitHub link), clickable example prompts, live agent progress, venue comparison cards, and Approve/Reject buttons.
2. **ADK Multi-Agent Backend (`agent.py`):**
   - `GreenEventOrchestrator` (`LlmAgent`): Coordinates the workflow.
   - `ScoutingTeam` (`ParallelAgent`): Runs `VenueScout` and `TransportAgent` at the same time.
   - `AuditorAgent` (`LlmAgent` with `BuiltInCodeExecutor`): Sums venue and transport emissions and picks the lowest-footprint option.
   - `check_company_policy`: Returns the company's 100% vegan catering requirement.
   - `confirm_venue_selection`: Triggers ADK's `request_confirmation` pause for human approval.

---

## Workflow

1. The user enters an event request or clicks an example prompt in `app.py`.
2. `GreenEventOrchestrator` calls `ScoutingTeam`, which runs `VenueScout` (`search_green_venues`) and `TransportAgent` (`estimate_transport_emissions`) in parallel.
3. `GreenEventOrchestrator` calls `check_company_policy` to retrieve the 100% vegan catering rule.
4. `GreenEventOrchestrator` sends the venue, transport, and policy results to `AuditorAgent` to compute the total footprint and pick the best venue.
5. The assistant posts the recommendation and calls `confirm_venue_selection`, pausing the ADK runner.
6. The Streamlit UI shows **Approve** and **Reject** buttons. Clicking either sends a `FunctionResponse` back to the paused runner to finish the workflow.

---

## Main Logic and Code Snippets

### 1. Per-Visitor Session Isolation & `.env` Loading (`app.py`)

```python
from dotenv import load_dotenv
load_dotenv()

if "user_id" not in st.session_state:
    st.session_state.user_id = str(uuid.uuid4())

if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())
```

### 2. Parallel Scouting & Policy-Aware Orchestration (`agent.py`)

```python
scouting_team = ParallelAgent(
    name="ScoutingTeam",
    sub_agents=[venue_scout, transport_agent],
)

root_agent = LlmAgent(
    name="GreenEventOrchestrator",
    model=model,
    instruction="""
    You are an Automated Event Planner.
    1. Call 'ScoutingTeam' IMMEDIATELY using user details (destination city, origin city, and attendee count).
    2. Do NOT ask questions. Assume 'Bengaluru' as destination, 'Mumbai' as origin, and 50 attendees if any detail is missing.
    3. Call 'check_company_policy' with a query like "catering and sustainability policy" to verify company rules.
    4. Pass the venue, transport, and policy results to 'AuditorAgent' to calculate grand total emissions and pick the best venue.
    5. CRITICAL: Write a clear summary to the user including the venue comparison, the 100% Vegan Catering policy requirement, and the exact line: "I have selected [Venue Name] with [X] kg emissions."
    6. ONLY AFTER writing that message, call 'confirm_venue_selection' with the chosen venue name and total emissions.
    """,
    tools=[
        AgentTool(agent=scouting_team),
        AgentTool(agent=auditor_agent),
        FunctionTool(func=confirm_venue_selection),
        FunctionTool(func=check_company_policy),
    ],
)
```

### 3. Variable Mock Transport Emissions (`agent.py`)

```python
def estimate_transport_emissions(origin: str, destination: str, attendees: int) -> Dict[str, Any]:
    safe_attendees = max(1, int(attendees))
    if origin.strip().lower() == destination.strip().lower():
        per_person_kg = 4.5
        transport_mode = "Local Transit / Electric Shuttle"
    else:
        route_seed = sum(ord(ch) for ch in f"{origin.strip().lower()}->{destination.strip().lower()}")
        per_person_kg = round(12.0 + (route_seed % 25) * 0.8, 1)
        transport_mode = "Rail / Shared Coach Mix"

    total_kg = round(safe_attendees * per_person_kg, 1)
    return {
        "route": f"{origin} -> {destination}",
        "attendees": safe_attendees,
        "transport_mode": transport_mode,
        "per_person_emissions_kg": per_person_kg,
        "total_transport_emissions_kg": total_kg,
    }
```

### 4. Human-in-the-Loop Confirmation (`agent.py`)

```python
def confirm_venue_selection(venue_name: str, total_emissions: float, tool_context: ToolContext) -> dict:
    if not tool_context.tool_confirmation:
        tool_context.request_confirmation(
            hint=f"Do you approve booking '{venue_name}' with a total footprint of {total_emissions} kgCO2e?",
            payload={"venue": venue_name, "emissions": total_emissions},
        )
        return {"status": "pending", "message": "Waiting for human approval..."}

    if tool_context.tool_confirmation.confirmed:
        return {"status": "confirmed", "venue": venue_name, "message": "Venue approved by human."}
    return {"status": "rejected", "message": "Venue rejected by human."}
```

---

## Technical Glossary

| Term | Meaning |
| :--- | :--- |
| **Google ADK** | Agent Development Kit, the Python framework used to build, run, and resume multi-agent workflows. |
| **LlmAgent** | An ADK agent powered by a language model (`gemini-3.5-flash-lite`) with instructions and tools. |
| **ParallelAgent** | An ADK workflow agent that runs multiple sub-agents (`VenueScout` and `TransportAgent`) concurrently. |
| **BuiltInCodeExecutor** | An ADK capability that lets `AuditorAgent` execute calculations reliably. |
| **Resumable Confirmation (LRO)** | A long-running tool pause (`request_confirmation`) that waits for a user's Approve or Reject response before continuing. |
| **kgCO2e** | Kilograms of carbon dioxide equivalent, a standard unit for measuring greenhouse gas emissions. |
| **LEED Gold / Green Key** | Sustainability certifications used in the simulated venue dataset to indicate energy and environmental standards. |

---

## Setup and Run

### Local Run

1. Install pinned dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Create a `.env` file in the project root with your Gemini API key:
   ```env
   GOOGLE_API_KEY=your_api_key_here
   ```
3. Start Streamlit:
   ```bash
   streamlit run app.py
   ```

### Docker

A `.dockerignore` file is included so `.env` and local caches are not copied into the container image.

```bash
docker build -t greenevent-ai .
docker run -p 8080:8080 --env-file .env greenevent-ai
```

---

## Team

- **Mohammed Ayaan Adil Ahmed**
- **Bibi Sufiya Shariff**
