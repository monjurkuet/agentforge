#!/usr/bin/env python3
"""
Autonomous Plan-Critique-Refine System - With Centralized PostgreSQL Storage & VIGIL Self-Healing
"""

import os
import sys
import uuid
import json
import asyncio
import logging
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple, Callable
from dataclasses import dataclass, field

import httpx

# Add project root to sys.path to resolve shared imports
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(current_dir)
if project_root not in sys.path:
    sys.path.insert(0, project_root)
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

# Import from current package
from tool_framework import tool_executor, tool_registry

# Import from shared utilities
from shared.config import config
from shared.postgresql.sync_client import get_sync_pg_client

# Configure logging to be very verbose to terminal
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",  # Clean format for terminal visibility
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)

# Constants for API communication
API_URL = config.api_url.replace("http://localhost:8317/v1", "http://localhost:5000")
BROADCAST_URL = f"{API_URL}/api/session/{{session_id}}/broadcast_event"

MODELS = {
    "planner": "qwen3-max",
    "critic_1": "deepseek-v3.2",
    "critic_2": "gemini-2.5-pro",
    "critic_3": "qwen3-max",
    "critic_4": "deepseek-v3.2",
    "refiner": "qwen3-max",
}

ROLES = {
    "critic_1": "Risk Analysis",
    "critic_2": "Logic Verification",
    "critic_3": "Ethics",
    "critic_4": "Pragmatism",
}


@dataclass
class EmotionalBankPattern:
    pattern_type: str
    pattern_description: str
    failure_count: int = 1
    severity: str = "medium"
    repair_strategy: str = ""
    success_count: int = 0
    last_seen: datetime = field(default_factory=datetime.now)


class DatabaseManager:
    def __init__(self):
        self.client = get_sync_pg_client()

    async def broadcast_event(
        self,
        session_id: str,
        event_type: str,
        agent_name: str,
        content: str,
        data: Optional[Dict] = None,
    ):
        """Broadcast event to WebSocket clients via FastAPI endpoint"""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                event_payload = {
                    "session_id": session_id,
                    "event_type": event_type,
                    "agent_name": agent_name,
                    "content": content,
                    "data": data or {},
                    "timestamp": datetime.now().isoformat() + "Z",
                }
                broadcast_url = BROADCAST_URL.format(session_id=session_id)
                await client.post(broadcast_url, json=event_payload)
        except Exception as e:
            logger.warning(f"Failed to broadcast event to WebSocket: {e}")
            # Don't fail the main operation if broadcasting fails

    def log_event(
        self,
        session_id: str,
        event_type: str,
        agent_name: str,
        content: str,
        data: Optional[Dict] = None,
    ):
        """Unified event logger for database and terminal."""
        # Visual terminal feedback
        icons = {
            "thought": "🧠 [THOUGHT]",
            "llm_call": "🤖 [LLM CALL]",
            "llm_response": "✨ [LLM RESPONSE]",
            "tool_call": "🔧 [TOOL CALL]",
            "tool_output": "📦 [TOOL OUTPUT]",
            "critique": "⚖️ [CRITIQUE]",
            "synthesis": "🧩 [SYNTHESIS]",
            "error": "❌ [ERROR]",
            "info": "📍 [INFO]",
        }
        icon = icons.get(event_type, "🔹")
        print(f"{icon} {agent_name}: {content[:200]}{'...' if len(content) > 200 else ''}")

        # Save to DB
        self.client.execute(
            "INSERT INTO session_events (session_id, event_type, agent_name, content, data) VALUES (%s, %s, %s, %s, %s)",
            (session_id, event_type, agent_name, content, json.dumps(data or {})),
        )

        # Broadcast to WebSocket clients (async - don't wait for it)
        asyncio.create_task(self.broadcast_event(session_id, event_type, agent_name, content, data))

    def create_session(self, task: str, session_id: Optional[str] = None) -> str:
        if not session_id:
            session_id = str(uuid.uuid4())

        # Check if session exists (created by API) or create new
        existing = self.client.execute("SELECT id FROM sessions WHERE id = %s", (session_id,))
        if not existing:
            self.client.execute(
                "INSERT INTO sessions (id, task, status) VALUES (%s, %s, %s)",
                (session_id, task, "running"),
            )
        else:
            self.client.execute(
                "UPDATE sessions SET status = %s WHERE id = %s",
                ("running", session_id),
            )

        self.log_event(session_id, "info", "System", f"Starting task: {task}")
        return session_id

    def update_session_status(self, session_id: str, status: str):
        self.client.execute(
            "UPDATE sessions SET status = %s, updated_at = NOW() WHERE id = %s",
            (status, session_id),
        )
        # Broadcast status update
        asyncio.create_task(
            self.broadcast_event(
                session_id,
                "session_update",
                "System",
                f"Status changed to {status}",
                {"status": status},
            )
        )

    def save_plan(
        self,
        session_id: str,
        round_num: int,
        steps: List[Any],
        rationale: str,
        is_final: bool = False,
    ):
        self.client.execute(
            "INSERT INTO plans (session_id, round_num, steps, rationale, is_final) VALUES (%s, %s, %s, %s, %s)",
            (session_id, round_num, json.dumps(steps), rationale, is_final),
        )
        self.log_event(
            session_id, "info", "Architect", f"Plan v{round_num} saved with {len(steps)} steps."
        )

    def update_model_performance(
        self, model_name: str, role: str, latency_ms: float, quality: float
    ):
        self.client.execute(
            """INSERT INTO model_performance (model_name, role, total_calls, avg_latency_ms, avg_quality_score) 
               VALUES (%s, %s, 1, %s, %s)
               ON CONFLICT (model_name, role) DO UPDATE SET
               total_calls = model_performance.total_calls + 1,
               avg_latency_ms = (model_performance.avg_latency_ms * model_performance.total_calls + %s) / (model_performance.total_calls + 1),
               avg_quality_score = (model_performance.avg_quality_score * model_performance.total_calls + %s) / (model_performance.total_calls + 1)""",
            (model_name, role, latency_ms, quality, latency_ms, quality),
        )


