import json
from datetime import datetime
from sqlalchemy.orm import Session

from database import engine
from database import Remedy as BaseRemedy

Remedy = BaseRemedy


def get_pending_remedies():
    session = Session(engine)
    try:
        results = (
            session.query(Remedy)
            .filter(Remedy.status.in_(["PENDING", "NEEDS_CONTEXT"]))
            .order_by(Remedy.created_at.desc())
            .all()
        )
        return [
            {
                "id": r.id,
                "diagnosis_id": r.diagnosis_id,
                "agent_name": r.agent_name,
                "session_type": r.session_type,
                "ailment": r.ailment,
                "therapy": r.therapy,
                "treatment_steps": json.loads(r.treatment_steps),
                "status": r.status,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in results
        ]
    finally:
        session.close()


def get_remedy(remedy_id: int):
    session = Session(engine)
    try:
        r = session.query(Remedy).filter_by(id=remedy_id).first()
        if not r:
            return None
        return {
            "id": r.id,
            "diagnosis_id": r.diagnosis_id,
            "agent_name": r.agent_name,
            "session_type": r.session_type,
            "ailment": r.ailment,
            "therapy": r.therapy,
            "treatment_steps": json.loads(r.treatment_steps),
            "status": r.status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
            "reviewed_by": r.reviewed_by,
        }
    finally:
        session.close()


def update_remedy_status(remedy_id: int, status: str, reviewed_by: str = "human"):
    session = Session(engine)
    try:
        r = session.query(Remedy).filter_by(id=remedy_id).first()
        if not r:
            return False
        r.status = status
        r.reviewed_at = datetime.now()
        r.reviewed_by = reviewed_by
        session.commit()
        return True
    finally:
        session.close()


def add_remedy(
    diagnosis_id: int,
    agent_name: str,
    session_type: str,
    ailment: str,
    therapy: str,
    treatment_steps: list[str],
):
    session = Session(engine)
    try:
        remedy = Remedy(
            diagnosis_id=diagnosis_id,
            agent_name=agent_name,
            session_type=session_type,
            ailment=ailment,
            therapy=therapy,
            treatment_steps=json.dumps(treatment_steps),
            status="PENDING",
        )
        session.add(remedy)
        session.commit()
        return remedy.id
    finally:
        session.close()


def update_remedy_context(remedy_id: int, context_data: dict) -> bool:
    """Save staff context for a NEEDS_CONTEXT remedy and advance it to PENDING."""
    session = Session(engine)
    try:
        r = session.query(Remedy).filter_by(id=remedy_id).first()
        if not r or r.status != "NEEDS_CONTEXT":
            return False
        r.treatment_steps = json.dumps(context_data)
        r.status = "PENDING"
        session.commit()
        return True
    finally:
        session.close()


def save_refinement_result(remedy_id: int, refinement: dict) -> bool:
    """Persist prompt refinement output into the remedy's treatment_steps."""
    session = Session(engine)
    try:
        r = session.query(Remedy).filter_by(id=remedy_id).first()
        if not r:
            return False
        steps = json.loads(r.treatment_steps) if r.treatment_steps else {}
        steps["refinement"] = {
            "root_cause": refinement.get("root_cause", ""),
            "refined_prompt": refinement.get("refined_prompt", ""),
            "changes_made": refinement.get("changes_made", []),
        }
        r.treatment_steps = json.dumps(steps)
        session.commit()
        return True
    finally:
        session.close()


def get_remedy_count():
    session = Session(engine)
    try:
        return session.query(Remedy).filter(Remedy.status.in_(["PENDING", "NEEDS_CONTEXT"])).count()
    finally:
        session.close()


def get_ailment_frequency(days: int = 7) -> dict:
    session = Session(engine)
    try:
        from datetime import timedelta
        from sqlalchemy import func

        cutoff = datetime.now() - timedelta(days=days)
        results = (
            session.query(Remedy.ailment, func.count(Remedy.id).label("count"))
            .filter(Remedy.created_at >= cutoff, Remedy.ailment != None)
            .group_by(Remedy.ailment)
            .order_by(func.count(Remedy.id).desc())
            .all()
        )
        return {r.ailment: r.count for r in results}
    finally:
        session.close()


def get_bot_frequency(days: int = 7) -> dict:
    session = Session(engine)
    try:
        from datetime import timedelta
        from sqlalchemy import func

        cutoff = datetime.now() - timedelta(days=days)
        results = (
            session.query(Remedy.agent_name, func.count(Remedy.id).label("count"))
            .filter(
                Remedy.created_at >= cutoff,
                Remedy.session_type == "bot",
            )
            .group_by(Remedy.agent_name)
            .order_by(func.count(Remedy.id).desc())
            .all()
        )
        return {r.agent_name: r.count for r in results}
    finally:
        session.close()


def get_recent_diagnoses(days: int = 1) -> list[dict]:
    session = Session(engine)
    try:
        from datetime import timedelta

        cutoff = datetime.now() - timedelta(days=days)
        results = (
            session.query(Remedy)
            .filter(
                Remedy.created_at >= cutoff,
            )
            .order_by(Remedy.created_at.desc())
            .all()
        )
        return [
            {
                "id": r.id,
                "diagnosis_id": r.diagnosis_id,
                "agent_name": r.agent_name,
                "session_type": r.session_type,
                "ailment": r.ailment,
                "therapy": r.therapy,
                "treatment_steps": json.loads(r.treatment_steps),
                "status": r.status,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in results
        ]
    finally:
        session.close()
