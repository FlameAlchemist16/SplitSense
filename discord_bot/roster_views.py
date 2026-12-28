import asyncio

import discord
from sqlalchemy.orm import Session

from agent.workflow_state import Stage, WorkflowState
from db.crud import get_people_id_for_discord
from db.models import BillSessions
from discord_bot import session_store as store
from discord_bot.auth import can_act_on_session
from discord_bot.formatters import embed_parsed, embed_roster_confirmation
from discord_bot.roster_utils import roster_expired
from discord_bot.modals import LinkModal
from discord_bot.views import StageApprovalView
from discord_bot.workflow import run_parse


class RosterConfirmView(discord.ui.View):
    def __init__(self, bot, session_id: int, *, timeout: float | None = 300):
        super().__init__(timeout=timeout)
        self.bot = bot
        self.session_id = session_id

    async def on_timeout(self):
        db = self.bot.db_session()
        try:
            row = db.get(BillSessions, self.session_id)
            if row and row.status == "active":
                store.cancel(db, row)
        finally:
            db.close()

    async def _session(
        self, interaction: discord.Interaction
    ) -> tuple[Session, BillSessions, WorkflowState] | None:
        db = self.bot.db_session()
        row = db.get(BillSessions, self.session_id)
        if not row or row.status != "active":
            await interaction.response.send_message("Session not active.", ephemeral=True)
            db.close()
            return None
        state = store.load_state(row)
        if roster_expired(state):
            store.cancel(db, row)
            await interaction.response.send_message(
                "Session expired. Run `/split start` again.", ephemeral=True
            )
            db.close()
            return None
        if not can_act_on_session(db, row, interaction.user.id):
            await interaction.response.send_message(
                "Only selected participants (or the session starter) can use this.",
                ephemeral=True,
            )
            db.close()
            return None
        return db, row, state

    @discord.ui.button(label="Confirm & parse bill", style=discord.ButtonStyle.success)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        checked = await self._session(interaction)
        if not checked:
            return
        db, row, state = checked
        if not state.member_ids or state.paid_by_id not in state.member_ids:
            await interaction.response.send_message("Invalid roster.", ephemeral=True)
            db.close()
            return
        await interaction.response.defer()
        try:
            state = await asyncio.to_thread(run_parse, state)
            state.stage = Stage.PARSE
            store.save_state(db, row, state, stage="parse")
            await interaction.followup.send(
                embed=embed_parsed(state.parsed_bill),
                view=StageApprovalView(self.bot, row.id, "parse"),
            )
        finally:
            db.close()
        self.stop()

    @discord.ui.button(label="Update my preferences", style=discord.ButtonStyle.primary)
    async def update_prefs(self, interaction: discord.Interaction, button: discord.ui.Button):
        db = self.bot.db_session()
        try:
            pid = get_people_id_for_discord(db, str(interaction.user.id))
        finally:
            db.close()
        if pid is None:
            await interaction.response.send_message("Run `/link` first.", ephemeral=True)
            return

        async def on_submit(inter, name, diet, drinks):
            from db.crud import upsert_discord_link

            diet = diet.strip().lower()
            if diet not in ("veg", "non_veg"):
                await inter.response.send_message("Diet must be veg or non_veg.", ephemeral=True)
                return
            drink_flag = drinks.strip().lower() in ("yes", "y", "true", "1")
            db = self.bot.db_session()
            try:
                upsert_discord_link(
                    db,
                    str(inter.user.id),
                    name=name.strip(),
                    diet_pref=diet,
                    drinks_alcohol=drink_flag,
                )
                await inter.response.send_message("Profile updated. Press **Refresh roster**.", ephemeral=True)
            finally:
                db.close()

        await interaction.response.send_modal(LinkModal(interaction.user.display_name, on_submit))

    @discord.ui.button(label="Refresh roster", style=discord.ButtonStyle.secondary)
    async def refresh(self, interaction: discord.Interaction, button: discord.ui.Button):
        checked = await self._session(interaction)
        if not checked:
            return
        db, row, state = checked
        embed = embed_roster_confirmation(db, state.member_ids, state.paid_by_id)
        await interaction.response.edit_message(embed=embed, view=self)
        db.close()

    @discord.ui.button(label="Re-mention participants", style=discord.ButtonStyle.secondary)
    async def remention(self, interaction: discord.Interaction, button: discord.ui.Button):
        db = self.bot.db_session()
        row = db.get(BillSessions, self.session_id)
        if not row or row.status != "active":
            await interaction.response.send_message("Session ended.", ephemeral=True)
            db.close()
            return
        if str(interaction.user.id) != row.initiator_discord_id:
            await interaction.response.send_message("Only the session starter can do this.", ephemeral=True)
            db.close()
            return
        state = store.load_state(row)
        if roster_expired(state):
            store.cancel(db, row)
            await interaction.response.send_message("Session expired.", ephemeral=True)
            db.close()
            return
        state.member_ids = []
        state.roster_submitted = False
        store.save_state(db, row, state, stage="roster")
        db.close()
        await interaction.response.send_message(
            "Send a new message with `@mentions` for everyone on the bill.",
            ephemeral=True,
        )

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.danger)
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        db = self.bot.db_session()
        row = db.get(BillSessions, self.session_id)
        if row and (
            str(interaction.user.id) == row.initiator_discord_id
            or can_act_on_session(db, row, interaction.user.id)
        ):
            store.cancel(db, row)
            await interaction.response.send_message("Split cancelled.", ephemeral=True)
        else:
            await interaction.response.send_message("Not allowed.", ephemeral=True)
        db.close()
        self.stop()