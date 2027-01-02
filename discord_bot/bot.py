import discord
from discord.ext import commands

from db.crud import init_db, list_people
from discord_bot.config import BILL_SESSION_TTL_HOURS, DISCORD_TOKEN


class SplitSenseBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True  # Portal: Bot → Privileged Gateway Intents → Message Content
        super().__init__(command_prefix="!", intents=intents)
        self.SessionFactory = init_db()
        self.session_ttl_hours = BILL_SESSION_TTL_HOURS

    def db_session(self):
        return self.SessionFactory()

    def name_by_id(self, db):
        return {p.id: p.name for p in list_people(db)}

    async def setup_hook(self):
        for ext in (
            "discord_bot.cogs.help",
            "discord_bot.cogs.profile",
            "discord_bot.cogs.group",
            "discord_bot.cogs.split",
            "discord_bot.cogs.balances",
            "discord_bot.cogs.events",
        ):
            await self.load_extension(ext)
        await self.tree.sync()


def main():
    if not DISCORD_TOKEN:
        raise SystemExit("DISCORD_TOKEN is required")
    bot = SplitSenseBot()
    try:
        bot.run(DISCORD_TOKEN)
    except discord.PrivilegedIntentsRequired:
        raise SystemExit(
            "Enable Message Content Intent: Developer Portal → your app → Bot → "
            "Privileged Gateway Intents → Message Content Intent → Save."
        ) from None


if __name__ == "__main__":
    main()