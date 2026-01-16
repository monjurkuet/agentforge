import os
import sys
import time
import json
import threading
import queue
import asyncio
from datetime import datetime

# Explicitly add the current directory to sys.path
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

import requests
import streamlit as st

# Page configuration
st.set_page_config(
    page_title="AgentLens",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS for Gemini-like UI
st.markdown(
    """
<style>
    /* Clean up the main UI */
    .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
    }
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
    
    /* Style chat messages */
    .stChatMessage {
        background-color: transparent;
        border: none;
    }
    
    /* Welcome screen centering */
    .welcome-container {
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        text-align: center;
        margin-top: 10vh;
    }
    
    /* Status Badge Style */
    .status-badge {
        padding: 4px 12px;
        border-radius: 16px;
        font-weight: 600;
        font-size: 0.8rem;
    }
    /* Use RGBA and bright colors for Dark Mode compatibility */
    .status-running {
        background-color: rgba(52, 168, 83, 0.2);
        color: #34a853;
        border: 1px solid #34a853;
    }
    .status-completed {
        background-color: rgba(66, 133, 244, 0.2);
        color: #4285f4;
        border: 1px solid #4285f4;
    }
    .status-failed {
        background-color: rgba(234, 67, 53, 0.2);
        color: #ea4335;
        border: 1px solid #ea4335;
    }
    
    /* Hide anchor links */
    .st-emotion-cache-16idsys p {
        font-size: 16px;
    }
    
    /* Pulse Animation */
    @keyframes pulse {
        0% { opacity: 1; }
        50% { opacity: 0.4; }
        100% { opacity: 1; }
    }
    .live-dot {
        display: inline-block;
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background-color: #34a853;
        margin-right: 6px;
        animation: pulse 1.5s infinite;
    }
    .heartbeat-text {
        opacity: 0.7;
        font-size: 0.75rem;
        margin-top: 4px;
        text-align: right;
    }
</style>
""",
    unsafe_allow_html=True,
)

# Constants
API_URL = os.getenv("API_URL", "http://localhost:5000")
WS_URL = API_URL.replace("http://", "ws://").replace("https://", "wss://")


def parse_datetime_safe(dt_str):
    """Safely parse datetime string from API, handling various formats"""
    if not dt_str:
        return None

    # Remove trailing Z if present
    if dt_str.endswith("Z"):
        dt_str = dt_str[:-1]

    # Handle the specific format from our API: 2026-01-16T20:46:00.810833+06:00Z
    if dt_str.endswith("+06:00"):
        # This is already a valid ISO format
        pass
    elif "+" in dt_str and dt_str.count("+") == 1:
        # Already has timezone offset
        pass
    else:
        # Add UTC timezone if none specified
        dt_str += "+00:00"

    try:
        return datetime.fromisoformat(dt_str)
    except ValueError:
        # Fallback: try to parse without microseconds
        try:
            if "." in dt_str:
                # Split on dot and take first part
                base_part = dt_str.split(".")[0]
                if "+" in dt_str:
                    tz_part = dt_str.split("+")[1]
                    dt_str = base_part + "+" + tz_part
                else:
                    dt_str = base_part + "+00:00"
            return datetime.fromisoformat(dt_str)
        except ValueError:
            # Ultimate fallback: just use current time
            return datetime.now()


class WebSocketClient:
    """Thread-based WebSocket client for real-time session events"""

    def __init__(self, session_id: str, message_queue: queue.Queue):
        self.session_id = session_id
        self.message_queue = message_queue
        self.uri = f"{WS_URL}/ws/{session_id}"
        self.stop_event = threading.Event()
        self.thread = None

    def start(self):
        """Start the WebSocket client in a separate thread"""
        if self.thread and self.thread.is_alive():
            return

        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self):
        """Stop the WebSocket client"""
        self.stop_event.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=2)

    def _run(self):
        """Main thread function - runs the asyncio event loop"""
        asyncio.run(self._websocket_loop())

    async def _websocket_loop(self):
        """Async WebSocket connection loop"""
        try:
            import websockets

            async with websockets.connect(self.uri) as websocket:
                # Send connection notification
                self.message_queue.put(
                    {
                        "type": "connection",
                        "status": "connected",
                        "message": f"Connected to {self.uri}",
                    }
                )

                while not self.stop_event.is_set():
                    try:
                        message = await asyncio.wait_for(websocket.recv(), timeout=1.0)
                        data = json.loads(message)
                        self.message_queue.put(data)
                    except asyncio.TimeoutError:
                        continue
                    except websockets.exceptions.ConnectionClosed:
                        break
        except Exception as e:
            self.message_queue.put(
                {"type": "error", "message": f"WebSocket error: {str(e)}"}
            )


