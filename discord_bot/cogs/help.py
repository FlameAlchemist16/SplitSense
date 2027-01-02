import discord
from discord import app_commands
from discord.ext import commands

HELP_COLOR = discord.Color.blurple()


def build_help_embed() -> discord.Embed:
    embed = discord.Embed(
        title="SplitSense — slash commands",
        description=(
            "Link once per server, then split bills with `/split start` and **@mentions** in the same channel. "
            "Groups are optional shortcuts for recurring crews."
        ),
        color=HELP_COLOR,
    )
    embed.add_field(
        name="`/link`",
        value=(
            "No slash options — opens a form.\n"
            "• **Display name** — how you appear on splits\n"
            "• **Diet** — `veg` or `non_veg`\n"
            "• **Drinks alcohol** — `yes` / `no` (optional)"
        ),
        inline=False,
    )
    embed.add_field(
        name="`/split start`",
        value=(
            "• **bill** (required) — image attachment\n"
            "• **paid_by** (required) — member who paid (must `/link`)\n"
            "• **notes** (optional) — e.g. “Rahul had extra appetizer”\n\n"
            "Then reply in this channel with `@mentions` for everyone on the bill (within the time limit). "
            "Use the roster buttons to confirm and continue."
        ),
        inline=False,
    )
    embed.add_field(
        name="`/split cancel`",
        value="Cancels the active split in **this channel** (starter or participants only).",
        inline=False,
    )
    embed.add_field(
        name="`/group create` · `/group add` · `/group remove`",
        value=(
            "**create** — `name` (text)\n"
            "**add** — `name` (text), `member` (user, must `/link`)\n"
            "**remove** — `name` (text); add `member` (user) to drop one person, "
            "or omit `member` to delete the whole group"
        ),
        inline=False,
    )
    embed.add_field(
        name="`/group list`",
        value="Lists groups and members in this server.",
        inline=False,
    )
    embed.add_field(
        name="`/balances` · `/debts` · `/settle`",
        value=(
            "Ledger is **this channel only** (not global dummy/CLI users).\n"
            "**balances** — net per person on bills here\n"
            "**debts** — simplified payments for this channel\n"
            "**settle** — `payer`, `payee` (linked), `amount` (0.01–1,000,000)"
        ),
        inline=False,
    )
    embed.set_footer(text="Use /help anytime · Split flow is per channel")
    return embed


class HelpCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="help", description="How to use SplitSense slash commands")
    async def help_cmd(self, interaction: discord.Interaction):
        await interaction.response.send_message(embed=build_help_embed())


async def setup(bot):
    await bot.add_cog(HelpCog(bot))