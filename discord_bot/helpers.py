from pathlib import Path

import discord
from sqlalchemy.orm import Session

from db.crud import get_group_member_ids, get_people_id_for_discord
from discord_bot.config import BILL_DATA_DIR


async def download_bill_image(attachment: discord.Attachment, guild_id: int) -> str:
    dest_dir = BILL_DATA_DIR / str(guild_id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / attachment.filename
    await attachment.save(path)
    return str(path)


def require_linked(db: Session, *members: discord.Member) -> tuple[list[int], str | None]:
    ids = []
    for member in members:
        if member is None:
            continue
        pid = get_people_id_for_discord(db, str(member.id))
        if pid is None:
            return [], f"{member.display_name} is not linked. Use `/link` first."
        ids.append(pid)
    return ids, None


def resolve_member_ids(
    db: Session,
    guild_id: int,
    paid_by: discord.Member,
    group: str | None,
    extra_members: list[discord.Member | None],
) -> tuple[list[int], int, str | None]:
    paid_ids, err = require_linked(db, paid_by)
    if err:
        return [], 0, err
    paid_people_id = paid_ids[0]
    if group:
        try:
            member_ids = get_group_member_ids(db, group, guild_id=str(guild_id))
        except ValueError as exc:
            return [], 0, str(exc)
    else:
        member_ids, err = require_linked(db, paid_by, *[m for m in extra_members if m])
        if err:
            return [], 0, err
        member_ids = list(dict.fromkeys(member_ids))
    if paid_people_id not in member_ids:
        member_ids.append(paid_people_id)
    if len(member_ids) < 1:
        return [], 0, "Need a group or at least one linked participant."
    return member_ids, paid_people_id, None