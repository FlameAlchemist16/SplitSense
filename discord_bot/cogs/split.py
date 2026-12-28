import discord
from discord import app_commands
from discord.ext import commands

from db.crud import get_people_id_for_discord
from discord_bot import session_store as store
from discord_bot.auth import can_act_on_session, user_people_id
from discord_bot.helpers import download_bill_image, require_linked
from discord_bot.split_flow import handle_split_start


class SplitCog(commands.Cog):
    split = app_commands.Group(name="split", description="Bill split session")

    def __init__(self, bot):
        self.bot = bot

    @split.command(name="start", description="Start splitting a bill from an image")
    @app_commands.describe(
        bill="Bill photo",
        paid_by="Who paid the bill",
        notes="Natural-language split overrides (optional)",
    )
    async def start(
        self,
        interaction: discord.Interaction,
        bill: discord.Attachment,
        paid_by: discord.Member,
        notes: str | None = None,
    ):
        if not bill.content_type or not bill.content_type.startswith("image/"):
            await interaction.response.send_message("Upload an image file.", ephemeral=True)
            return
        db = self.bot.db_session()
        try:
            if user_people_id(db, interaction.user.id) is None:
                await interaction.response.send_message("Run `/link` before starting a split.", ephemeral=True)
                return
            paid_ids, err = require_linked(db, paid_by)
            if err:
                await interaction.response.send_message(err, ephemeral=True)
                return
        finally:
            db.close()

        image_path = await download_bill_image(bill, interaction.guild_id)
        pending = {
            "guild_id": interaction.guild_id,
            "channel_id": interaction.channel_id,
            "initiator_id": interaction.user.id,
            "image_path": image_path,
            "paid_by_id": paid_ids[0],
            "paid_by_name": paid_by.display_name,
            "notes": notes or "",
        }
        await handle_split_start(self.bot, interaction, pending=pending)

    @split.command(name="cancel", description="Cancel the active split in this channel")
    async def cancel(self, interaction: discord.Interaction):
        db = self.bot.db_session()
        try:
            row = store.active(db, interaction.guild_id, interaction.channel_id)
            if not row:
                await interaction.response.send_message("No active split here.", ephemeral=True)
                return
            if str(interaction.user.id) != row.initiator_discord_id and not can_act_on_session(
                db, row, interaction.user.id
            ):
                await interaction.response.send_message("Only participants can cancel.", ephemeral=True)
                return
            store.cancel(db, row)
            await interaction.response.send_message("Split cancelled.", ephemeral=True)
        finally:
            db.close()


async def setup(bot):
    await bot.add_cog(SplitCog(bot))