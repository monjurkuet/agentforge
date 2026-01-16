#!/usr/bin/env python3
"""
FastAPI API for Multi-Agent Planner
Simplified for Event-Sourced Architecture
"""

import logging
import os
import subprocess
import sys
import uuid
from datetime import datetime
from typing import Dict, List, Any

# Add project root to sys.path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

try:
    import uvicorn
    from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
    from fastapi.middleware.cors import CORSMiddleware
    from pydantic import BaseModel
    from shared.postgresql.sync_client import get_sync_pg_client
except ImportError:
    sys.exit(1)

app = FastAPI(title="Multi-Agent Planner API")
logger = logging.getLogger(__name__)

# Add CORS middleware for WebSocket support
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501", "http://127.0.0.1:8501", "*"],  # Allow Streamlit origin
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# WebSocket connection manager for real-time updates
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}

    async def connect(self, session_id: str, websocket: WebSocket):
        await websocket.accept()
        if session_id not in self.active_connections:
            self.active_connections[session_id] = []
        self.active_connections[session_id].append(websocket)
        logger.info(f"WebSocket connected for session {session_id}")

    def disconnect(self, session_id: str, websocket: WebSocket):
        if session_id in self.active_connections:
            self.active_connections[session_id].remove(websocket)
            if not self.active_connections[session_id]:
                del self.active_connections[session_id]
        logger.info(f"WebSocket disconnected for session {session_id}")

    async def send_event(self, session_id: str, event_data: Dict[str, Any]):
        if session_id in self.active_connections:
            for connection in self.active_connections[session_id]:
                try:
                    await connection.send_json(event_data)
                except Exception as e:
                    logger.error(f"Error sending event to WebSocket: {e}")
                    self.disconnect(session_id, connection)


manager = ConnectionManager()


class StartPlannerRequest(BaseModel):
    task: str


@app.post("/api/start_planner")
async def start_planner(req: StartPlannerRequest):
    """Start a new planning session with the given task."""
    try:
        session_id = str(uuid.uuid4())
        db = get_sync_pg_client()

        # Pre-create session so UI can see it immediately
        db.execute(
            "INSERT INTO sessions (id, task, status) VALUES (%s, %s, %s)",
            (session_id, req.task, "pending"),
        )

        # Launch the planner script as a background process
        cmd = ["uv", "run", "python", "working_planner.py", req.task, session_id]
        subprocess.Popen(
            cmd,
            cwd=os.path.dirname(os.path.abspath(__file__)),
            stdout=subprocess.DEVNULL,  # Logs go to DB now
            stderr=subprocess.DEVNULL,
        )

        return {"session_id": session_id, "status": "started"}
    except Exception as e:
        logger.error(f"Failed to start planner: {e}")
        raise HTTPException(status_code=500, detail="Failed to start planner") from None


@app.get("/api/sessions")
async def get_sessions():
    """Get list of all sessions with id, task, status, and created_at."""
    try:
        db = get_sync_pg_client()
        sessions = db.execute(
            "SELECT id, task, status, created_at FROM sessions ORDER BY created_at DESC"
        )
        # Convert datetime objects to ISO format strings for JSON serialization
        for session in sessions:
            if isinstance(session["created_at"], datetime):
                session["created_at"] = session["created_at"].isoformat() + "Z"
        return {"sessions": sessions}
    except Exception as e:
        logger.error(f"Failed to fetch sessions: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch sessions") from None


