import discord

from agent.workflow_state import Stage, WorkflowState
from discord_bot import session_store as store
from discord_bot.roster_utils import mention_prompt, new_roster_deadline
from discord_bot.views import ConflictView


async def handle_split_start(
    bot,
    interaction: discord.Interaction,
    *,
    pending: dict,
) -> None:
    db = bot.db_session()
    try:
        store.expire_old(db, bot.session_ttl_hours)
        active = store.active(db, pending["guild_id"], pending["channel_id"])
        if active:
            await interaction.response.send_message(
                "A split is already in progress in this channel. Cancel it and start a new one?",
                view=ConflictView(bot, pending, active.id),
                ephemeral=True,
            )
            return
        await interaction.response.defer()
        await begin_split(bot, interaction, pending)
    finally:
        db.close()


async def begin_split(bot, interaction: discord.Interaction, pending: dict) -> None:
    db = bot.db_session()
    try:
        state = WorkflowState(
            image_path=pending["image_path"],
            member_ids=[],
            paid_by_id=pending["paid_by_id"],
            notes=pending.get("notes") or "",
            stage=Stage.ROSTER,
            roster_deadline_iso=new_roster_deadline(),
            roster_submitted=False,
        )
        store.start(
            db,
            guild_id=pending["guild_id"],
            channel_id=pending["channel_id"],
            initiator_id=pending["initiator_id"],
            state=state,
            stage="roster",
        )
        await interaction.followup.send(mention_prompt(pending.get("paid_by_name", "payer")))
    finally:
        db.close()