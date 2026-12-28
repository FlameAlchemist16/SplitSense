import discord
from discord import app_commands
from discord.ext import commands

from db.crud import upsert_discord_link
from discord_bot.modals import LinkModal


class ProfileCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="link", description="Link Discord user to a SplitSense profile")
    async def link(self, interaction: discord.Interaction):
        async def on_submit(inter: discord.Interaction, name: str, diet: str, drinks: str):
            diet = diet.strip().lower()
            if diet not in ("veg", "non_veg"):
                await inter.response.send_message("Diet must be `veg` or `non_veg`.", ephemeral=True)
                return
            drink_flag = drinks.strip().lower() in ("yes", "y", "true", "1")
            db = self.bot.db_session()
            try:
                person = upsert_discord_link(
                    db,
                    str(inter.user.id),
                    name=name.strip(),
                    diet_pref=diet,
                    drinks_alcohol=drink_flag,
                )
                await inter.response.send_message(
                    f"Linked as **{person.name}** (id {person.id}, {person.diet_pref}).",
                    ephemeral=True,
                )
            finally:
                db.close()

        await interaction.response.send_modal(LinkModal(interaction.user.display_name, on_submit))


async def setup(bot):
    await bot.add_cog(ProfileCog(bot))