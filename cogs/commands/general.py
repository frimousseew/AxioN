import asyncio
import discord
from discord.ext import commands
from discord import ui
from typing import Optional, Union
import requests
from io import BytesIO
import aiohttp
import re
import random
import string
import hashlib
from discord.ext.commands.errors import BadArgument

lawda = [
    '8', '3821', '23', '21', '313', '43', '29', '76', '11', '9',
    '44', '470', '318', '26', '69'
]


# ─── Media Toggle View ────────────────────────────────────────────────────────
class MediaToggleView(ui.LayoutView):
    """
    Displays one asset at a time (avatar ↔ banner, icon ↔ server banner).
    Uses a fixed custom_id on the toggle button so Discord never loses it.
    """

    def __init__(
        self,
        ctx,
        target_name: str,
        primary_asset: discord.Asset,
        primary_label: str,
        secondary_asset: discord.Asset | None = None,
        secondary_label: str | None = None,
    ):
        super().__init__(timeout=120)
        self.ctx            = ctx
        self.target_name    = target_name
        self.primary_asset  = primary_asset
        self.primary_label  = primary_label
        self.secondary_asset = secondary_asset
        self.secondary_label = secondary_label
        self.showing_primary = True
        self._build()

    # ── helpers ───────────────────────────────────────────────────────────────
    @property
    def current_asset(self) -> discord.Asset:
        return self.primary_asset if self.showing_primary else self.secondary_asset

    @property
    def current_label(self) -> str:
        return self.primary_label if self.showing_primary else self.secondary_label

    @property
    def toggle_label(self) -> str:
        return self.secondary_label if self.showing_primary else self.primary_label

    def _asset_filename(self, asset: discord.Asset, label: str) -> str:
        fmt = "gif" if asset.is_animated() else "png"
        return f"{label.lower().replace(' ', '_')}.{fmt}"

    def _format_buttons(self, asset: discord.Asset) -> list[ui.Button]:
        btns = [
            ui.Button(label="PNG",  url=asset.replace(size=1024, format="png").url),
            ui.Button(label="JPG",  url=asset.replace(size=1024, format="jpg").url),
            ui.Button(label="WEBP", url=asset.replace(size=1024, format="webp").url),
        ]
        if asset.is_animated():
            btns.append(ui.Button(label="GIF", url=asset.replace(size=1024, format="gif").url))
        return btns

    # ── build ─────────────────────────────────────────────────────────────────
    def _build(self):
        self.clear_items()
        asset    = self.current_asset
        filename = self._asset_filename(asset, self.current_label)

        gallery = ui.MediaGallery()
        gallery.add_item(media=f"attachment://{filename}")

        rows: list[ui.ActionRow] = [ui.ActionRow(*self._format_buttons(asset))]

        if self.secondary_asset:
            # Fixed custom_id so Discord can always route this interaction
            toggle_btn = ui.Button(
                label=self.toggle_label,
                style=discord.ButtonStyle.secondary,
                custom_id="media_toggle",
            )
            toggle_btn.callback = self._on_toggle
            rows.append(ui.ActionRow(toggle_btn))

        container = ui.Container(
            ui.TextDisplay(f"# {self.target_name}'s {self.current_label}"),
            ui.Separator(),
            gallery,
            ui.Separator(),
            *rows,
        )
        self.add_item(container)

    # ── toggle callback ───────────────────────────────────────────────────────
    async def _on_toggle(self, interaction: discord.Interaction):
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message(
                "This menu isn't for you.", ephemeral=True
            )

        # Flip state
        self.showing_primary = not self.showing_primary

        # Fetch the new asset BEFORE deferring so we have the file ready
        asset    = self.current_asset
        fmt      = "gif" if asset.is_animated() else "png"
        filename = self._asset_filename(asset, self.current_label)

        loop = asyncio.get_event_loop()
        data = await loop.run_in_executor(
            None,
            lambda: BytesIO(requests.get(asset.replace(size=1024, format=fmt).url).content)
        )
        file = discord.File(data, filename=filename)

        # Rebuild view AFTER fetch, then respond in one shot
        self._build()

        await interaction.response.defer()
        await interaction.edit_original_response(view=self, attachments=[file])


