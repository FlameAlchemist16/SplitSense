import asyncio

import discord
from sqlalchemy.orm import Session

from agent.workflow_state import WorkflowState
from discord_bot import session_store as store
from discord_bot.auth import can_act_on_session
from discord_bot.formatters import embed_debt, embed_parsed, embed_split
from discord_bot.modals import ParseHintModal, SplitNotesModal
from discord_bot.workflow import commit_bill, final_debts, rerun_parse, run_debt_preview, run_parse, run_split
from db.models import BillSessions


class ConflictView(discord.ui.View):
    def __init__(self, bot, pending: dict, old_session_id: int):
        super().__init__(timeout=120)
        self.bot = bot
        self.pending = pending
        self.old_session_id = old_session_id

    async def _authorized(self, interaction: discord.Interaction, db: Session, row: BillSessions) -> bool:
        if str(interaction.user.id) != row.initiator_discord_id and not can_act_on_session(
            db, row, interaction.user.id
        ):
            await interaction.response.send_message("Only session participants can do this.")
            return False
        return True

    @discord.ui.button(label="Yes, cancel and start new", style=discord.ButtonStyle.danger)
    async def yes_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        db = self.bot.db_session()
        try:
            row = db.get(BillSessions, self.old_session_id)
            if not row or row.status != "active":
                await interaction.response.send_message("Session already ended.")
                return
            if not await self._authorized(interaction, db, row):
                return
            store.cancel(db, row)
            await interaction.response.defer()
            from discord_bot.split_flow import begin_split

            await begin_split(self.bot, interaction, self.pending)
        finally:
            db.close()

    @discord.ui.button(label="No, continue existing", style=discord.ButtonStyle.secondary)
    async def no_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("Keeping the current split. Run `/split start` again later.")
        self.stop()


class StageApprovalView(discord.ui.View):
    def __init__(self, bot, session_id: int, stage: str):
        super().__init__(timeout=3600)
        self.bot = bot
        self.session_id = session_id
        self.stage = stage

    def _db_row(self, db: Session) -> BillSessions | None:
        return db.get(BillSessions, self.session_id)

    async def _check(self, interaction: discord.Interaction) -> tuple[Session, BillSessions, WorkflowState] | None:
        db = self.bot.db_session()
        row = self._db_row(db)
        if not row or row.status != "active":
            await interaction.response.send_message("Session not active.")
            db.close()
            return None
        if not can_act_on_session(db, row, interaction.user.id):
            await interaction.response.send_message("Only linked participants can approve.")
            db.close()
            return None
        state = store.load_state(row)
        return db, row, state

    async def _post_stage(self, interaction: discord.Interaction, db, row, state: WorkflowState):
        name_by = self.bot.name_by_id(db)
        paid = name_by.get(state.paid_by_id, "?")
        if state.stage.value == "parse":
            embed = embed_parsed(state.parsed_bill)
            view = StageApprovalView(self.bot, row.id, "parse")
        elif state.stage.value == "split":
            embed = embed_split(state.split_result, paid)
            view = StageApprovalView(self.bot, row.id, "split")
        elif state.stage.value == "debt":
            embed = embed_debt(state.nets_preview or [], state.debt_preview or [])
            view = StageApprovalView(self.bot, row.id, "debt")
        else:
            embed = discord.Embed(title="Bill saved", description=f"Bill #{state.committed_bill_id}")
            view = None
        store.save_state(db, row, state, stage=state.stage.value)
        await interaction.followup.send(embed=embed, view=view)

    @discord.ui.button(label="Approve", style=discord.ButtonStyle.success)
    async def approve(self, interaction: discord.Interaction, button: discord.ui.Button):
        checked = await self._check(interaction)
        if not checked:
            return
        db, row, state = checked
        await interaction.response.defer()
        try:
            if self.stage == "parse":
                state = await asyncio.to_thread(run_split, db, state)
                store.save_state(db, row, state, stage="split")
            elif self.stage == "split":
                state = await asyncio.to_thread(
                    run_debt_preview,
                    db,
                    state,
                    guild_id=row.guild_id,
                    channel_id=row.channel_id,
                )
                store.save_state(db, row, state, stage="debt")
            elif self.stage == "debt":
                state = commit_bill(
                    db,
                    state,
                    guild_id=row.guild_id,
                    channel_id=row.channel_id,
                    discord_message_id=None,
                )
                store.finish(db, row, state)
                payments = final_debts(db, guild_id=row.guild_id, channel_id=row.channel_id)
                embed = discord.Embed(
                    title="Saved",
                    description=f"Bill #{state.committed_bill_id}",
                )
                if payments:
                    embed.add_field(
                        name="Debts",
                        value="\n".join(
                            f"{p['from_name']} → {p['to_name']}: {p['amount']:.2f}" for p in payments[:8]
                        ),
                    )
                await interaction.followup.send(embed=embed)
                db.close()
                return
            await self._post_stage(interaction, db, row, state)
        finally:
            db.close()

    @discord.ui.button(label="Revise", style=discord.ButtonStyle.primary)
    async def revise(self, interaction: discord.Interaction, button: discord.ui.Button):
        checked = await self._check(interaction)
        if not checked:
            return
        db, row, state = checked
        if self.stage == "parse":

            async def on_hint(inter, hint):
                await inter.response.defer()
                state = rerun_parse(state, hint)
                store.save_state(db, row, state, stage="parse")
                await inter.followup.send(embed=embed_parsed(state.parsed_bill), view=StageApprovalView(self.bot, row.id, "parse"))
                db.close()

            await interaction.response.send_modal(ParseHintModal(on_hint))
            return
        if self.stage in ("split", "debt"):

            async def on_notes(inter, notes):
                await inter.response.defer()
                state.notes = notes
                state = await asyncio.to_thread(run_split, db, state)
                store.save_state(db, row, state, stage="split")
                paid = self.bot.name_by_id(db).get(state.paid_by_id, "?")
                await inter.followup.send(
                    embed=embed_split(state.split_result, paid),
                    view=StageApprovalView(self.bot, row.id, "split"),
                )
                db.close()

            await interaction.response.send_modal(SplitNotesModal(state.notes, on_notes))
            return
        await interaction.response.send_message("Nothing to revise here.")
        db.close()

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        checked = await self._check(interaction)
        if not checked:
            return
        db, row, _ = checked
        store.cancel(db, row)
        await interaction.response.send_message("Split cancelled.")
        db.close()
        self.stop()