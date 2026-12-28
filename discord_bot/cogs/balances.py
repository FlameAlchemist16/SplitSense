import discord
from discord import app_commands
from discord.ext import commands

from agent.tools.debt_simplifier import simplify_debts
from db.crud import compute_nets, get_people_id_for_discord, insert_settlement


class BalancesCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="balances", description="Show net balances for linked people")
    async def balances(self, interaction: discord.Interaction):
        db = self.bot.db_session()
        try:
            nets = compute_nets(db)
            lines = [f"**{r['name']}**: {r['net']:.2f}" for r in nets]
            await interaction.response.send_message("\n".join(lines) or "No data.", ephemeral=True)
        finally:
            db.close()

    @app_commands.command(name="debts", description="Simplified payment list")
    async def debts(self, interaction: discord.Interaction):
        db = self.bot.db_session()
        try:
            payments = simplify_debts(compute_nets(db))
            if not payments:
                await interaction.response.send_message("All settled.", ephemeral=True)
                return
            lines = [f"{p['from_name']} → {p['to_name']}: {p['amount']:.2f}" for p in payments]
            await interaction.response.send_message("\n".join(lines), ephemeral=True)
        finally:
            db.close()

    @app_commands.command(name="settle", description="Record a payment between linked users")
    async def settle(
        self,
        interaction: discord.Interaction,
        payer: discord.Member,
        payee: discord.Member,
        amount: app_commands.Range[float, 0.01, 1_000_000.0],
    ):
        db = self.bot.db_session()
        try:
            from_id = get_people_id_for_discord(db, str(payer.id))
            to_id = get_people_id_for_discord(db, str(payee.id))
            if from_id is None or to_id is None:
                await interaction.response.send_message("Both users must be linked.", ephemeral=True)
                return
            row = insert_settlement(db, from_id, to_id, float(amount))
            await interaction.response.send_message(
                f"Recorded settlement #{row.id}: {payer.display_name} → {payee.display_name} {amount:.2f}",
                ephemeral=True,
            )
        finally:
            db.close()


async def setup(bot):
    await bot.add_cog(BalancesCog(bot))