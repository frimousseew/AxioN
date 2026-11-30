"""
: ! AxioN !
    + Discord: AxioN Development
    + Community: https://discord.gg/rxb5vXp5dg
    + For any queries reach out to our community or DM us.
"""

from utils import getConfig
import discord
from discord.ext import commands
from discord.ui import LayoutView, Container, Section, TextDisplay, Separator, Thumbnail, ActionRow, Button
from utils.Tools import get_ignore_data
import aiosqlite


class Mention(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.bot_name = "AxioN"
        self.bot.loop.create_task(self.setup_database())

    async def setup_database(self):
        async with aiosqlite.connect("db/block.db") as db:
            await db.execute('''
                CREATE TABLE IF NOT EXISTS user_blacklist (
                    user_id INTEGER PRIMARY KEY,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            await db.execute('''
                CREATE TABLE IF NOT EXISTS guild_blacklist (
                    guild_id INTEGER PRIMARY KEY,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            await db.commit()

    async def is_blacklisted(self, message):
        async with aiosqlite.connect("db/block.db") as db:
            cursor = await db.execute(
                "SELECT 1 FROM guild_blacklist WHERE guild_id = ?", (message.guild.id,)
            )
            if await cursor.fetchone():
                return True
            cursor = await db.execute(
                "SELECT 1 FROM user_blacklist WHERE user_id = ?", (message.author.id,)
            )
            if await cursor.fetchone():
                return True
        return False

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        if await self.is_blacklisted(message):
            return

        ignore_data = await get_ignore_data(message.guild.id)
        if (
            str(message.author.id) in ignore_data["user"]
            or str(message.channel.id) in ignore_data["channel"]
        ):
            return

        if message.reference and message.reference.resolved:
            if isinstance(message.reference.resolved, discord.Message):
                if message.reference.resolved.author.id == self.bot.user.id:
                    return

        if message.content.strip() not in (
            f"<@{self.bot.user.id}>",
            f"<@!{self.bot.user.id}>"
        ):
            return

        guild_id = message.guild.id
        data = await getConfig(guild_id)
        prefix = data["prefix"]

        section = Section(
            TextDisplay(
                f"### <:love_heart:1575952560664223944> Hey [{message.author.display_name}](https://discord.com/users/{message.author.id})!\n"
                f"I'm **{self.bot_name}**, your advanced security and utility matrix.\n\n"
                f">  **Server Prefix:** `{prefix}`\n"
                f">  **Total Commands:** `961`\n"
                f">  **Developer:** [AxioN Development](https://discord.gg/rxb5vXp5dg)"
            ),
            accessory=Thumbnail(
                media=discord.UnfurledMediaItem(url=self.bot.user.display_avatar.url),
                description="AxioN Avatar"
            ),
            id=1
        )

        invite_btn = Button(
            label="Invite AxioN",
            style=discord.ButtonStyle.link,
            url="https://discord.com/oauth2/authorize?client_id=1576153981326069783&permissions=8&integration_type=0&scope=bot"
        )
        support_btn = Button(
            label="Support Hub",
            style=discord.ButtonStyle.link,
            url="https://discord.gg/rxb5vXp5dg"
        )

        links_row = ActionRow(invite_btn, support_btn)

        container = Container(
            section,
            Separator(),
            links_row,
            TextDisplay("-# AxioN — by ken"),
        )

        view = LayoutView(timeout=None)
        view.add_item(container)

        try:
            await message.reply(view=view, mention_author=False)
        except discord.errors.Forbidden:
            pass
        except Exception as e:
            print(f"Error sending mention reply: {e}")


async def setup(bot):
    await bot.add_cog(Mention(bot))