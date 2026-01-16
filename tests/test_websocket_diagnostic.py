#!/usr/bin/env python3
"""
Isolated WebSocket test script for autonomous planner.
Tests WebSocket connectivity and real-time event streaming.
"""

import asyncio
import json
import sys
import os
import websockets

# Add project root to path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

WS_URL = "ws://localhost:5000/ws"


async def test_websocket(session_id: str):
    """Test WebSocket connection for a specific session"""
    uri = f"{WS_URL}/{session_id}"
    print(f"\n{'=' * 60}")
    print(f"Testing WebSocket connection:")
    print(f"  URI: {uri}")
    print(f"{'=' * 60}")

    try:
        async with websockets.connect(uri) as websocket:
            print(f"✅ Connected to WebSocket at {uri}")
            print(f"📡 Listening for events... (Press Ctrl+C to stop)\n")

            event_count = 0
            while True:
                try:
                    message = await websocket.recv()
                    event_count += 1

                    data = json.loads(message)
                    event_type = data.get("type", "unknown")
                    event_data = data.get("data", {})

                    print(f"\n{'─' * 60}")
                    print(f"📨 Event #{event_count} [{event_type}]")
                    print(f"{'─' * 60}")

                    if event_type == "session_update":
                        status = event_data.get("status", "unknown")
                        print(f"🔄 Session Status: {status}")

                    elif event_type == "new_event":
                        event_subtype = event_data.get("event_type", "unknown")
                        agent_name = event_data.get("agent_name", "unknown")
                        content = event_data.get("content", "")

                        # Pretty print based on event type
                        if event_subtype == "thought":
                            print(f"🧠 THOUGHT ({agent_name}):")
                            print(f"   {content[:200]}...")
                        elif event_subtype == "llm_call":
                            print(f"📞 LLM CALL ({agent_name}):")
                            call_info = json.loads(event_data.get("data", "{}"))
                            messages = call_info.get("messages", [])
                            if messages:
                                user_msg = messages[0].get("content", "")[:150]
                                print(f"   {user_msg}...")
                        elif event_subtype == "llm_response":
                            print(f"📨 LLM RESPONSE ({agent_name}):")
                            print(f"   {content[:200]}...")
                        elif event_subtype == "critique":
                            print(f"⚖️  CRITIQUE ({agent_name}):")
                            print(f"   {content[:200]}...")
                        elif event_subtype == "synthesis":
                            print(f"🧩 SYNTHESIS ({agent_name}):")
                            print(f"   {content[:200]}...")
                        else:
                            print(f"📝 {event_subtype.upper()} ({agent_name}):")
                            print(f"   {content[:200]}...")
                    else:
                        print(f"📝 Raw data: {json.dumps(data, indent=2)}")

                except websockets.ConnectionClosed:
                    print(f"\n⚠️  WebSocket connection closed")
                    break
                except json.JSONDecodeError as e:
                    print(f"❌ JSON decode error: {e}")
                    print(f"   Raw message: {message[:200]}")
                except Exception as e:
                    print(f"❌ Error processing message: {e}")

    except websockets.exceptions.InvalidURI as e:
        print(f"❌ Invalid WebSocket URI: {e}")
        return False
    except websockets.exceptions.InvalidHandshake as e:
        print(f"❌ WebSocket handshake failed: {e}")
        return False
    except Exception as e:
        print(f"❌ Connection error: {e}")
        return False

    return True


async def list_recent_sessions():
    """Fetch recent sessions from API"""
    import aiohttp

    print(f"Fetching recent sessions...")
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get("http://localhost:5000/api/sessions") as resp:
                if resp.status == 200:
                    data = await resp.json()
                    sessions = data.get("sessions", [])

                    if not sessions:
                        print("❌ No sessions found. Start a task first.")
                        return None

                    print(f"\n✅ Found {len(sessions)} sessions:")
                    print(f"{'─' * 60}")
                    for i, s in enumerate(sessions[:10], 1):  # Show last 10
                        task_preview = s.get("task", "")[:50]
                        status = s.get("status", "unknown")
                        created = s.get("created_at", "")[:16]
                        print(f"{i}. [{status:>10}] {created} - {task_preview}...")
                        print(f"   ID: {s.get('id')}")
                        print(f"{'─' * 60}")

                    return sessions[0]["id"] if sessions else None
                else:
                    print(f"❌ API returned status {resp.status}")
                    return None
        except Exception as e:
            print(f"❌ Failed to fetch sessions: {e}")
            return None


async def main():
    """Main test runner"""
    print("🧪 WebSocket Test for Autonomous Planner")
    print("=" * 60)

    # Test if API is running
    try:
        import aiohttp

        async with aiohttp.ClientSession() as session:
            async with session.get("http://localhost:5000") as resp:
                if resp.status == 200:
                    print("✅ API is running at http://localhost:5000")
                else:
                    print(f"⚠️  API returned status {resp.status}")
    except Exception as e:
        print(f"❌ Cannot connect to API: {e}")
        print("💡 Make sure planner_api.py is running")
        return False

    # Get session ID
    session_id = None
    if len(sys.argv) > 1:
        session_id = sys.argv[1]
        print(f"Using session ID from command line: {session_id}")
    else:
        session_id = await list_recent_sessions()
        if not session_id:
            return False
        print(f"\nUsing most recent session: {session_id}")

    # Test WebSocket
    try:
        success = await test_websocket(session_id)
        return success
    except KeyboardInterrupt:
        print("\n\n🛑 Test interrupted by user")
        return True
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        return False


if __name__ == "__main__":
    try:
        success = asyncio.run(main())
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\n🛑 Test interrupted")
        sys.exit(1)
