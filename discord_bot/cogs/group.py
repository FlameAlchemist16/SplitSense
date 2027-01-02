import discord
from discord import app_commands
from discord.ext import commands

from db.crud import (
    delete_group,
    get_or_create_group,
    get_people_id_for_discord,
    list_groups,
    remove_group_member,
)


class GroupCog(commands.Cog):
    group = app_commands.Group(name="group", description="Named member lists for this server (optional)")

    def __init__(self, bot):
        self.bot = bot

    @group.command(name="create", description="Create an empty group in this server")
    @app_commands.describe(name="Group name (unique per server)")
    async def create_group(self, interaction: discord.Interaction, name: str):
        db = self.bot.db_session()
        try:
            get_or_create_group(db, name.strip(), [], guild_id=str(interaction.guild_id))
            await interaction.response.send_message(f"Group **{name.strip()}** created.")
        finally:
            db.close()

    @group.command(name="add", description="Add a linked member to a group (creates the group if needed)")
    @app_commands.describe(
        name="Group name",
        member="Discord user who has run `/link`",
    )
    async def add_member(self, interaction: discord.Interaction, name: str, member: discord.Member):
        db = self.bot.db_session()
        try:
            pid = get_people_id_for_discord(db, str(member.id))
            if pid is None:
                await interaction.response.send_message(f"{member.display_name} must run `/link` first.")
                return
            get_or_create_group(db, name.strip(), [pid], guild_id=str(interaction.guild_id))
            await interaction.response.send_message(f"Added {member.display_name} to **{name.strip()}**.")
        finally:
            db.close()

    @group.command(name="remove", description="Remove a member from a group, or delete the group if member is omitted")
    @app_commands.describe(
        name="Group name",
        member="User to remove; leave empty to delete the entire group",
    )
    async def remove(
        self,
        interaction: discord.Interaction,
        name: str,
        member: discord.Member | None = None,
    ):
        db = self.bot.db_session()
        try:
            guild_id = str(interaction.guild_id)
            if member is None:
                try:
                    delete_group(db, name.strip(), guild_id=guild_id)
                except ValueError as exc:
                    await interaction.response.send_message(str(exc))
                    return
                await interaction.response.send_message(f"Deleted group **{name.strip()}**.")
                return
            pid = get_people_id_for_discord(db, str(member.id))
            if pid is None:
                await interaction.response.send_message(f"{member.display_name} is not linked (`/link`).")
                return
            try:
                remove_group_member(db, name.strip(), pid, guild_id=guild_id)
            except ValueError as exc:
                await interaction.response.send_message(str(exc))
                return
            await interaction.response.send_message(
                f"Removed {member.display_name} from **{name.strip()}**."
            )
        finally:
            db.close()

    @group.command(name="list", description="List all groups and members in this server")
    async def list_groups_cmd(self, interaction: discord.Interaction):
        db = self.bot.db_session()
        try:
            groups = list_groups(db, guild_id=str(interaction.guild_id))
            if not groups:
                await interaction.response.send_message("No groups in this server. Use `/group create`.")
                return
            lines = [f"**{g['name']}**: {', '.join(g['member_names']) or '(empty)'}" for g in groups]
            await interaction.response.send_message("\n".join(lines))
        finally:
            db.close()


async def setup(bot):
    await bot.add_cog(GroupCog(bot))