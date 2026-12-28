from agent.workflow_state import WorkflowState
from db.crud import (
    cancel_bill_session,
    create_bill_session,
    expire_stale_sessions,
    get_active_session,
    update_bill_session,
)
from db.models import BillSessions
from sqlalchemy.orm import Session


def load_state(row: BillSessions) -> WorkflowState:
    return WorkflowState.from_json(row.state_json)


def save_state(session: Session, row: BillSessions, state: WorkflowState, stage: str | None = None) -> BillSessions:
    kwargs = {"state_json": state.to_json()}
    if stage:
        kwargs["stage"] = stage
    return update_bill_session(session, row, **kwargs)


def active(session: Session, guild_id: int, channel_id: int) -> BillSessions | None:
    return get_active_session(session, str(guild_id), str(channel_id))


def start(
    session: Session,
    *,
    guild_id: int,
    channel_id: int,
    initiator_id: int,
    state: WorkflowState,
    stage: str = "parse",
) -> BillSessions:
    return create_bill_session(
        session,
        guild_id=str(guild_id),
        channel_id=str(channel_id),
        initiator_discord_id=str(initiator_id),
        state_json=state.to_json(),
        stage=stage,
    )


def cancel(session: Session, row: BillSessions) -> None:
    cancel_bill_session(session, row)


def finish(session: Session, row: BillSessions, state: WorkflowState) -> None:
    update_bill_session(session, row, status="done", stage="done", state_json=state.to_json())


def expire_old(session: Session, ttl_hours: float) -> int:
    return expire_stale_sessions(session, ttl_hours)