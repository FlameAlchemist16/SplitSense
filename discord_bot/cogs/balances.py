import discord
from discord import app_commands
from discord.ext import commands

from agent.tools.debt_simplifier import simplify_debts
from db.crud import compute_nets, get_people_id_for_discord, insert_settlement


def _require_guild_channel(interaction: discord.Interaction) -> tuple[str, str] | None:
    if not interaction.guild or not interaction.channel:
        return None
    return str(interaction.guild.id), str(interaction.channel.id)


class BalancesCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(
        name="balances",
        description="Net balances for bills and settlements in this channel",
    )
    async def balances(self, interaction: discord.Interaction):
        scope = _require_guild_channel(interaction)
        if not scope:
            await interaction.response.send_message("Use this command in a server channel.")
            return
        guild_id, channel_id = scope
        db = self.bot.db_session()
        try:
            nets = compute_nets(db, guild_id=guild_id, channel_id=channel_id)
            if not nets:
                await interaction.response.send_message(
                    "No ledger for this channel yet. Complete a `/split start` here first."
                )
                return
            lines = [f"**{r['name']}**: {r['net']:.2f}" for r in nets]
            await interaction.response.send_message(
                "*This channel only* (bills + settlements tagged to this channel):\n"
                + "\n".join(lines)
            )
        finally:
            db.close()

    @app_commands.command(
        name="debts",
        description="Who should pay whom for this channel's ledger",
    )
    async def debts(self, interaction: discord.Interaction):
        scope = _require_guild_channel(interaction)
        if not scope:
            await interaction.response.send_message("Use this command in a server channel.")
            return
        guild_id, channel_id = scope
        db = self.bot.db_session()
        try:
            payments = simplify_debts(
                compute_nets(db, guild_id=guild_id, channel_id=channel_id)
            )
            if not payments:
                await interaction.response.send_message(
                    "All settled in this channel (or no bills committed here yet)."
                )
                return
            lines = [f"{p['from_name']} → {p['to_name']}: {p['amount']:.2f}" for p in payments]
            await interaction.response.send_message(
                "*This channel only:*\n" + "\n".join(lines)
            )
        finally:
            db.close()

    @app_commands.command(name="settle", description="Record that one linked user paid another")
    @app_commands.describe(
        payer="Who sent money (must `/link`)",
        payee="Who received money (must `/link`)",
        amount="Amount paid (min 0.01)",
    )
    async def settle(
        self,
        interaction: discord.Interaction,
        payer: discord.Member,
        payee: discord.Member,
        amount: app_commands.Range[float, 0.01, 1_000_000.0],
    ):
        scope = _require_guild_channel(interaction)
        if not scope:
            await interaction.response.send_message("Use this command in a server channel.")
            return
        guild_id, channel_id = scope
        db = self.bot.db_session()
        try:
            from_id = get_people_id_for_discord(db, str(payer.id))
            to_id = get_people_id_for_discord(db, str(payee.id))
            if from_id is None or to_id is None:
                await interaction.response.send_message("Both users must be linked.")
                return
            row = insert_settlement(
                db,
                from_id,
                to_id,
                float(amount),
                guild_id=guild_id,
                channel_id=channel_id,
            )
            await interaction.response.send_message(
                f"Recorded settlement #{row.id} for this channel: "
                f"{payer.display_name} → {payee.display_name} {amount:.2f}",
            )
        finally:
            db.close()


async def setup(bot):
    await bot.add_cog(BalancesCog(bot))