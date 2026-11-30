import discord
from discord.ext import commands
import aiohttp
import base64
import logging
from discord import ui

# Setup Logging
logger = logging.getLogger('axion.customize')

# ─── V2 Layout Helper ────────────────────────────────────────────────────────
def v2_msg(title: str, description: str, author=None, content: str = None) -> ui.LayoutView:
    view = ui.LayoutView()
    c = ui.Container()
    text = ""

    if content:
        text += f"{content}\n\n"
    if title:
        text += f"### {title}\n"
    text += description

    c.add_item(ui.TextDisplay(text))

    if author:
        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        c.add_item(ui.TextDisplay(f"-#  Requested by {author.display_name} "))

    view.add_item(c)
    return view

# ─── Modals ──────────────────────────────────────────────────────────────────

class NameModal(discord.ui.Modal, title="Change Bot Nickname"):
    name = discord.ui.TextInput(
        label="New Nickname",
        placeholder="Leave blank to reset nickname",
        max_length=32,
        required=False,
    )

    def __init__(self, bot):
        super().__init__()
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction):
        try:
            new_nick = self.name.value.strip() or None
            await interaction.guild.me.edit(nick=new_nick)
            msg = f"Nickname set to **{new_nick}**." if new_nick else "Nickname has been reset."
            await interaction.response.send_message(
                view=v2_msg("<:Lovebite_Tick:1575858735887159316> Name Updated", msg),
                ephemeral=True,
            )
        except Exception as e:
            await interaction.response.send_message(
                view=v2_msg("<:hedwig_wrong:1575869075660214303> Error", f"Failed: `{e}`"),
                ephemeral=True,
            )


class BioModal(discord.ui.Modal, title="Change Bot Bio"):
    bio = discord.ui.TextInput(
        label="New Bio",
        style=discord.TextStyle.paragraph,
        placeholder="Enter a bio for this server… (leave blank to clear)",
        max_length=190,
        required=False,
    )

    def __init__(self, bot):
        super().__init__()
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction):
        try:
            await self.bot.http.request(
                discord.http.Route("PATCH", f"/guilds/{interaction.guild.id}/members/@me"),
                json={"bio": self.bio.value or ""},
            )
            await interaction.response.send_message(
                view=v2_msg("<:Lovebite_Tick:1575858735887159316> Bio Updated", "The bot's server bio has been updated."),
                ephemeral=True,
            )
        except Exception as e:
            await interaction.response.send_message(
                view=v2_msg("<:hedwig_wrong:1575869075660214303> API Error", f"`{e}`"),
                ephemeral=True,
            )


class AvatarModal(discord.ui.Modal, title="Change Bot Avatar"):
    url = discord.ui.TextInput(
        label="Image URL",
        placeholder="https://example.com/image.png",
        max_length=500,
    )

    def __init__(self, bot):
        super().__init__()
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        image_data = await _download_image(self.url.value.strip())
        if not image_data:
            return await interaction.followup.send(
                view=v2_msg("<:hedwig_wrong:1575869075660214303> Error", "Could not download image. Check the URL and try again."),
                ephemeral=True,
            )
        try:
            await self.bot.http.request(
                discord.http.Route("PATCH", f"/guilds/{interaction.guild.id}/members/@me"),
                json={"avatar": image_data},
            )
            await interaction.followup.send(
                view=v2_msg("<:Lovebite_Tick:1575858735887159316> Avatar Updated", "The bot's server avatar has been updated."),
                ephemeral=True,
            )
        except Exception as e:
            await interaction.followup.send(
                view=v2_msg("<:hedwig_wrong:1575869075660214303> API Error", f"`{e}`"),
                ephemeral=True,
            )


class BannerModal(discord.ui.Modal, title="Change Bot Banner"):
    url = discord.ui.TextInput(
        label="Image URL",
        placeholder="https://example.com/banner.png",
        max_length=500,
    )

    def __init__(self, bot):
        super().__init__()
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        image_data = await _download_image(self.url.value.strip())
        if not image_data:
            return await interaction.followup.send(
                view=v2_msg("<:hedwig_wrong:1575869075660214303> Error", "Could not download image. Check the URL and try again."),
                ephemeral=True,
            )
        try:
            await self.bot.http.request(
                discord.http.Route("PATCH", f"/guilds/{interaction.guild.id}/members/@me"),
                json={"banner": image_data},
            )
            await interaction.followup.send(
                view=v2_msg("<:Lovebite_Tick:1575858735887159316> Banner Updated", "The bot's server banner has been updated."),
                ephemeral=True,
            )
        except Exception as e:
            await interaction.followup.send(
                view=v2_msg("<:hedwig_wrong:1575869075660214303> API Error", f"`{e}`"),
                ephemeral=True,
            )


# ─── Shared image downloader ─────────────────────────────────────────────────

