from datetime import datetime, timezone

from agent.workflow_state import WorkflowState
from discord_bot.config import BILL_ROSTER_TIMEOUT_SECONDS


def _deadline(state: WorkflowState) -> datetime | None:
    if not state.roster_deadline_iso:
        return None
    return datetime.fromisoformat(state.roster_deadline_iso)


def roster_expired(state: WorkflowState) -> bool:
    end = _deadline(state)
    return end is not None and datetime.now(timezone.utc) >= end


def seconds_until_deadline(state: WorkflowState) -> float:
    end = _deadline(state)
    if not end:
        return float(BILL_ROSTER_TIMEOUT_SECONDS)
    return max(0.0, (end - datetime.now(timezone.utc)).total_seconds())


def new_roster_deadline() -> str:
    end = datetime.now(timezone.utc).timestamp() + BILL_ROSTER_TIMEOUT_SECONDS
    return datetime.fromtimestamp(end, tz=timezone.utc).isoformat()


def mention_prompt(paid_name: str) -> str:
    mins = BILL_ROSTER_TIMEOUT_SECONDS // 60
    return (
        f"Bill received. **{paid_name}** paid.\n\n"
        f"**Reply in this channel** with `@mentions` of everyone on this bill.\n"
        f"You have **{mins} minutes** to mention participants and confirm the roster, or this session ends."
    )