@app.get("/api/session/{session_id}")
async def get_session(session_id: str):
    """Get detailed information about a specific session including plans."""
    try:
        db = get_sync_pg_client()

        # Get session details
        sessions = db.execute(
            "SELECT id, task, status, created_at, updated_at FROM sessions WHERE id = %s",
            (session_id,),
        )
        if not sessions:
            raise HTTPException(status_code=404, detail="Session not found")

        session = sessions[0]

        # Convert datetime objects to ISO format strings
        if isinstance(session["created_at"], datetime):
            session["created_at"] = session["created_at"].isoformat() + "Z"
        if session.get("updated_at") and isinstance(session["updated_at"], datetime):
            session["updated_at"] = session["updated_at"].isoformat() + "Z"

        # Get associated plans
        plans = db.execute(
            "SELECT round_num, steps, rationale, is_final, created_at FROM plans WHERE session_id = %s ORDER BY round_num ASC",
            (session_id,),
        )
        # Convert plan data
        for plan in plans:
            if isinstance(plan["steps"], str):
                import json

                try:
                    plan["steps"] = json.loads(plan["steps"])
                except json.JSONDecodeError:
                    plan["steps"] = []
            if isinstance(plan["created_at"], datetime):
                plan["created_at"] = plan["created_at"].isoformat() + "Z"

        session["plans"] = plans
        return session
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to fetch session {session_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch session details") from None


@app.get("/api/session/{session_id}/events")
async def get_session_events(session_id: str):
    """Get all events for a specific session ordered by timestamp."""
    try:
        db = get_sync_pg_client()
        # Verify session exists
        sessions = db.execute("SELECT id FROM sessions WHERE id = %s", (session_id,))
        if not sessions:
            raise HTTPException(status_code=404, detail="Session not found")

        events = db.execute(
            "SELECT session_id, event_type, agent_name, content, data, timestamp FROM session_events WHERE session_id = %s ORDER BY timestamp ASC",
            (session_id,),
        )
        # Convert datetime objects and JSON data
        for event in events:
            if isinstance(event["timestamp"], datetime):
                event["timestamp"] = event["timestamp"].isoformat() + "Z"
            if isinstance(event["data"], str):
                import json

                try:
                    event["data"] = json.loads(event["data"])
                except json.JSONDecodeError:
                    event["data"] = {}
        return {"events": events}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to fetch session events for {session_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch session events") from None


@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    """WebSocket endpoint for real-time session events"""
    await manager.connect(session_id, websocket)
    try:
        # Send initial session data
        db = get_sync_pg_client()
        sessions = db.execute(
            "SELECT id, task, status, created_at, updated_at FROM sessions WHERE id = %s",
            (session_id,),
        )
        if sessions:
            session = sessions[0]
            if isinstance(session["created_at"], datetime):
                session["created_at"] = session["created_at"].isoformat() + "Z"
            if session.get("updated_at") and isinstance(session["updated_at"], datetime):
                session["updated_at"] = session["updated_at"].isoformat() + "Z"
            await websocket.send_json({"type": "session_update", "data": session})

        # Send initial events
        events = db.execute(
            "SELECT session_id, event_type, agent_name, content, data, timestamp FROM session_events WHERE session_id = %s ORDER BY timestamp ASC",
            (session_id,),
        )
        # Convert datetime objects and JSON data
        for event in events:
            if isinstance(event["timestamp"], datetime):
                event["timestamp"] = event["timestamp"].isoformat() + "Z"
            if isinstance(event["data"], str):
                import json

                try:
                    event["data"] = json.loads(event["data"])
                except json.JSONDecodeError:
                    event["data"] = {}
        await websocket.send_json({"type": "initial_events", "data": events})

        # Keep connection alive
        while True:
            await websocket.receive_text()  # Keep connection open

    except WebSocketDisconnect:
        manager.disconnect(session_id, websocket)
    except Exception as e:
        logger.error(f"WebSocket error for session {session_id}: {e}")
        manager.disconnect(session_id, websocket)
    except Exception as e:
        logger.error(f"WebSocket error for session {session_id}: {e}")
        manager.disconnect(session_id, websocket)
    except Exception as e:
        logger.error(f"WebSocket error for session {session_id}: {e}")
        manager.disconnect(session_id, websocket)


@app.post("/api/session/{session_id}/broadcast_event")
async def broadcast_session_event(session_id: str, event_data: Dict[str, Any]):
    """Broadcast an event to all WebSocket clients connected to this session"""
    try:
        # Validate session exists
        db = get_sync_pg_client()
        sessions = db.execute("SELECT id FROM sessions WHERE id = %s", (session_id,))
        if not sessions:
            raise HTTPException(status_code=404, detail="Session not found")

        # Send event to all WebSocket connections
        await manager.send_event(session_id, {"type": "new_event", "data": event_data})

        return {"status": "broadcasted"}
    except Exception as e:
        logger.error(f"Failed to broadcast event for session {session_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to broadcast event") from None


@app.get("/")
async def root():
    return {"message": "Multi-Agent Planner API (Event-Sourced)"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=5000)