db = DatabaseManager()


class VIGILHealer:
    def __init__(self):
        self.emotional_bank: Dict[str, EmotionalBankPattern] = {}
        self.failure_patterns: List[Dict[str, Any]] = []

    def diagnose_failure(self, step: str, error: str, context: Dict[str, Any]) -> Dict[str, Any]:
        pattern_type = self._classify_error(error)
        severity = self._assess_severity(pattern_type)
        repair_strategy = self._generate_repair_strategy(pattern_type)

        emotional = self.emotional_bank.get(pattern_type)
        if emotional:
            emotional.failure_count += 1
            emotional.last_seen = datetime.now()
        else:
            emotional = EmotionalBankPattern(
                pattern_type=pattern_type,
                pattern_description=f"Step: {step[:50]}... Error: {error[:100]}",
                severity=severity,
                repair_strategy=repair_strategy,
            )
            self.emotional_bank[pattern_type] = emotional

        self.failure_patterns.append(
            {
                "pattern_type": pattern_type,
                "error": error,
                "step": step,
                "context": context,
                "repair": repair_strategy,
            }
        )

        return {
            "diagnosis": f"{pattern_type}: {error[:100]}",
            "severity": severity,
            "repair_strategy": repair_strategy,
            "pattern_frequency": emotional.failure_count,
            "recommendations": self._generate_recommendations(pattern_type, emotional),
        }

    def _classify_error(self, error: str) -> str:
        error_lower = error.lower()
        if "timeout" in error_lower:
            return "timeout"
        if "auth" in error_lower or "permission" in error_lower:
            return "authorization"
        if "not found" in error_lower:
            return "missing_resource"
        if "invalid" in error_lower or "parse" in error_lower:
            return "validation"
        if "connection" in error_lower:
            return "connectivity"
        return "unknown"

    def _assess_severity(self, pattern_type: str) -> str:
        if pattern_type in ["authorization", "missing_resource"]:
            return "high"
        return "medium"

    def _generate_repair_strategy(self, pattern_type: str) -> str:
        strategies = {
            "timeout": "Increase timeout, add retry",
            "authorization": "Check credentials",
            "missing_resource": "Verify paths",
            "validation": "Check format",
            "connectivity": "Check network",
            "unknown": "Manual review",
        }
        return strategies.get(pattern_type, "Unknown failure")

    def _generate_recommendations(
        self, pattern_type: str, emotional: EmotionalBankPattern
    ) -> List[str]:
        recs = {
            "timeout": ["Increase timeout", "Add retry"],
            "authorization": ["Verify keys", "Check permissions"],
            "missing_resource": ["Check existence"],
            "validation": ["Sanitize input"],
            "connectivity": ["Check network"],
        }
        base = recs.get(pattern_type, ["Manual review"])
        if emotional.failure_count > 3:
            base.append("Consider re-debate")
        return base

    def record_success(self, pattern_type: str):
        if pattern_type in self.emotional_bank:
            self.emotional_bank[pattern_type].success_count += 1


