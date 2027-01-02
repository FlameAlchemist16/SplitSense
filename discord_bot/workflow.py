import json

from sqlalchemy.orm import Session

from agent.tools.bill_parser import parse_bill, structure_bill_with_llm, extract_text_from_image
from agent.tools.debt_simplifier import simplify_debts
from agent.tools.split_engine import calculate_split
from agent.workflow_state import Stage, WorkflowState
from db.crud import (
    compute_nets,
    compute_nets_with_pending_bill,
    fetch_people_metadata,
    get_or_create_group,
    insert_bill,
    insert_splits,
)


def bill_total(bill_data: dict, splits: list[dict]) -> float:
    validation = bill_data.get("total_validation") or {}
    total = validation.get("calculated_total")
    if total is None:
        total = sum(item.get("price") or 0 for item in bill_data.get("item_details") or [])
    if total is None:
        total = sum(split.get("amount_owed") or 0 for split in splits)
    return round(float(total), 2)


def run_parse(state: WorkflowState) -> WorkflowState:
    state.parsed_bill = parse_bill(state.image_path)
    state.stage = Stage.PARSE
    return state


def rerun_parse(state: WorkflowState, hint: str = "") -> WorkflowState:
    ocr = extract_text_from_image(state.image_path)
    if hint:
        ocr["text"] = f"{ocr.get('text', '')} USER_HINT: {hint}"
    state.parsed_bill = structure_bill_with_llm(ocr)
    return state


def run_split(db: Session, state: WorkflowState) -> WorkflowState:
    people = fetch_people_metadata(state.member_ids, db)
    state.split_result = calculate_split(state.parsed_bill, people, user_prompt=state.notes or "")
    state.stage = Stage.SPLIT
    return state


def run_debt_preview(
    db: Session,
    state: WorkflowState,
    *,
    guild_id: str | None = None,
    channel_id: str | None = None,
) -> WorkflowState:
    splits = state.split_result.get("splits") or []
    total = bill_total(state.parsed_bill, splits)
    state.nets_preview = compute_nets_with_pending_bill(
        db,
        paid_by_id=state.paid_by_id,
        total=total,
        splits=splits,
        guild_id=guild_id,
        channel_id=channel_id,
    )
    state.debt_preview = simplify_debts(state.nets_preview)
    state.stage = Stage.DEBT
    return state


def commit_bill(
    db: Session,
    state: WorkflowState,
    *,
    guild_id: str,
    channel_id: str,
    discord_message_id: str | None,
) -> WorkflowState:
    splits = state.split_result.get("splits") or []
    total = bill_total(state.parsed_bill, splits)
    group_id = None
    if state.group_name:
        group = get_or_create_group(db, state.group_name, state.member_ids, guild_id=guild_id)
        group_id = group.id
    bill = insert_bill(
        db,
        image_url=state.image_path,
        total=total,
        paid_by_id=state.paid_by_id,
        raw_json=json.dumps(state.parsed_bill),
        currency=state.currency,
        group_id=group_id,
        notes=state.notes or None,
        guild_id=guild_id,
        channel_id=channel_id,
        discord_message_id=discord_message_id,
    )
    insert_splits(db, bill.id, splits)
    state.committed_bill_id = bill.id
    state.stage = Stage.DONE
    return state


def final_debts(db: Session, *, guild_id: str | None = None, channel_id: str | None = None):
    return simplify_debts(compute_nets(db, guild_id=guild_id, channel_id=channel_id))