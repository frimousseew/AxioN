import discord
import aiohttp
from discord.ext import commands


class Actions(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def send_action_embed(self, ctx, member, action):
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"https://purrbot.site/api/img/sfw/{action}/gif"
            ) as response:

                if response.status != 200:
                    return await ctx.send(
                        f"<:hedwig_wrong:1575869075660214303> No GIF found for `{action}`."
                    )

                data = await response.json()

        embed = discord.Embed(
            description=f"{ctx.author.mention} {action}s {member.mention}",
            color=discord.Color.dark_theme()
        )

        embed.set_image(url=data["link"])

        embed.set_footer(
            text=f"Requested by {ctx.author}",
            icon_url=ctx.author.display_avatar.url
        )

        await ctx.send(embed=embed)

    async def send_nsfw_embed(self, ctx, member, action):
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"https://purrbot.site/api/img/nsfw/{action}/gif"
            ) as response:

                if response.status != 200:
                    return await ctx.send(
                        f"<:hedwig_wrong:1575869075660214303> No NSFW GIF found for `{action}`."
                    )

                data = await response.json()

        embed = discord.Embed(
            description=f"{ctx.author.mention} {action}s {member.mention}",
            color=discord.Color.red()
        )

        embed.set_image(url=data["link"])

        embed.set_footer(
            text=f"NSFW Action • Requested by {ctx.author}",
            icon_url=ctx.author.display_avatar.url
        )

        await ctx.send(embed=embed)

    # =========================
    # SFW COMMANDS
    # =========================

    @commands.command()
    async def kiss(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "kiss")

    @commands.command()
    async def slap(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "slap")

    @commands.command()
    async def spank(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "spank")

    @commands.command()
    async def punch(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "punch")

    @commands.command()
    async def cuddle(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "cuddle")

    @commands.command()
    async def poke(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "poke")

    @commands.command()
    async def feed(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "feed")

    @commands.command()
    async def stare(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "stare")

    @commands.command()
    async def nod(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "nod")

    @commands.command()
    async def sleep(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "sleep")

    @commands.command()
    async def pat(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "pat")

    @commands.command()
    async def blush(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "blush")

    @commands.command()
    async def yeet(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "yeet")

    @commands.command()
    async def handhold(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "handhold")

    @commands.command()
    async def wave(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "wave")

    @commands.command()
    async def peck(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "peck")

    @commands.command()
    async def bite(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "bite")

    @commands.command()
    async def shoot(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "shoot")

    @commands.command()
    async def smug(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "smug")

    @commands.command()
    async def dange(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "dange")

    @commands.command()
    async def yawn(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "yawn")

    @commands.command()
    async def nom(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "nom")

    @commands.command()
    async def tickle(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "tickle")

    @commands.command()
    async def highfive(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "highfive")

    @commands.command()
    async def wink(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "wink")

    @commands.command()
    async def simp(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "simp")

    @commands.command()
    async def hug(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "hug")

    @commands.command()
    async def cry(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "cry")

    @commands.command()
    async def dance(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "dance")

    @commands.command()
    async def laugh(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "laugh")

    @commands.command()
    async def lick(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "lick")

    @commands.command()
    async def angry(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "angry")

    @commands.command()
    async def pout(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "pout")

    @commands.command()
    async def bored(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "bored")

    @commands.command()
    async def clap(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "clap")

    @commands.command()
    async def cringe(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "cringe")

    @commands.command()
    async def facepalm(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "facepalm")

    @commands.command()
    async def jump(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "jump")

    @commands.command()
    async def kill(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "kill")

    @commands.command()
    async def nervous(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "nervous")

    @commands.command()
    async def panic(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "panic")

    @commands.command()
    async def party(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "party")

    @commands.command()
    async def run(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "run")

    @commands.command()
    async def sad(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "sad")

    @commands.command()
    async def scream(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "scream")

    @commands.command()
    async def smile(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "smile")

    @commands.command()
    async def smirk(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "smirk")

    @commands.command()
    async def tease(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "tease")

    @commands.command()
    async def tired(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "tired")

    @commands.command()
    async def triggered(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "triggered")

    @commands.command()
    async def vomit(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "vomit")

    @commands.command()
    async def whistle(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "whistle")

    @commands.command()
    async def worship(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "worship")

    @commands.command()
    async def zzz(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "zzz")

    @commands.command()
    async def boop(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "boop")

    @commands.command()
    async def bonk(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "bonk")

    @commands.command()
    async def brofist(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "brofist")

    @commands.command()
    async def cheer(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "cheer")

    @commands.command()
    async def comfort(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "comfort")

    @commands.command()
    async def confused(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "confused")

    @commands.command()
    async def cool(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "cool")

    @commands.command()
    async def drool(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "drool")

    @commands.command()
    async def explode(self, ctx, member: discord.Member):
        await self.send_action_embed(ctx, member, "explode")

    # =========================
    # NSFW COMMANDS
    # =========================

    @commands.command()
    @commands.is_nsfw()
    async def horny(self, ctx, member: discord.Member):
        await self.send_nsfw_embed(ctx, member, "horny")

    @commands.command()
    @commands.is_nsfw()
    async def boobs(self, ctx, member: discord.Member):
        await self.send_nsfw_embed(ctx, member, "boobs")

    @commands.command()
    @commands.is_nsfw()
    async def ass(self, ctx, member: discord.Member):
        await self.send_nsfw_embed(ctx, member, "ass")

    @commands.command()
    @commands.is_nsfw()
    async def thighs(self, ctx, member: discord.Member):
        await self.send_nsfw_embed(ctx, member, "thighs")

    @commands.command()
    @commands.is_nsfw()
    async def hentai(self, ctx, member: discord.Member):
        await self.send_nsfw_embed(ctx, member, "hentai")

    @commands.command()
    @commands.is_nsfw()
    async def milf(self, ctx, member: discord.Member):
        await self.send_nsfw_embed(ctx, member, "milf")

    @commands.command()
    @commands.is_nsfw()
    async def neko(self, ctx, member: discord.Member):
        await self.send_nsfw_embed(ctx, member, "neko")

    @commands.command()
    @commands.is_nsfw()
    async def feet(self, ctx, member: discord.Member):
        await self.send_nsfw_embed(ctx, member, "feet")

    @commands.command()
    @commands.is_nsfw()
    async def ero(self, ctx, member: discord.Member):
        await self.send_nsfw_embed(ctx, member, "ero")

    @commands.command()
    @commands.is_nsfw()
    async def waifu(self, ctx, member: discord.Member):
        await self.send_nsfw_embed(ctx, member, "waifu")

    # =========================
    # NSFW ERROR
    # =========================

    @horny.error
    @boobs.error
    @ass.error
    @thighs.error
    @hentai.error
    @milf.error
    @neko.error
    @feet.error
    @ero.error
    @waifu.error
    async def nsfw_error(self, ctx, error):
        if isinstance(error, commands.NSFWChannelRequired):
            await ctx.send(
                "<:hedwig_wrong:1575869075660214303> This command can only be used in NSFW channels."
            )

    @commands.command(aliases=["dick"])
    async def dih(self, ctx, member: discord.Member = None):
        if member is None:
            member = ctx.author

        sizes = [
            "8D",
            "8=D",
            "8==D",
            "8===D",
            "8====D",
            "8=====D",
            "8======D",
            "8=======D",
            "8========D",
            "8=========D",
            "8==========D",
            "8===========D",
            "8============D",
            "8=============D",
            "8==============D",
            "8===============D",
            "8================D",
            "8=================D",
            "8==================D",
            "8===================D"
        ]

        import random

        size = random.choice(sizes)

        embed = discord.Embed(
            description=f"{member.mention}'s dih\n\n{size}",
            color=discord.Color.dark_theme()
        )

        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Actions(bot))