import discord

from agent.workflow_state import Stage, WorkflowState
from db.crud import get_people_id_for_discord
from db.models import BillSessions
from discord_bot import session_store as store
from discord_bot.config import BILL_ROSTER_TIMEOUT_SECONDS
from discord_bot.formatters import embed_roster_confirmation
from discord_bot.roster_utils import roster_expired, seconds_until_deadline


def build_unlinked_embed(unlinked: list[discord.Member]) -> discord.Embed:
    lines = "\n".join(f"• {m.mention} — run **`/link`** then mention them again" for m in unlinked)
    return discord.Embed(
        title="Cannot continue — profiles not linked",
        description=lines + "\n\n_Process paused until everyone above is linked._",
        color=discord.Color.red(),
    )


async def expire_session_if_needed(bot, db, row: BillSessions) -> bool:
    state = store.load_state(row)
    if not roster_expired(state):
        return False
    store.cancel(db, row)
    return True


async def handle_roster_mention(bot, message: discord.Message) -> None:
    if message.author.bot or not message.guild:
        return
    db = bot.db_session()
    try:
        row = store.active(db, message.guild.id, message.channel.id)
        if not row or row.status != "active" or row.stage != "roster":
            return
        state = store.load_state(row)
        if await expire_session_if_needed(bot, db, row):
            await message.channel.send(
                f"{message.author.mention} Split session expired ({BILL_ROSTER_TIMEOUT_SECONDS // 60} min). Run `/split start` again."
            )
            return
        if state.roster_submitted and state.member_ids:
            return
        if str(message.author.id) != row.initiator_discord_id:
            return

        users = [m for m in message.mentions if not m.bot]
        if not users:
            await message.reply("Include at least one `@member` on this bill.", mention_author=False)
            return

        unlinked = []
        member_ids = []
        for user in users:
            pid = get_people_id_for_discord(db, str(user.id))
            if pid is None:
                unlinked.append(user)
            else:
                member_ids.append(pid)
        if unlinked:
            await message.reply(embed=build_unlinked_embed(unlinked), mention_author=False)
            return

        member_ids = list(dict.fromkeys(member_ids))
        if state.paid_by_id not in member_ids:
            member_ids.append(state.paid_by_id)
        state.member_ids = member_ids
        state.roster_submitted = True
        state.stage = Stage.ROSTER
        store.save_state(db, row, state, stage="roster")

        from discord_bot.roster_views import RosterConfirmView

        view_timeout = min(3600.0, seconds_until_deadline(state))
        await message.channel.send(
            embed=embed_roster_confirmation(db, member_ids, state.paid_by_id),
            view=RosterConfirmView(bot, row.id, timeout=view_timeout),
        )
    finally:
        db.close()