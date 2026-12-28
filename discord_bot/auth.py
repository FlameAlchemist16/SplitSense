from sqlalchemy.orm import Session

from db.crud import get_people_id_for_discord
from db.models import BillSessions


def user_people_id(db: Session, discord_user_id: int) -> int | None:
    return get_people_id_for_discord(db, str(discord_user_id))


def session_participant_ids(state_json: str) -> list[int]:
    from agent.workflow_state import WorkflowState

    return WorkflowState.from_json(state_json).member_ids


def can_act_on_session(db: Session, session: BillSessions, discord_user_id: int) -> bool:
    if str(discord_user_id) == session.initiator_discord_id:
        return True
    member_ids = session_participant_ids(session.state_json)
    if not member_ids:
        return False
    pid = user_people_id(db, discord_user_id)
    return pid is not None and pid in member_ids