healer = VIGILHealer()


async def call_llm(
    session_id: str, model: str, role: str, messages: List[Dict[str, str]], temp: float = 0.7
) -> str:
    """Make direct HTTP requests to the local LLM endpoint with event logging."""
    start_time = datetime.now()

    # Log the call
    db.log_event(session_id, "llm_call", role, f"Calling {model}", {"messages": messages[-1:]})

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{config.api_url}/chat/completions",
            json={"model": model, "messages": messages, "temperature": temp},
        )
        response.raise_for_status()
        result = response.json()
        content = str(result["choices"][0]["message"]["content"])

        latency = (datetime.now() - start_time).total_seconds() * 1000
        db.log_event(
            session_id, "llm_response", role, content, {"latency_ms": latency, "model": model}
        )
        db.update_model_performance(model, role, latency, 0.8)

        return content


async def generate_plan(session_id: str, goal: str) -> Tuple[Dict[str, Any], int]:
    tool_descriptions = {name: tool.description for name, tool in tool_registry.tools.items()}

    prompt = f"""Generate a structured plan for: {goal}
Available tools: {json.dumps(tool_descriptions)}
Output ONLY valid JSON: {{"goal": "{goal}", "steps": [], "rationale": "Your reasoning here"}}"""

    db.log_event(session_id, "thought", "Architect", f"I need to create a plan for: {goal}")
    content = await call_llm(
        session_id, MODELS["planner"], "planner", [{"role": "user", "content": prompt}], temp=0.3
    )

    try:
        content = content.strip()
        if content.startswith("```json"):
            content = content[7:-3]
        elif content.startswith("```"):
            content = content[3:-3]
        plan = json.loads(content)
    except:
        plan = {"goal": goal, "steps": ["Analysis", "Implementation"], "rationale": "Fallback"}

    db.save_plan(session_id, 0, plan.get("steps", []), str(plan.get("rationale", "")), False)
    return plan, 0


async def critique_plan(
    session_id: str,
    plan: Dict[str, Any],
    plan_id: int,
    round_num: int,
    previous: List[str],
) -> List[Dict[str, Any]]:
    context = "\nPrevious:\n" + "\n".join(previous) if previous else ""
    results = []
    for role_key, role_name in ROLES.items():
        db.log_event(session_id, "thought", role_name, f"Reviewing plan v{round_num}")
        prompt = f"Role: {role_name}. Review plan: {json.dumps(plan)} {context}. Output JSON with 'quality_score', 'concerns' (list), and 'content' (detailed feedback)."
        content = await call_llm(
            session_id, MODELS[role_key], role_name, [{"role": "user", "content": prompt}]
        )
        try:
            parsed = json.loads(content.strip())
            quality = float(parsed.get("quality_score", 0.7))
            concerns = parsed.get("concerns", [])
            if not isinstance(concerns, list):
                concerns = [str(concerns)]
        except:
            quality, concerns = 0.7, ["Parse error"]

        db.log_event(
            session_id,
            "critique",
            role_name,
            content,
            {"quality_score": quality, "concerns": concerns},
        )
        results.append(
            {"role": role_name, "quality_score": quality, "concerns": concerns, "content": content}
        )
    return results


async def synthesize(
    session_id: str, critiques: List[Dict[str, Any]], round_num: int, plan_id: int
) -> Dict[str, Any]:
    avg_quality = sum(c["quality_score"] for c in critiques) / len(critiques)
    concerns = []
    for c in critiques:
        c_concerns = c.get("concerns", [])
        if isinstance(c_concerns, list):
            concerns.extend(c_concerns)

    db.log_event(session_id, "thought", "Refiner", "Synthesizing all critiques into a consensus.")
    prompt = f"Synthesize {len(critiques)} critiques. Avg Quality: {avg_quality}. Output JSON with 'consensus' (0-1) and 'top_concerns' (list)."
    content = await call_llm(
        session_id, MODELS["refiner"], "refiner", [{"role": "user", "content": prompt}]
    )
    try:
        synthesis = json.loads(content.strip())
    except:
        synthesis = {"consensus": avg_quality, "top_concerns": concerns[:3]}

    db.log_event(
        session_id, "synthesis", "Refiner", content, {"consensus": synthesis.get("consensus")}
    )
    return synthesis


