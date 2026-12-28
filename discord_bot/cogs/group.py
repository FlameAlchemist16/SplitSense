import discord
from discord import app_commands
from discord.ext import commands

from db.crud import get_or_create_group, get_people_id_for_discord, list_groups


class GroupCog(commands.Cog):
    group = app_commands.Group(name="group", description="Guild groups")

    def __init__(self, bot):
        self.bot = bot

    @group.command(name="create", description="Create a group in this server")
    @app_commands.describe(name="Group name")
    async def create_group(self, interaction: discord.Interaction, name: str):
        db = self.bot.db_session()
        try:
            get_or_create_group(db, name.strip(), [], guild_id=str(interaction.guild_id))
            await interaction.response.send_message(f"Group **{name}** created.", ephemeral=True)
        finally:
            db.close()

    @group.command(name="add", description="Add a linked member to a group")
    async def add_member(self, interaction: discord.Interaction, name: str, member: discord.Member):
        db = self.bot.db_session()
        try:
            pid = get_people_id_for_discord(db, str(member.id))
            if pid is None:
                await interaction.response.send_message(f"{member.display_name} must `/link` first.", ephemeral=True)
                return
            get_or_create_group(db, name.strip(), [pid], guild_id=str(interaction.guild_id))
            await interaction.response.send_message(f"Added {member.display_name} to **{name}**.", ephemeral=True)
        finally:
            db.close()

    @group.command(name="list", description="List groups in this server")
    async def list_groups_cmd(self, interaction: discord.Interaction):
        db = self.bot.db_session()
        try:
            groups = list_groups(db, guild_id=str(interaction.guild_id))
            if not groups:
                await interaction.response.send_message("No groups.", ephemeral=True)
                return
            lines = [f"**{g['name']}**: {', '.join(g['member_names']) or '(empty)'}" for g in groups]
            await interaction.response.send_message("\n".join(lines), ephemeral=True)
        finally:
            db.close()


async def setup(bot):
    await bot.add_cog(GroupCog(bot))