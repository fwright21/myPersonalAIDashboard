"""
Read-only access to AgentClinic database for AIBriefing.
Replaces HTTP polling — direct SQLite reads from agentclinic.db.

No writes — AIBriefing never modifies clinic data directly.
"""

import aiosqlite
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

CLINIC_DB_PATH = Path(__file__).parent.parent / "agentclinic-python" / "agentclinic.db"


async def get_todays_diagnosis_runs() -> List[Dict[str, Any]]:
    """Get all diagnosis runs from today."""
    today = datetime.now().date()
    async with aiosqlite.connect(CLINIC_DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT dr.*, a.name as ailment_name, t.name as therapy_name, ag.name as agent_name
               FROM diagnosis_runs dr
               LEFT JOIN ailments a ON dr.ailment_id = a.id
               LEFT JOIN therapies t ON dr.therapy_id = t.id
               LEFT JOIN agents ag ON dr.agent_id = ag.id
               WHERE DATE(dr.created_at) = ?
               ORDER BY dr.created_at DESC""",
            (today.isoformat(),),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def get_agent_health_trends(days: int = 7) -> List[Dict[str, Any]]:
    """Get failure counts by agent over the last N days."""
    cutoff = (datetime.now() - timedelta(days=days)).date()
    async with aiosqlite.connect(CLINIC_DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT ag.name as agent_name, COUNT(dr.id) as failure_count, dr.failure_type
               FROM diagnosis_runs dr
               JOIN agents ag ON dr.agent_id = ag.id
               WHERE DATE(dr.created_at) >= ?
               GROUP BY ag.name, dr.failure_type
               ORDER BY failure_count DESC""",
            (cutoff.isoformat(),),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def get_failure_type_breakdown(days: int = 7) -> Dict[str, int]:
    """Get count of each failure type over the last N days."""
    cutoff = (datetime.now() - timedelta(days=days)).date()
    async with aiosqlite.connect(CLINIC_DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT failure_type, COUNT(*) as count
               FROM diagnosis_runs
               WHERE DATE(created_at) >= ? AND failure_type IS NOT NULL
               GROUP BY failure_type
               ORDER BY count DESC""",
            (cutoff.isoformat(),),
        ) as cursor:
            rows = await cursor.fetchall()
            return {row["failure_type"]: row["count"] for row in rows}


async def get_recent_diagnoses(days: int = 7) -> List[Dict[str, Any]]:
    """Get all diagnosis runs from the last N days with full details."""
    cutoff = (datetime.now() - timedelta(days=days)).date()
    async with aiosqlite.connect(CLINIC_DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT dr.*, a.name as ailment_name, t.name as therapy_name, ag.name as agent_name
               FROM diagnosis_runs dr
               LEFT JOIN ailments a ON dr.ailment_id = a.id
               LEFT JOIN therapies t ON dr.therapy_id = t.id
               LEFT JOIN agents ag ON dr.agent_id = ag.id
               WHERE DATE(dr.created_at) >= ?
               ORDER BY dr.created_at DESC""",
            (cutoff.isoformat(),),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def get_agent_by_name(agent_name: str) -> Optional[Dict[str, Any]]:
    """Get agent record by name."""
    async with aiosqlite.connect(CLINIC_DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM agents WHERE name = ?", (agent_name,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def get_ailment_by_name(ailment_name: str) -> Optional[Dict[str, Any]]:
    """Get ailment record by name."""
    async with aiosqlite.connect(CLINIC_DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM ailments WHERE name = ?", (ailment_name,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None