async def refine_plan(
    session_id: str, plan: Dict[str, Any], synthesis: Dict[str, Any], round_num: int
) -> Tuple[Dict[str, Any], int]:
    db.log_event(
        session_id, "thought", "Refiner", "Refining the plan based on consensus and concerns."
    )
    prompt = f"Improve plan: {json.dumps(plan)} addressing: {json.dumps(synthesis.get('top_concerns'))}. Output JSON."
    content = await call_llm(
        session_id, MODELS["refiner"], "refiner", [{"role": "user", "content": prompt}]
    )
    try:
        refined = json.loads(content.strip())
    except:
        refined = plan

    db.save_plan(
        session_id, round_num, refined.get("steps", []), str(refined.get("rationale", "")), False
    )
    return refined, 0


async def execute_step_real(session_id: str, step: Any) -> str:
    if isinstance(step, dict) and "tool" in step:
        tool_name = str(step["tool"])
        params = step.get("params", {})
        if not isinstance(params, dict):
            params = {}

        db.log_event(
            session_id, "tool_call", "Executor", f"Executing {tool_name}", {"params": params}
        )
        result = await tool_executor.execute_tool(tool_name, params)

        if result.success:
            db.log_event(
                session_id, "tool_output", "Executor", str(result.result), {"status": "success"}
            )
            return str(result.result)

        db.log_event(session_id, "error", "Executor", f"Tool {tool_name} failed: {result.error}")
        raise Exception(result.error or "Tool failed")

    db.log_event(session_id, "thought", "Executor", f"Executing manual step: {step}")
    return await call_llm(
        session_id, MODELS["planner"], "planner", [{"role": "user", "content": f"Execute: {step}"}]
    )


async def execute_with_healing(
    session_id: str,
    plan: Dict[str, Any],
    plan_id: int,
) -> Dict[str, Any]:
    steps = plan.get("steps", [])
    if not isinstance(steps, list):
        steps = []
    results = {"completed": [], "failed": [], "needs_refine": False}

    for i, step in enumerate(steps):
        start = datetime.now()
        try:
            res = await execute_step_real(session_id, step)
            results["completed"].append(step)
        except Exception as e:
            err = str(e)
            results["failed"].append(step)
            diag = healer.diagnose_failure(str(step), err, {"round": plan.get("round_num", 0)})
            db.log_event(
                session_id,
                "error",
                "VIGIL",
                f"Step failed: {err}. Diagnosis: {diag['repair_strategy']}",
            )
            if diag["severity"] == "high":
                results["needs_refine"] = True
                return results
    return results


async def run_system(task: str, session_id: Optional[str] = None):
    try:
        session_id = db.create_session(task, session_id)

        plan, plan_id = await generate_plan(session_id, task)

        round_num = 0
        all_critiques_text: List[str] = []
        prev_consensus = 0.0

        while round_num < 3:
            round_num += 1
            critiques = await critique_plan(
                session_id, plan, plan_id, round_num, all_critiques_text
            )
            for c in critiques:
                all_critiques_text.append(f"[{c['role']}] {c['content'][:100]}")

            synthesis = await synthesize(session_id, critiques, round_num, plan_id)
            consensus = float(synthesis.get("consensus", 0.0))

            if consensus > 0.8:
                db.log_event(session_id, "info", "System", f"Consensus reached: {consensus:.2f}")
                break
            plan, plan_id = await refine_plan(session_id, plan, synthesis, round_num)
            prev_consensus = consensus

        plan["round_num"] = round_num
        db.save_plan(session_id, round_num, plan.get("steps", []), "Finalized plan", True)

        exec_result = await execute_with_healing(session_id, plan, plan_id)

        status = "completed" if not exec_result["failed"] else "failed"
        db.update_session_status(session_id, status)
        db.log_event(
            session_id,
            "info",
            "System",
            f"Task {status}. Steps: {len(exec_result['completed'])}/{len(plan.get('steps', []))}",
        )
        return {"plan": plan}
    except Exception as e:
        if session_id:
            db.log_event(session_id, "error", "System", f"System crash: {str(e)}")
            db.update_session_status(session_id, "failed")
        raise e


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python working_planner.py 'task' [session_id]")
    else:
        task = sys.argv[1]
        session_id = sys.argv[2] if len(sys.argv) > 2 else None
        asyncio.run(run_system(task, session_id))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python working_planner.py 'task'")
    else:
        asyncio.run(run_system(" ".join(sys.argv[1:])))
