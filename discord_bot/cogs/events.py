from discord.ext import commands

from discord_bot.mention_roster import handle_roster_mention


class EventsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, message):
        await handle_roster_mention(self.bot, message)


async def setup(bot):
    await bot.add_cog(EventsCog(bot))