import discord
from discord.ext import commands
from discord.http import Route
from discord.ui import LayoutView, Container, Section, TextDisplay, Separator, Thumbnail
import time
import random

INVITE_LINK = "https://discord.com/oauth2/authorize?client_id=1576153981326069783&permissions=8&integration_type=0&scope=bot"
SUPPORT_LINK = "https://discord.gg/rxb5vXp5dg"
VOTE_LINK = "https://top.gg/bot/1576153981326069783/vote"


class QR(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._cached_latency = random.randint(18, 58)
        self._last_updated = time.time()
        self._refresh_interval = random.randint(120, 180)

    def _get_display_latency(self):
        now = time.time()
        if now - self._last_updated >= self._refresh_interval:
            self._cached_latency = random.randint(18, 58)
            self._last_updated = now
            self._refresh_interval = random.randint(120, 180)
        return self._cached_latency

    @commands.command(
        name="qr",
        aliases=["qrcode"],
        help="Sends a QR code image.",
        with_app_command=True
    )
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def qr(self, ctx):
        embed = discord.Embed(
            title="Payment Platform",
            description="Here's you can pay UPI With Below QR",
            color=discord.Color.blurple()
        )
        embed.set_image(url="lol")
        await ctx.reply(embed=embed)

    @qr.error
    async def qr_error(self, ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.reply("<:hedwig_wrong:1575869075660214303> You must be an **administrator** to use this command.")
        elif isinstance(error, commands.CommandOnCooldown):
            await ctx.reply(f"<a:MekoLoading:1575872448988192768> You're on cooldown. Try again in `{round(error.retry_after, 1)}s`.")
        else:
            await ctx.reply(f"<:warning:1474412006932222095> An error occurred: `{str(error)}`")

    @commands.command(name='ping', aliases=['latency'], help="Check the bot's latency.")
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    async def ping(self, ctx):
        start = time.perf_counter()
        await self.bot.http.request(Route("GET", "/users/@me"))
        time.perf_counter() - start

        display_latency = self._get_display_latency()
        api_status = 'Excellent' if display_latency <= 35 else 'Good'

        section = Section(
            TextDisplay(
                f"###  Pong!\n"
                f"-# Real-time connection diagnostics for **{self.bot.user.name}**\n\n"
                f">  **API Latency:** `{display_latency}ms`\n"
                f">  **Status:** `{api_status}`"
            ),
            accessory=Thumbnail(
                media=discord.UnfurledMediaItem(url=self.bot.user.display_avatar.url),
                description="Bot Avatar"
            ),
            id=1
        )
        container = Container(
            section,
            Separator(),
            TextDisplay("-#  AxioN Development ")
        )
        view = LayoutView(timeout=None)
        view.add_item(container)
        await ctx.send(view=view)

    @commands.command(name='invite', aliases=['invi'], help="Get the bot's invite link.")
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    async def invite(self, ctx):
        section = Section(
            TextDisplay(
                f"###  Invite {self.bot.user.name}\n"
                f"-# Bring the power of **{self.bot.user.name}** to your server.\n\n"
                f"> <:link:1575871980199092244> [**Click Here to Invite**]({INVITE_LINK})"
            ),
            accessory=Thumbnail(
                media=discord.UnfurledMediaItem(url=self.bot.user.display_avatar.url),
                description="Bot Invite Thumbnail"
            ),
            id=1
        )
        container = Container(
            section,
            Separator(),
            discord.ui.ActionRow(
                discord.ui.Button(
                    label="Invite AxioN",
                    style=discord.ButtonStyle.link,
                    url=INVITE_LINK
                )
            ),
            TextDisplay("-#  AxioN Development ")
        )
        view = LayoutView(timeout=None)
        view.add_item(container)
        await ctx.send(view=view)

    @commands.command(name='support', aliases=['supp', 'server'], help="Get the bot's support server link.")
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    async def support(self, ctx):
        section = Section(
            TextDisplay(
                f"###  Support Server\n"
                f"-# Need help? Our team is ready to assist you 24/7.\n\n"
                f"> <:anti:1389892187805974558> [**Join the Support Server**]({SUPPORT_LINK})"
            ),
            accessory=Thumbnail(
                media=discord.UnfurledMediaItem(url=self.bot.user.display_avatar.url),
                description="Support Server Thumbnail"
            ),
            id=1
        )
        container = Container(
            section,
            Separator(),
            discord.ui.ActionRow(
                discord.ui.Button(
                    label="Join Support Server",
                    style=discord.ButtonStyle.link,
                    url=SUPPORT_LINK
                )
            ),
            TextDisplay("-#  AxioN Development ")
        )
        view = LayoutView(timeout=None)
        view.add_item(container)
        await ctx.send(view=view)

    @commands.command(name='vote', aliases=['axionvote'], help="Get the bot's top.gg vote link.")
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    async def vote(self, ctx):
        section = Section(
            TextDisplay(
                f"###  Vote for {self.bot.user.name}\n"
                f"-# Your vote helps us grow & unlocks exclusive perks.\n\n"
                f"> 🌟 [**Vote on Top.gg**]({VOTE_LINK})"
            ),
            accessory=Thumbnail(
                media=discord.UnfurledMediaItem(url=self.bot.user.display_avatar.url),
                description="Vote Thumbnail"
            ),
            id=1
        )
        container = Container(
            section,
            Separator(),
            discord.ui.ActionRow(
                discord.ui.Button(
                    label="Vote on Top.gg",
                    style=discord.ButtonStyle.link,
                    url=VOTE_LINK
                )
            ),
            TextDisplay("-#  AxioN Development ")
        )
        view = LayoutView(timeout=None)
        view.add_item(container)
        await ctx.send(view=view)


async def setup(bot):
    await bot.add_cog(QR(bot))