def fetch_sessions():
    """Fetch sessions from API with error handling"""
    try:
        response = requests.get(f"{API_URL}/api/sessions", timeout=10)
        response.raise_for_status()
        return response.json().get("sessions", [])
    except requests.exceptions.RequestException as e:
        st.error(f"Failed to fetch sessions: {str(e)}")
        return []


def on_session_select():
    st.session_state.force_welcome = False
    if "active_session_id" in st.session_state:
        del st.session_state.active_session_id


def main():
    st.sidebar.title("🤖 Sessions")

    # Check if user wants to start a new task - this should always show welcome screen
    if st.sidebar.button("➕ New Task", use_container_width=True):
        st.session_state.force_welcome = True
        if "active_session_id" in st.session_state:
            del st.session_state.active_session_id
        st.rerun()

    # Fetch sessions for sidebar
    sessions = fetch_sessions()

    selected_session_id = None
    if sessions:
        session_options = {}
        for s in sessions:
            created_at = parse_datetime_safe(s["created_at"])
            if created_at:
                display_name = f"{created_at.strftime('%H:%M')} - {s['task'][:30]}..."
            else:
                display_name = f"Unknown - {s['task'][:30]}..."
            session_options[display_name] = s["id"]

        selected_label = st.sidebar.selectbox(
            "Past Sessions",
            options=list(session_options.keys()),
            on_change=on_session_select,
        )
        selected_session_id = session_options[selected_label]

    # Determine what to show
    active_session_id = st.session_state.get("active_session_id")

    # If we have an active session from state, validate it exists
    if active_session_id:
        # Validate the session exists
        test_session = fetch_session_detail(active_session_id)
        if test_session:
            # If we have an active session, we are definitely not in welcome mode
            st.session_state.force_welcome = False
            show_session_dashboard(active_session_id)
            return
        else:
            # Session doesn't exist, clear it and fall through to welcome screen
            del st.session_state["active_session_id"]

    # If we have a selected session from sidebar, validate and show it
    # BUT only if we are not forcing the welcome screen
    if selected_session_id and not st.session_state.get("force_welcome", False):
        # Validate the selected session exists
        test_session = fetch_session_detail(selected_session_id)
        if test_session:
            show_session_dashboard(selected_session_id)
            return

    # Show welcome screen as fallback
    show_welcome_screen()


def show_welcome_screen():
    # Use HTML for better centering and styling
    st.markdown(
        """
    <div class="welcome-container">
        <h1 style="font-size: 3rem; margin-bottom: 0;">🔍 AgentLens</h1>
        <p style="opacity: 0.7; font-size: 1.2rem; max-width: 600px; margin-top: 1rem;">
            AI Development Observability Platform - Monitor and analyze your agent sessions.
        </p>
    </div>
    """,
        unsafe_allow_html=True,
    )

    # Spacing
    st.write("")
    st.write("")

    # Centered Input Area
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        with st.container(border=True):
            task = st.text_area(
                "What's your goal?",
                height=120,
                placeholder="Describe a complex task (e.g., 'Analyze this codebase and suggest refactoring')...",
                label_visibility="collapsed",
            )

            # Right-aligned button
            btn_col1, btn_col2 = st.columns([3, 1])
            with btn_col2:
                start_btn = st.button(
                    "Start Planning ➞", type="primary", use_container_width=True
                )

            if start_btn:
                if task.strip():
                    try:
                        resp = requests.post(
                            f"{API_URL}/api/start_planner", json={"task": task}
                        )
                        if resp.status_code == 200:
                            st.session_state.active_session_id = resp.json()[
                                "session_id"
                            ]
                            st.rerun()
                        else:
                            st.error(f"Failed to start: {resp.text}")
                    except Exception as e:
                        st.error(f"Connection error: {e}")
                else:
                    st.warning("Please enter a task.")


