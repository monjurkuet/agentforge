"""Plan tracking system that links JSON files to PostgreSQL execution data."""

import asyncio
import json
import os
from datetime import datetime
from typing import Dict, Any, Optional, List
from pathlib import Path

from ..postgresql.client import get_pg_client, ensure_pg_connection
import asyncpg
import uuid


class PlanTracker:
    """Manages the link between plan files and PostgreSQL execution data."""

    def __init__(self, plans_dir: str = "plans"):
        self.plans_dir = Path(plans_dir)
        self.active_dir = self.plans_dir / "active"
        self.archived_dir = self.plans_dir / "archived"
        self.templates_dir = self.plans_dir / "templates"

    async def load_plan(self, plan_id: str) -> Optional[Dict[str, Any]]:
        """Load a plan from file by ID."""
        active_path = self.active_dir / f"{plan_id}.json"
        if active_path.exists():
            with open(active_path, "r") as f:
                return json.load(f)

        for archive_dir in self.archived_dir.glob("*/"):
            if archive_dir.is_dir():
                archive_path = archive_dir / f"{plan_id}.json"
                if archive_path.exists():
                    with open(archive_path, "r") as f:
                        return json.load(f)

        return None

    async def save_plan(self, plan: Dict[str, Any]) -> bool:
        """Save a plan to the appropriate directory based on status."""
        plan_id = plan.get("id")
        if not plan_id:
            raise ValueError("Plan must have an 'id' field")

        status = plan.get("status", "draft")
        if status in ["active", "in_progress"]:
            plan_path = self.active_dir / f"{plan_id}.json"
        else:
            date_str = datetime.now().strftime("%Y-%m")
            archive_dir = self.archived_dir / date_str
            archive_dir.mkdir(parents=True, exist_ok=True)
            plan_path = archive_dir / f"{plan_id}.json"

        # Create a copy to modify for JSON serialization
        plan_to_save = plan.copy()

        # Convert datetime objects to ISO format strings for JSON serialization
        if "created_at" in plan_to_save and isinstance(plan_to_save["created_at"], datetime):
            plan_to_save["created_at"] = plan_to_save["created_at"].isoformat()
        if "updated_at" in plan_to_save and isinstance(plan_to_save["updated_at"], datetime):
            plan_to_save["updated_at"] = plan_to_save["updated_at"].isoformat()

        with open(plan_path, "w") as f:
            json.dump(plan_to_save, f, indent=2)

        return True

    async def sync_plan_to_postgresql(self, plan: Dict[str, Any]) -> bool:
        """Sync plan metadata to PostgreSQL."""
        await ensure_pg_connection()
        pg = await get_pg_client()

        plan_id = plan["id"]

        # Check if plan_id exists using the correct column name
        existing_meta = await pg.fetchrow(
            "SELECT id, plan_id FROM plans_meta WHERE plan_id = $1", plan_id
        )

        plan_meta = {
            "plan_id": plan_id,
            "plan_file_path": str(self.active_dir / f"{plan_id}.json"),
            "title": plan.get("title", ""),
            "version": plan.get("version", "1.0"),
            "status": plan.get("status", "draft"),
            "created_at": plan["created_at"]
            if "created_at" in plan and isinstance(plan["created_at"], datetime)
            else (
                datetime.fromisoformat(plan["created_at"])
                if "created_at" in plan and isinstance(plan["created_at"], str)
                else datetime.now()
            ),
            "updated_at": plan["updated_at"]
            if "updated_at" in plan and isinstance(plan["updated_at"], datetime)
            else (
                datetime.fromisoformat(plan["updated_at"])
                if "updated_at" in plan and isinstance(plan["updated_at"], str)
                else datetime.now()
            ),
            "author": plan.get("metadata", {}).get("author", ""),
            "priority": plan.get("metadata", {}).get("priority", "medium"),
            "category": plan.get("metadata", {}).get("category", ""),
            "metadata": json.dumps(
                plan.get("metadata", {})
            ),  # Ensure it's JSON string for pg.execute
        }

        if existing_meta:
            # Update existing record
            await pg.execute(
                """
                UPDATE plans_meta
                SET plan_file_path = $1, title = $2, version = $3, status = $4,
                updated_at = NOW(), author = $5, priority = $6, category = $7, metadata = $8
                WHERE plan_id = $9
                """,
                plan_meta["plan_file_path"],
                plan_meta["title"],
                plan_meta["version"],
                plan_meta["status"],
                plan_meta["author"],
                plan_meta["priority"],
                plan_meta["category"],
                plan_meta["metadata"],  # Pass JSON string
                plan_id,
            )
        else:
            # Create new record
            await pg.execute(
                """
                INSERT INTO plans_meta (
                    plan_id, plan_file_path, title, version, status,
                    created_at, updated_at, author, priority, category, metadata
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                """,
                plan_meta["plan_id"],
                plan_meta["plan_file_path"],
                plan_meta["title"],
                plan_meta["version"],
                plan_meta["status"],
                plan_meta["created_at"],
                plan_meta["updated_at"],
                plan_meta["author"],
                plan_meta["priority"],
                plan_meta["category"],
                plan_meta["metadata"],  # Pass JSON string
            )

        return True

    async def start_plan_execution(self, plan_id: str) -> bool:
        """Start executing a plan and track it in PostgreSQL."""
        plan = await self.load_plan(plan_id)
        if not plan:
            raise ValueError(f"Plan {plan_id} not found")

        await self.sync_plan_to_postgresql(plan)

        # Update plan file status
        plan["status"] = "in_progress"
        plan["updated_at"] = datetime.now()  # Keep as datetime object for internal use
        await self.save_plan(plan)

        pg = await get_pg_client()
        for phase in plan.get("phases", []):
            for task in phase.get("tasks", []):
                # Check if task already exists for this plan
                existing_task = await pg.fetchrow(
                    "SELECT id FROM plan_executions WHERE plan_id = $1 AND task_id = $2",
                    plan_id,
                    task["id"],
                )

                if not existing_task:
                    await pg.execute(
                        """
                        INSERT INTO plan_executions (
                            plan_id, phase_name, task_id, task_name, agent,
                            status, estimated_duration, logs
                        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                        """,
                        plan_id,
                        phase.get("name", ""),
                        task["id"],
                        task["name"],
                        task.get("agent", "executor"),
                        task.get("status", "pending"),
                        task.get("estimated_duration", 0),
                        json.dumps([]),  # Logs start as empty JSONB array (pass JSON string)
                    )
        return True

    async def update_task_status(
        self, plan_id: str, task_id: str, status: str, error_message: Optional[str] = None
    ) -> bool:
        """Update the status of a specific task."""
        await ensure_pg_connection()
        pg = await get_pg_client()

        record = await pg.fetchrow(
            "SELECT id, status, started_at FROM plan_executions WHERE plan_id = $1 AND task_id = $2",
            plan_id,
            task_id,
        )

        if not record:
            raise ValueError(f"Task {task_id} not found for plan {plan_id}")

        update_data = {"status": status}
        now = datetime.now()

        if status == "in_progress" and record["status"] != "in_progress":
            update_data["started_at"] = now
        elif status in ["completed", "failed", "skipped"]:
            update_data["completed_at"] = now
            if record["started_at"]:
                start_time = record["started_at"]
                actual_duration = int((now - start_time).total_seconds())
                update_data["actual_duration"] = actual_duration

        if error_message:
            update_data["error_message"] = error_message

        # Build SET clause dynamically
        set_clauses = []
        args = []
        param_counter = 1
        for key, value in update_data.items():
            set_clauses.append(f"{key} = ${param_counter}")
            args.append(value)
            param_counter += 1

        # Manually add updated_at to ensure it's set
        set_clauses.append(f"updated_at = NOW()")

        args.extend([plan_id, task_id])

        await pg.execute(
            f"""
            UPDATE plan_executions
            SET {", ".join(set_clauses)}
            WHERE plan_id = ${param_counter} AND task_id = ${param_counter + 1}
            """,
            *args,
        )
        return True

    async def log_execution(
        self,
        plan_id: str,
        task_id: str,
        agent_name: str,  # Renamed from 'agent' to avoid clash with asyncpg keyword
        message: str,
        log_level: str = "info",
        context: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Log an execution event to PostgreSQL."""
        await ensure_pg_connection()
        pg = await get_pg_client()

        # Fetch phase_name from plan_executions
        execution_record = await pg.fetchrow(
            "SELECT phase_name FROM plan_executions WHERE plan_id = $1 AND task_id = $2",
            plan_id,
            task_id,
        )
        phase_name = execution_record["phase_name"] if execution_record else ""

        log_entry = {
            "plan_id": plan_id,
            "phase_name": phase_name,
            "task_id": task_id,
            "agent": agent_name,
            "log_level": log_level,
            "message": message,
            "timestamp": datetime.now(),
            "context": context or {},
        }

        await pg.execute(
            """
            INSERT INTO execution_logs (
                plan_id, phase_name, task_id, agent, log_level, message, timestamp, context
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            """,
            log_entry["plan_id"],
            log_entry["phase_name"],
            log_entry["task_id"],
            log_entry["agent"],
            log_entry["log_level"],
            log_entry["message"],
            log_entry["timestamp"],
            json.dumps(log_entry["context"]),  # Pass dict as JSON string for JSONB
        )
        return True

    async def get_plan_status(self, plan_id: str) -> Dict[str, Any]:
        """Get the current status of a plan from PostgreSQL."""
        await ensure_pg_connection()
        pg = await get_pg_client()

        meta = await pg.fetchrow(
            "SELECT title, status, updated_at FROM plans_meta WHERE plan_id = $1", plan_id
        )

        if not meta:
            return {"error": "Plan not found in PostgreSQL"}

        executions = await pg.fetch(
            "SELECT status FROM plan_executions WHERE plan_id = $1", plan_id
        )

        total_tasks = len(executions)
        completed_tasks = len([e for e in executions if e["status"] == "completed"])
        failed_tasks = len([e for e in executions if e["status"] == "failed"])

        return {
            "plan_id": plan_id,
            "title": meta["title"],
            "status": meta["status"],
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "failed_tasks": failed_tasks,
            "progress": (completed_tasks / total_tasks * 100) if total_tasks > 0 else 0,
            "last_updated": meta["updated_at"].isoformat(),
        }


# Global tracker instance
_plan_tracker: Optional[PlanTracker] = None


async def get_plan_tracker() -> PlanTracker:
    """Get or create the global plan tracker."""
    global _plan_tracker
    if _plan_tracker is None:
        _plan_tracker = PlanTracker()
    return _plan_tracker