async def _download_image(url: str) -> str | None:
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status != 200:
                    return None
                data = await resp.read()
                mime = resp.headers.get("Content-Type", "image/png").split(";")[0].strip()
                encoded = base64.b64encode(data).decode("utf-8")
                return f"data:{mime};base64,{encoded}"
        except Exception as e:
            logger.error(f"Image download error: {e}")
            return None


# ─── Components V2 Customize Panel ───────────────────────────────────────────

class CustomizeView(ui.LayoutView):
    """
    A persistent Components V2 panel with buttons for all customization actions.
    Only the user who ran the command can interact with it.
    """

    def __init__(self, bot, author: discord.Member):
        super().__init__(timeout=120)
        self.bot    = bot
        self.author = author
        self._build()

    def _build(self):
        self.clear_items()

        S = discord.ButtonStyle.secondary
        P = discord.ButtonStyle.primary
        D = discord.ButtonStyle.danger

        avatar_btn = discord.ui.Button(label="Avatar",  style=P, custom_id="cust_avatar")
        banner_btn = discord.ui.Button(label="Banner",  style=P, custom_id="cust_banner")
        name_btn   = discord.ui.Button(label="Name",    style=S, custom_id="cust_name")
        bio_btn    = discord.ui.Button(label="Bio",     style=S, custom_id="cust_bio")
        reset_btn  = discord.ui.Button(label="Reset",   style=D, custom_id="cust_reset")

        avatar_btn.callback = self._avatar_cb
        banner_btn.callback = self._banner_cb
        name_btn.callback   = self._name_cb
        bio_btn.callback    = self._bio_cb
        reset_btn.callback  = self._reset_cb

        panel_text = (
            "###  Bot Customization Panel\n\n"
            "> Customize how the bot appears in **this server**.\n"
            "> Changes are server-specific and won't affect other servers.\n\n"
            ">  **Avatar** — Change the bot's server profile picture\n"
            ">  **Banner** — Change the bot's server banner\n"
            ">  **Name** — Change the bot's nickname in this server\n"
            ">  **Bio** — Set a custom bio for this server\n"
            ">  **Reset** — Restore the bot's default profile"
        )

        row1 = discord.ui.ActionRow(avatar_btn, banner_btn, name_btn, bio_btn, reset_btn)

        self.add_item(
            ui.Container(
                ui.TextDisplay(panel_text),
                ui.Separator(),
                row1,
                accent_color=0x5865F2,
            )
        )

    async def _guard(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author.id:
            await interaction.response.send_message(
                view=v2_msg(
                    "<:hedwig_wrong:1575869075660214303> Unauthorized",
                    "> This panel belongs to someone else.",
                ),
                ephemeral=True,
            )
            return False
        return True

    async def _avatar_cb(self, interaction: discord.Interaction):
        if not await self._guard(interaction): return
        await interaction.response.send_modal(AvatarModal(self.bot))

    async def _banner_cb(self, interaction: discord.Interaction):
        if not await self._guard(interaction): return
        await interaction.response.send_modal(BannerModal(self.bot))

    async def _name_cb(self, interaction: discord.Interaction):
        if not await self._guard(interaction): return
        await interaction.response.send_modal(NameModal(self.bot))

    async def _bio_cb(self, interaction: discord.Interaction):
        if not await self._guard(interaction): return
        await interaction.response.send_modal(BioModal(self.bot))

    async def _reset_cb(self, interaction: discord.Interaction):
        if not await self._guard(interaction): return
        await interaction.response.defer(ephemeral=True)
        try:
            await self.bot.http.request(
                discord.http.Route("PATCH", f"/guilds/{interaction.guild.id}/members/@me"),
                json={"avatar": None, "banner": None, "bio": ""},
            )
            await interaction.guild.me.edit(nick=None)
            await interaction.followup.send(
                view=v2_msg(
                    "<:replay:1575945806010261564> Profile Reset",
                    "The bot profile for this server has been restored to default.",
                ),
                ephemeral=True,
            )
        except Exception as e:
            await interaction.followup.send(
                view=v2_msg("<:hedwig_wrong:1575869075660214303> API Error", f"`{e}`"),
                ephemeral=True,
            )


# ─── Cog ─────────────────────────────────────────────────────────────────────

class CustomAxion(commands.Cog):
    """
    AxioN Customization System: Allows server admins to customize the bot.
    """

    def __init__(self, bot):
        self.bot = bot

    def is_admin_or_owner(self, ctx):
        return ctx.author.guild_permissions.administrator or ctx.author.id == ctx.guild.owner_id

    # ── Legacy helper commands (kept for backwards compatibility) ─────────────

    async def get_image_data(self, url: str):
        return await _download_image(url)

    @commands.command(name="customizename")
    @commands.guild_only()
    async def customize_name(self, ctx, *, name: str):
        """Changes the bot's nickname in the server."""
        if not self.is_admin_or_owner(ctx):
            return await ctx.send(view=v2_msg("<:hedwig_wrong:1575869075660214303> Error", "Insufficient Permissions."))
        try:
            await ctx.guild.me.edit(nick=name)
            await ctx.send(view=v2_msg(
                "<:Lovebite_Tick:1575858735887159316> Name Updated",
                f"The bot's nickname has been changed to: **{name}**",
                author=ctx.author,
            ))
        except Exception as e:
            await ctx.send(view=v2_msg("<:hedwig_wrong:1575869075660214303> Error", f"Failed to change name: `{e}`"))

    @commands.command(name="customizeavatar")
    @commands.guild_only()
    async def customize_avatar(self, ctx, url: str = None):
        """Changes the bot's server avatar."""
        if not self.is_admin_or_owner(ctx):
            return await ctx.send(view=v2_msg("<:hedwig_wrong:1575869075660214303> Error", "Insufficient Permissions."))
        if not url and ctx.message.attachments:
            url = ctx.message.attachments[0].url
        if not url:
            return await ctx.send(view=v2_msg("Error", "Please provide a URL or attach an image."))
        image_data = await self.get_image_data(url)
        if not image_data:
            return await ctx.send(view=v2_msg("Error", "Invalid image or URL."))
        try:
            await self.bot.http.request(
                discord.http.Route("PATCH", f"/guilds/{ctx.guild.id}/members/@me"),
                json={"avatar": image_data},
            )
            await ctx.send(view=v2_msg("<:Lovebite_Tick:1575858735887159316> Avatar Updated", "The bot's server avatar has been updated.", author=ctx.author))
        except Exception as e:
            await ctx.send(view=v2_msg("API Error", f"Error: `{e}`"))

    @commands.command(name="customizebanner")
    @commands.guild_only()
    async def customize_banner(self, ctx, url: str = None):
        """Changes the bot's server banner."""
        if not self.is_admin_or_owner(ctx):
            return await ctx.send(view=v2_msg("<:hedwig_wrong:1575869075660214303> Error", "Insufficient Permissions."))
        if not url and ctx.message.attachments:
            url = ctx.message.attachments[0].url
        if not url:
            return await ctx.send(view=v2_msg("Error", "Please provide a URL or attach an image."))
        image_data = await self.get_image_data(url)
        if not image_data:
            return await ctx.send(view=v2_msg("Error", "Invalid image or URL."))
        try:
            await self.bot.http.request(
                discord.http.Route("PATCH", f"/guilds/{ctx.guild.id}/members/@me"),
                json={"banner": image_data},
            )
            await ctx.send(view=v2_msg("<:Lovebite_Tick:1575858735887159316> Banner Updated", "The bot's server banner has been updated.", author=ctx.author))
        except Exception as e:
            await ctx.send(view=v2_msg("API Error", f"Error: `{e}`"))

    @commands.command(name="customizebio")
    @commands.guild_only()
    async def customize_bio(self, ctx, *, bio: str):
        """Changes the bot's server bio."""
        if not self.is_admin_or_owner(ctx):
            return await ctx.send(view=v2_msg("<:hedwig_wrong:1575869075660214303> Error", "Insufficient Permissions."))
        try:
            await self.bot.http.request(
                discord.http.Route("PATCH", f"/guilds/{ctx.guild.id}/members/@me"),
                json={"bio": bio},
            )
            await ctx.send(view=v2_msg("<:Lovebite_Tick:1575858735887159316> Bio Updated", "The bot's server bio has been updated.", author=ctx.author))
        except Exception as e:
            await ctx.send(view=v2_msg("API Error", f"Error: `{e}`"))

    @commands.command(name="customizereset")
    @commands.guild_only()
    async def customize_reset(self, ctx):
        """Resets the bot's server profile to default."""
        if not self.is_admin_or_owner(ctx):
            return await ctx.send(view=v2_msg("<:hedwig_wrong:1575869075660214303> Error", "Insufficient Permissions."))
        try:
            await self.bot.http.request(
                discord.http.Route("PATCH", f"/guilds/{ctx.guild.id}/members/@me"),
                json={"avatar": None, "banner": None, "bio": ""},
            )
            await ctx.guild.me.edit(nick=None)
            await ctx.send(view=v2_msg(
                "<:replay:1575945806010261564> Profile Reset",
                "The bot profile for this server has been restored to default.",
                author=ctx.author,
            ))
        except Exception as e:
            await ctx.send(view=v2_msg("API Error", f"Error: `{e}`"))

    # ── Main panel command ────────────────────────────────────────────────────

    @commands.command(name="customize")
    @commands.guild_only()
    async def customize(self, ctx):
        """
        Opens the bot customization panel.

        Administrators or the server owner can run `customize` to open the panel.
        """

        if not self.is_admin_or_owner(ctx):
            return await ctx.send(view=v2_msg(
                "<:hedwig_wrong:1575869075660214303> Access Denied",
                "You need **Administrator** permissions or be the **Server Owner** to use this.",
            ))

        view = CustomizeView(self.bot, ctx.author)
        await ctx.send(view=view)


async def setup(bot):
    await bot.add_cog(CustomAxion(bot))