def fetch_session_detail(session_id):
    """Fetch session details from API with error handling"""
    try:
        response = requests.get(f"{API_URL}/api/session/{session_id}", timeout=10)
        response.raise_for_status()
        data = response.json()
        # Handle both wrapped and direct responses
        if "session" in data:
            return data["session"]
        return data
    except requests.exceptions.RequestException as e:
        st.error(f"Failed to fetch session details: {str(e)}")
        return None


def fetch_session_events(session_id):
    """Fetch session events from API with error handling"""
    try:
        response = requests.get(
            f"{API_URL}/api/session/{session_id}/events", timeout=10
        )
        response.raise_for_status()
        return response.json().get("events", [])
    except requests.exceptions.RequestException as e:
        st.error(f"Failed to fetch session events: {str(e)}")
        return []


def show_session_dashboard(session_id):
    if not session_id:
        show_welcome_screen()
        return

    session = fetch_session_detail(session_id)
    if not session:
        # Session doesn't exist, clear any stale state and show welcome screen
        if "active_session_id" in st.session_state:
            del st.session_state["active_session_id"]
        show_welcome_screen()
        return

    # Convert ISO datetime string to datetime object for display
    created_at = parse_datetime_safe(session["created_at"])
    if not created_at:
        created_at_str_for_display = "Unknown"
    else:
        created_at_str_for_display = created_at.strftime("%Y-%m-%d %H:%M:%S")

    # Header
    col1, col2 = st.columns([5, 1])
    with col1:
        st.markdown(f"### {session['task']}")
        st.caption(f"Session ID: {session_id} | Started: {created_at_str_for_display}")
    with col2:
        status = session["status"]
        st.markdown(
            f'<div style="text-align:right; margin-top: 10px;"><span class="status-badge status-{status}">{status.upper()}</span></div>',
            unsafe_allow_html=True,
        )

        # Visual Heartbeat
        if status.lower() in ["running", "pending"]:
            current_time = datetime.now().strftime("%H:%M:%S")
            st.markdown(
                f'<div class="heartbeat-text"><span class="live-dot"></span>Updated: {current_time}</div>',
                unsafe_allow_html=True,
            )

    # Initialize session state for queue and logs
    if "message_queue" not in st.session_state:
        st.session_state.message_queue = queue.Queue()

    if "websocket_logs" not in st.session_state:
        st.session_state.websocket_logs = []

    if "websocket_client" not in st.session_state:
        st.session_state.websocket_client = None

    # Handle session switching - stop old client if session ID changed
    if st.session_state.websocket_client:
        if st.session_state.websocket_client.session_id != session_id:
            st.session_state.websocket_client.stop()
            st.session_state.websocket_client = None
            st.session_state.websocket_logs = []
            # Clear queue safely
            try:
                while True:
                    st.session_state.message_queue.get_nowait()
            except queue.Empty:
                pass

    # Start WebSocket if not running
    if not st.session_state.websocket_client:
        client = WebSocketClient(session_id, st.session_state.message_queue)
        client.start()
        st.session_state.websocket_client = client

    # Process new messages from queue
    while not st.session_state.message_queue.empty():
        try:
            message = st.session_state.message_queue.get_nowait()
            st.session_state.websocket_logs.append(message)
        except queue.Empty:
            break

    # Render Live Activity in Expander
    # Feed Pattern: Newest items at the TOP so no scrolling is needed
    with st.expander(
        "📡 Live Agent Activity", expanded=(session["status"] == "running")
    ):
        log_container = st.container()
        with log_container:
            # Show only last 20 events to keep UI clean
            recent_logs = st.session_state.websocket_logs[-20:]

            # REVERSED: Show newest at the top
            for message in reversed(recent_logs):
                if message.get("type") == "connection":
                    st.success(message.get("message", "Connected"))
                elif message.get("type") == "error":
                    st.error(message.get("message", "Connection error"))
                elif message.get("type") == "session_update":
                    st.info(
                        f"🔄 Session status: {message.get('data', {}).get('status', 'unknown')}"
                    )
                elif message.get("type") == "new_event":
                    event_data = message.get("data", {})
                    event_type = event_data.get("event_type", "unknown")
                    agent_name = event_data.get("agent_name", "unknown")
                    content = event_data.get("content", "")
                    truncated = content[:200] + "..." if len(content) > 200 else content

                    if event_type == "thought":
                        st.warning(f"🧠 {agent_name}: {truncated}")
                    elif event_type == "llm_call":
                        st.info(f"📞 LLM Call ({agent_name}): {truncated}")
                    elif event_type == "llm_response":
                        st.success(f"📨 LLM Response ({agent_name}): {truncated}")
                    elif event_type == "critique":
                        st.error(f"⚖️ {agent_name}: {truncated}")
                    elif event_type == "synthesis":
                        st.success(f"🧩 {agent_name}: {truncated}")
                    else:
                        st.text(f"📝 {agent_name} ({event_type}): {truncated}")

    # Tabs
    tab_overview, tab_debate, tab_exec, tab_tech = st.tabs(
        ["📊 Overview & Plan", "💬 Agent Debate", "🛠️ Execution", "⚙️ Technical Details"]
    )

    # Fetch events
    events = fetch_session_events(session_id)

    with tab_overview:
        if "plans" in session and session["plans"]:
            plans = session["plans"]
            latest_plan = max(plans, key=lambda x: x["round_num"])

            st.markdown(f"#### 🗺️ Plan v{latest_plan['round_num']}")
            st.info(f"**Rationale:** {latest_plan['rationale']}")

            for i, step in enumerate(latest_plan["steps"]):
                with st.expander(
                    f"Step {i + 1}: {str(step.get('purpose', 'Action'))}", expanded=True
                ):
                    st.json(step)
        else:
            st.info("Waiting for initial plan generation...")

    with tab_debate:
        for ev in events:
            if ev["event_type"] in ["thought", "critique", "synthesis", "info"]:
                role = ev["agent_name"]
                # Map roles to icons
                icon_map = {
                    "Architect": "🏗️",
                    "Risk Analysis": "🛡️",
                    "Logic Verification": "📐",
                    "Ethics": "⚖️",
                    "Pragmatism": "🔋",
                    "Refiner": "💎",
                    "System": "🤖",
                }
                icon = icon_map.get(role, "🤖")

                with st.chat_message(role.lower().replace(" ", "_"), avatar=icon):
                    st.write(f"**{role}**")
                    if ev["event_type"] == "thought":
                        with st.expander("💭 Thought Process"):
                            st.write(ev["content"])
                    else:
                        st.markdown(ev["content"])

                    timestamp = parse_datetime_safe(ev["timestamp"])
                    if timestamp:
                        st.caption(timestamp.strftime("%H:%M:%S"))

    with tab_exec:
        for ev in events:
            if ev["event_type"] in ["tool_call", "tool_output", "error"]:
                timestamp = parse_datetime_safe(ev["timestamp"])
                ts_str = timestamp.strftime("%H:%M:%S") if timestamp else ""

                if ev["event_type"] == "tool_call":
                    with st.expander(
                        f"🔧 Tool Call: {ev['content']} ({ts_str})", expanded=False
                    ):
                        st.json(ev["data"])
                elif ev["event_type"] == "tool_output":
                    with st.expander(f"📤 Output ({ts_str})", expanded=False):
                        st.code(ev["content"])
                elif ev["event_type"] == "error":
                    st.error(f"❌ {ev['content']}")

    with tab_tech:
        st.subheader("Session Data")
        st.json(session)
        st.subheader("Raw Event Log")
        st.dataframe(events)

    # Auto-refresh logic (Robust "Heartbeat" Pattern)
    should_rerun = False

    # 1. Rerun if session is active (running or pending)
    if session["status"].lower() in ["running", "pending"]:
        should_rerun = True

    # 2. Rerun if we still have messages in the queue (drain the queue)
    # This ensures we don't stop refreshing before showing the final events
    elif not st.session_state.message_queue.empty():
        should_rerun = True

    if should_rerun:
        time.sleep(1)
        st.rerun()


if __name__ == "__main__":
    main()