class General(commands.Cog):
    def __init__(self, bot, *args, **kwargs):
        self.bot        = bot
        self.aiohttp    = aiohttp.ClientSession()
        self._URL_REGEX = r'(?P<url><[^: >]+:\/[^ >]+>|(?:https?|steam):\/\/[^\s<]+[^<.,:;\"\'\]\s])'

    # ================= UI HELPERS =================
    async def ui_message(self, ctx, title: str, text: str):
        view = ui.LayoutView(timeout=120)
        view.add_item(
            ui.Container(
                ui.TextDisplay(f"# {title}"),
                ui.Separator(),
                ui.TextDisplay(text)
            )
        )
        await ctx.send(view=view)

    async def _send_media(
        self,
        ctx,
        target,
        asset: discord.Asset,
        title: str,
        alt_asset: discord.Asset = None,
        alt_title: str = None,
    ):
        fmt      = "gif" if asset.is_animated() else "png"
        filename = f"{title.lower().replace(' ', '_')}.{fmt}"

        loop = asyncio.get_event_loop()
        data = await loop.run_in_executor(
            None,
            lambda: BytesIO(requests.get(asset.replace(size=1024, format=fmt).url).content)
        )

        view = MediaToggleView(
            ctx=ctx,
            target_name=target.name,
            primary_asset=asset,
            primary_label=title,
            secondary_asset=alt_asset,
            secondary_label=alt_title,
        )

        await ctx.send(view=view, files=[discord.File(data, filename)])

    # ================= MEDIA COMMANDS =================
    @commands.hybrid_command(name='avatar', aliases=['av'], help="Get a user's avatar.")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def avatar(self, ctx, member: Optional[Union[discord.Member, discord.User]] = None):
        member = member or ctx.author
        user   = await self.bot.fetch_user(member.id)

        alt_asset = user.banner if user.banner else None
        alt_title = "Banner"   if alt_asset   else None

        await self._send_media(ctx, user, member.display_avatar, "Avatar", alt_asset, alt_title)

    @commands.hybrid_command(name="banner", aliases=["userbanner"], help="Get a user's banner.")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def banner(self, ctx, member: Optional[Union[discord.Member, discord.User]] = None):
        member = member or ctx.author
        user   = await self.bot.fetch_user(member.id)

        if not user.banner:
            return await self.ui_message(
                ctx, "Banner",
                f"<:hedwig_wrong:1575869075660214303> **{member}** doesn't have a banner."
            )

        await self._send_media(ctx, user, user.banner, "Banner", member.display_avatar, "Avatar")

    @commands.hybrid_command(name="servericon", help="Get the server icon.")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def servericon(self, ctx: commands.Context):
        if not ctx.guild.icon:
            return await self.ui_message(
                ctx, "Server Icon",
                "<:hedwig_wrong:1575869075660214303> This server doesn't have an icon."
            )

        alt_asset = ctx.guild.banner if ctx.guild.banner else None
        alt_title = "Server Banner" if alt_asset          else None

        await self._send_media(ctx, ctx.guild, ctx.guild.icon, "Icon", alt_asset, alt_title)

    @commands.hybrid_command(name="serverbanner", help="Get the server banner.")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def serverbanner(self, ctx: commands.Context):
        if not ctx.guild.banner:
            return await self.ui_message(
                ctx, "Server Banner",
                "<:hedwig_wrong:1575869075660214303> This server doesn't have a banner."
            )

        alt_asset = ctx.guild.icon if ctx.guild.icon else None
        alt_title = "Server Icon"  if alt_asset       else None

        await self._send_media(ctx, ctx.guild, ctx.guild.banner, "Server Banner", alt_asset, alt_title)

    # ================= UTILITY COMMANDS =================
    @commands.hybrid_command(name="membercount", aliases=["mc"], help="Get total member count of the server")
    @commands.cooldown(1, 2, commands.BucketType.user)
    async def membercount(self, ctx: commands.Context):
        total_members = len(ctx.guild.members)
        total_humans  = len([m for m in ctx.guild.members if not m.bot])
        total_bots    = len([m for m in ctx.guild.members if m.bot])
        online  = len([m for m in ctx.guild.members if m.status == discord.Status.online])
        offline = len([m for m in ctx.guild.members if m.status == discord.Status.offline])
        idle    = len([m for m in ctx.guild.members if m.status == discord.Status.idle])
        dnd     = len([m for m in ctx.guild.members if m.status == discord.Status.do_not_disturb])

        text = (
            f"**__Count Stats:__**\n"
            f"> <:member:1575942695652954112> **Total Members**: `{total_members}`\n"
            f"> <:MekoRoleYellow:1575877476889006122> **Total Humans**: `{total_humans}`\n"
            f"> <:bot_icon:1575942883314237520> **Total Bots**: `{total_bots}`\n\n"
            f"**__Presence Stats:__**\n"
            f"> <:online:1575941986991739053> **Online**: `{online}`\n"
            f"> <:dnd:1575941990552440862> **Dnd**: `{dnd}`\n"
            f"> <:idle:1575942316168843264> **Idle**: `{idle}`\n"
            f"> <:offline:1575941994037907486> **Offline**: `{offline}`"
        )
        await self.ui_message(ctx, f"{ctx.guild.name} Member Statistics", text)


    @commands.hybrid_command(name="poll", usage="Poll <message>")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def poll(self, ctx: commands.Context, *, message):
        view = ui.LayoutView(timeout=120)
        view.add_item(
            ui.Container(
                ui.TextDisplay(f"# Poll raised by {ctx.author.name}!"),
                ui.Separator(),
                ui.TextDisplay(message)
            )
        )
        msg = await ctx.send(view=view)
        await msg.add_reaction("<:Lovebite_Tick:1575858735887159316>")
        await msg.add_reaction("<:hedwig_wrong:1575869075660214303>")

    @commands.command(name="hack", help="hack someone's discord account")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def hack(self, ctx: commands.Context, member: discord.Member):
        stringi          = member.name
        length           = random.randint(2, 12)
        remaining_length = length - len(stringi)
        all_chars        = string.ascii_letters + string.digits + string.punctuation
        random_chars     = random.choices(all_chars, k=remaining_length)

        lund = await ctx.send(f"Processing to Hack {member.mention}...")
        await asyncio.sleep(2)

        random_pass  = random.choice(lawda)
        random_pass2 = ''.join(random.choices(string.ascii_letters + string.digits, k=3))

        text = (
            f"**User:** {member.mention}\n"
            f"**E-Mail:** {''.join(l for l in stringi if l.isalnum())}{random_pass}@gmail.com\n"
            f"**Account Password:** {member.name}@{random_pass2}\n\n"
            f"*Hacked By {ctx.author.name}*"
        )
        await self.ui_message(ctx, f"Hacked {member.display_name}!", text)
        await lund.delete()

    @commands.command(name="token", usage="Token <member>")
    @commands.cooldown(1, 2, commands.BucketType.user)
    async def token(self, ctx: commands.Context, user: discord.Member = None):
        chars  = string.ascii_letters + string.digits + "_"
        token  = "".join(random.choices(chars, k=59))
        target = user or ctx.author
        await self.ui_message(ctx, "Token Generator", f"**{target.name}'s token:**\n`{token}`")

    @commands.command(name="users", help="checks total users of AxioN.")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def users(self, ctx: commands.Context):
        users  = sum(g.member_count for g in self.bot.guilds if g.member_count is not None)
        guilds = len(self.bot.guilds)
        await self.ui_message(ctx, "AxioN Users", f"❯ Total of __**{users}**__ Users in **{guilds}** Guilds")

    @commands.command(name="wizz", usage="Wizz")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def wizz(self, ctx: commands.Context):
        m6 = await ctx.send(f"`Wizzing {ctx.guild.name}, will take 22 seconds to complete`")
        m7 = await ctx.send("Changing all guild settings...")
        m5 = await ctx.send(f"Deleting **{len(ctx.guild.roles)}** Roles...")
        await asyncio.sleep(1)
        m4 = await ctx.send(f"Deleting **{len(ctx.guild.channels)}** Channels...")
        await asyncio.sleep(1)
        m3 = await ctx.send("Deleting Webhooks...")
        m2 = await ctx.send("Deleting emojis")
        await asyncio.sleep(1)
        m1 = await ctx.send("Installing Ban Wave..")
        await asyncio.sleep(1)
        for msg in [m6, m7, m5, m4, m3, m2, m1]:
            await msg.delete()
        await self.ui_message(
            ctx, f"{self.bot.user.name}",
            f"**<a:WARN:1575859117623353424> Successfully Wizzed {ctx.guild.name}**\n*Wizzed By {ctx.author.name}*"
        )

    @commands.hybrid_command(name="urban", description="Searches for specified phrase on urbandictionary")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def urban(self, ctx: commands.Context, *, phrase):
        async with self.aiohttp.get(f"http://api.urbandictionary.com/v0/define?term={phrase}") as urb:
            urban_data = await urb.json()
            try:
                definition = urban_data['list'][0]['definition'].replace('[', '').replace(']', '')
                example    = urban_data['list'][0]['example'].replace('[', '').replace(']', '')
                author     = urban_data['list'][0]['author'].replace('[', '').replace(']', '')
                text = (
                    f"**Definition:**\n{definition}\n\n"
                    f"**Example:**\n*{example}*\n\n"
                    f"**Author:** {author}"
                )
                view = ui.LayoutView(timeout=120)
                view.add_item(
                    ui.Container(
                        ui.TextDisplay(f"# Meaning of \"{phrase}\""),
                        ui.Separator(),
                        ui.TextDisplay(text)
                    )
                )
                temp = await ctx.send(view=view)
                await asyncio.sleep(45)
                await temp.delete()
                await ctx.message.delete()
            except Exception:
                await self.ui_message(ctx, "Error", f"Could not find a definition for `{phrase}`.")

    @commands.command(name="rickroll", help="Detects if provided url is a rick-roll")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def rickroll(self, ctx: commands.Context, *, url: str):
        if not re.match(self._URL_REGEX, url):
            raise BadArgument("Invalid URL")
        phrases  = ["rickroll", "rick roll", "rick astley", "never gonna give you up"]
        source   = str(await (await self.aiohttp.get(url, allow_redirects=True)).content.read()).lower()
        rickRoll = bool(re.findall('|'.join(phrases), source, re.MULTILINE | re.IGNORECASE))
        status   = "was found" if rickRoll else "was not found"
        await self.ui_message(ctx, "Rickroll Detector", f"Rick Roll **{status}** in webpage.")

    @commands.command(name="hash", help="Hashes provided text with provided algorithm")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def hash(self, ctx: commands.Context, algorithm: str, *, message):
        algos: dict[str, str] = {
            "md5":      hashlib.md5(message.encode()).hexdigest(),
            "sha1":     hashlib.sha1(message.encode()).hexdigest(),
            "sha224":   hashlib.sha224(message.encode()).hexdigest(),
            "sha3_224": hashlib.sha3_224(message.encode()).hexdigest(),
            "sha256":   hashlib.sha256(message.encode()).hexdigest(),
            "sha3_256": hashlib.sha3_256(message.encode()).hexdigest(),
            "sha384":   hashlib.sha384(message.encode()).hexdigest(),
            "sha3_384": hashlib.sha3_384(message.encode()).hexdigest(),
            "sha512":   hashlib.sha512(message.encode()).hexdigest(),
            "sha3_512": hashlib.sha3_512(message.encode()).hexdigest(),
            "blake2b":  hashlib.blake2b(message.encode()).hexdigest(),
            "blake2s":  hashlib.blake2s(message.encode()).hexdigest(),
        }
        if algorithm.lower() not in algos:
            text = "**Available Hashes:**\n" + "\n".join(f"**{a}**: `{v}`" for a, v in algos.items())
        else:
            text = f"**{algorithm.lower()}**: `{algos[algorithm.lower()]}`"
        await self.ui_message(ctx, f"Hashed \"{message}\"", text)


async def setup(bot):
    await bot.add_cog(General(bot))