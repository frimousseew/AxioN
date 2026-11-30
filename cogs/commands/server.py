import discord
from discord.ext import commands
from discord import ui
from discord.ui import LayoutView, Container, Section, TextDisplay, Separator, Thumbnail

PLACEHOLDER = "https://cdn.discordapp.com/embed/avatars/0.png"


# ─────────────────────────── HELPER ─────────────────────────── #

def _cv2(
    content: str,
    footer: str = "-#  AxioN Development ",
    thumbnail_url: str = None
) -> LayoutView:
    section = Section(
        TextDisplay(content),
        accessory=Thumbnail(
            media=discord.UnfurledMediaItem(url=thumbnail_url or PLACEHOLDER),
            description="Thumbnail"
        )
    )
    container = Container(section, Separator(), TextDisplay(footer))
    view = LayoutView(timeout=None)
    view.add_item(container)
    return view


# ─────────────────────────── SERVER INFO VIEW ─────────────────────────── #

class ServerInfoView(discord.ui.LayoutView):
    def __init__(self, guild: discord.Guild, author: discord.User):
        super().__init__(timeout=None)
        self.guild = guild
        self.author = author
        self._build_main()

    def _build_main(self):
        self.clear_items()
        guild = self.guild
        total_members = guild.member_count
        bots = len([m for m in guild.members if m.bot])
        humans = total_members - bots
        created_at = discord.utils.format_dt(guild.created_at, style="F")

        container = Container(
            Section(
                TextDisplay(
                    f"### <:MekoServer:1575876741946146877> {guild.name}\n"
                    f"-# Server Information\n\n"
                    f"> <:MekoPing:1575915025195995307> **ID:** `{guild.id}`\n"
                    f"> <:MekoOwner:1575881536572629092> **Owner:** {guild.owner.name}#{guild.owner.discriminator} `{guild.owner.id}`\n"
                    f"> <:icon_status:1575868859343183952> **Created:** {created_at}\n"
                    f"> <:MekoRuby:1575915031881588916> **Region:** `{guild.preferred_locale}`\n"
                    f"> <:icons_wrench:1575915041364906035> **Vanity URL:** `{guild.vanity_url_code or 'None'}`"
                ),
                accessory=Thumbnail(
                    media=discord.UnfurledMediaItem(
                        url=guild.icon.url if guild.icon else PLACEHOLDER
                    ),
                    description="Server Icon"
                )
            ),
            Separator(),
            TextDisplay(
                f"### <:flame_invite:1575875386393497610> Members\n"
                f"> <:flame_invite:1575875386393497610> **Total:** `{total_members}`\n"
                f"> <:MekoGreet:1575878236510883912> **Humans:** `{humans}`\n"
                f"> <:1145botv2:1575878242504548478> **Bots:** `{bots}`"
            ),
            Separator(),
            TextDisplay(
                f"### <:MekoChannel:1575877763565625475> Channels\n"
                f"> <:MekoStatusRole:1575877868527943794> **AFK:** `{guild.afk_channel or 'None'}`\n"
                f"> <:MekoChannel:1575877763565625475> **Text:** `{len(guild.text_channels)}`\n"
                f"> <:volumehigh:1188203004646666320> **Voice:** `{len(guild.voice_channels)}`"
            ),
            Separator(),
            TextDisplay(
                f"### <:ExoticOS:1575872927671517214> Roles & Media\n"
                f"> <:Meko_Role:1575871766985969747> **Roles:** `{len(guild.roles)}`\n"
                f"> <:NexusStarboard:1575877630350336000> **Emojis:** `{len(guild.emojis)}`\n"
                f"> <:MekoLogs:1575876651315761293> **Stickers:** `{len(guild.stickers)}`"
            ),
            Separator(),
            TextDisplay(
                f"### <:MekoBoost:1575868512097018000> Boosting\n"
                f"> <:Meko_Role:1575871766985969747> **Level:** `{guild.premium_tier}`\n"
                f"> <a:PurpleDiamond:1575877284508999741> **Boosts:** `{guild.premium_subscription_count}`\n"
                f"> <:MekoRoleYellow:1575877476889006122> **Booster Role:** `{'Available' if guild.premium_subscriber_role else 'None'}`"
            ),
            Separator(),
            TextDisplay(
                f"### <:875701greymoderatorroleicon:1575868227400110160> Security\n"
                f"> <:MekoDeveloper:1575876956459896953> **Verification:** `{str(guild.verification_level).title()}`\n"
                f"> <:flame_invite:1575875386393497610> **Content Filter:** `{str(guild.explicit_content_filter).title()}`\n"
                f"> <:features_icons:1575876356200210583> **2FA Required:** `{'Enabled' if guild.mfa_level else 'Disabled'}`"
            ),
            Separator(),
            TextDisplay(
                f"### <:MekoLogs:1575876651315761293> System Channels\n"
                f"> <:rules:1575876525956399244> **Rules:** `{'Yes' if guild.rules_channel else 'No'}`\n"
                f"> <:MekoLogs:1575876651315761293> **Updates:** `{'Yes' if guild.public_updates_channel else 'No'}`\n"
                f"> <:MekoServer:1575876741946146877> **System:** `{'Yes' if guild.system_channel else 'No'}`"
            ),
            Separator(),
            discord.ui.ActionRow(
                discord.ui.Button(label="Server Icon", style=discord.ButtonStyle.secondary, custom_id="si_icon"),
                discord.ui.Button(label="Server Banner", style=discord.ButtonStyle.secondary, custom_id="si_banner"),
                discord.ui.Button(label="Splash", style=discord.ButtonStyle.secondary, custom_id="si_splash"),
                discord.ui.Button(label="Features", style=discord.ButtonStyle.secondary, custom_id="si_features"),
                discord.ui.Button(label="Emoji List", style=discord.ButtonStyle.secondary, custom_id="si_emojis"),
            ),
            TextDisplay(
                f"-#  Requested by {self.author.display_name}  AxioN — by ken "
            )
        )

        for row in container.children:
            if isinstance(row, discord.ui.ActionRow):
                for btn in row.children:
                    if btn.custom_id == "si_icon": btn.callback = self._icon
                    elif btn.custom_id == "si_banner": btn.callback = self._banner
                    elif btn.custom_id == "si_splash": btn.callback = self._splash
                    elif btn.custom_id == "si_features": btn.callback = self._features
                    elif btn.custom_id == "si_emojis": btn.callback = self._emojis

        self.add_item(container)

    async def _send_image(self, interaction: discord.Interaction, title: str, url: str):
        if not url:
            return await interaction.response.send_message(
                view=_cv2(f"### <:crossout:1575858163004088370> Not Found\n\n> This server has no {title.lower()}."),
                ephemeral=True
            )
        png = url.replace(".webp", ".png").replace(".jpg", ".png")
        jpg = url.replace(".webp", ".jpg").replace(".png", ".jpg")
        webp = url.replace(".png", ".webp").replace(".jpg", ".webp")
        await interaction.response.send_message(
            view=_cv2(
                f"### 🖼️ {self.guild.name}'s {title}\n"
                f"-# Click format links to download\n\n"
                f"> [`PNG`]({png}) | [`JPG`]({jpg}) | [`WEBP`]({webp})",
                thumbnail_url=url
            ),
            ephemeral=True
        )

    async def _icon(self, interaction: discord.Interaction):
        await self._send_image(interaction, "Server Icon", self.guild.icon.url if self.guild.icon else None)

    async def _banner(self, interaction: discord.Interaction):
        await self._send_image(interaction, "Server Banner", self.guild.banner.url if self.guild.banner else None)

    async def _splash(self, interaction: discord.Interaction):
        await self._send_image(interaction, "Splash", self.guild.splash.url if self.guild.splash else None)

    async def _features(self, interaction: discord.Interaction):
        if not self.guild.features:
            return await interaction.response.send_message(
                view=_cv2("### <:crossout:1575858163004088370> No Features\n\n> No special features found for this server."),
                ephemeral=True
            )
        f_list = "\n".join([f">  {str(x).replace('_', ' ').title()}" for x in self.guild.features])
        await interaction.response.send_message(
            view=_cv2(
                f"### <:features_icons:1575876356200210583> {self.guild.name}'s Features\n"
                f"-# Special Discord features enabled\n\n"
                f"{f_list}"
            ),
            ephemeral=True
        )

    async def _emojis(self, interaction: discord.Interaction):
        emojis = [str(e) for e in self.guild.emojis]
        if not emojis:
            return await interaction.response.send_message(
                view=_cv2("### <:crossout:1575858163004088370> No Emojis\n\n> This server has no custom emojis."),
                ephemeral=True
            )
        content = " ".join(emojis)
        if len(content) > 1800:
            content = content[:1750] + "... and more."
        await interaction.response.send_message(
            view=_cv2(
                f"### <:NexusStarboard:1575877630350336000> {self.guild.name}'s Emojis\n"
                f"-# Total: {len(emojis)} emojis\n\n"
                f"{content}"
            ),
            ephemeral=True
        )


# ─────────────────────────── USER INFO VIEW ─────────────────────────── #

class UserInfoView(discord.ui.LayoutView):
    def __init__(self, member: discord.Member, author: discord.User):
        super().__init__(timeout=None)
        self.member = member
        self.author = author
        self._build_main()

    def _build_main(self):
        self.clear_items()
        member = self.member

        flags = member.public_flags
        badges = []
        if flags.staff: badges.append("<:Staff:1446481106697322527>")
        if flags.partner: badges.append("<:Partnered_Server_Owner73:1446481082173096007>")
        if flags.hypesquad_balance: badges.append("<:33499hypesquadbalance:1446480306839486524>")
        if flags.hypesquad_bravery: badges.append("<:4871hypesquadbravery:1446480601422106694>")
        if flags.hypesquad_brilliance: badges.append("<:2480hypesquadbrilliance:1446480243530403880>")
        if flags.early_supporter: badges.append("<:EarlySupporter:1459000379420315844>")
        if flags.active_developer: badges.append("<:7011activedeveloperbadge:1446480162798698518>")
        if flags.verified_bot_developer: badges.append("<:276444developer:1446480186702041229>")
        if member.display_avatar.is_animated(): badges.append("<:NitroFull:1446481106697322527>")
        if member.premium_since: badges.append("<:ServerBooster:1446481082173096007>")
        badge_str = " ".join(badges) if badges else "None"

        created_at = discord.utils.format_dt(member.created_at, style="F")
        joined_at = discord.utils.format_dt(member.joined_at, style="F") if member.joined_at else "Unknown"

        container = Container(
            Section(
                TextDisplay(
                    f"### {member}\n"
                    f"-# User Information\n\n"
                    f"> <:star:1467554526633398438> **Badges:** {badge_str}\n\n"
                    f"> <:MekoPing:1575915025195995307> **Name:** `{member.name}`\n"
                    f"> <:MekoOwner:1575881536572629092> **ID:** `{member.id}`\n"
                    f"> <:1145botv2:1575878242504548478> **Bot:** `{'Yes' if member.bot else 'No'}`\n"
                    f"> <:icon_status:1575868859343183952> **Status:** `{str(member.status).title()}`"
                ),
                accessory=Thumbnail(
                    media=discord.UnfurledMediaItem(url=member.display_avatar.url),
                    description="User Avatar"
                )
            ),
            Separator(),
            TextDisplay(
                f"### <:MekoTicket:1575933768991121468> Dates\n"
                f"> <:flame_invite:1575875386393497610> **Created:** {created_at}\n"
                f"> <:MekoAdd:1575933783910256670> **Joined:** {joined_at}"
            ),
            Separator(),
            TextDisplay(
                f"### <:Meko_Role:1575871766985969747> Roles\n"
                f"> <:MekoLogs:1575876651315761293> **Count:** `{len(member.roles) - 1}`\n"
                f"> <:MekoRoleYellow:1575877476889006122> **Top Role:** {member.top_role.mention}"
            ),
            Separator(),
            discord.ui.ActionRow(
                discord.ui.Button(label="Avatar", style=discord.ButtonStyle.secondary, custom_id="ui_avatar"),
                discord.ui.Button(label="Banner", style=discord.ButtonStyle.secondary, custom_id="ui_banner"),
                discord.ui.Button(label="Permissions", style=discord.ButtonStyle.secondary, custom_id="ui_perms"),
            ),
            TextDisplay(
                f"-#  Requested by {self.author.display_name}  AxioN — by ken "
            )
        )

        for row in container.children:
            if isinstance(row, discord.ui.ActionRow):
                for btn in row.children:
                    if btn.custom_id == "ui_avatar": btn.callback = self._avatar
                    elif btn.custom_id == "ui_banner": btn.callback = self._banner
                    elif btn.custom_id == "ui_perms": btn.callback = self._permissions

        self.add_item(container)

    async def _send_image(self, interaction: discord.Interaction, title: str, url: str):
        if not url:
            return await interaction.response.send_message(
                view=_cv2(f"### <:crossout:1575858163004088370> Not Found\n\n> This user has no {title.lower()}."),
                ephemeral=True
            )
        png = url.replace(".webp", ".png").replace(".jpg", ".png")
        jpg = url.replace(".webp", ".jpg").replace(".png", ".jpg")
        await interaction.response.send_message(
            view=_cv2(
                f"### 🖼️ {self.member.name}'s {title}\n"
                f"-# Click format links to download\n\n"
                f"> [`PNG`]({png}) | [`JPG`]({jpg})",
                thumbnail_url=url
            ),
            ephemeral=True
        )

    async def _avatar(self, interaction: discord.Interaction):
        await self._send_image(interaction, "Avatar", self.member.display_avatar.url)

    async def _banner(self, interaction: discord.Interaction):
        user = await interaction.client.fetch_user(self.member.id)
        url = user.banner.url if user.banner else None
        await self._send_image(interaction, "Banner", url)

    async def _permissions(self, interaction: discord.Interaction):
        perms = [p[0].replace("_", " ").title() for p in self.member.guild_permissions if p[1]]
        if not perms:
            return await interaction.response.send_message(
                view=_cv2("### <:crossout:1575858163004088370> No Permissions\n\n> This user has no notable permissions."),
                ephemeral=True
            )
        perm_text = "\n".join([f">  `{p}`" for p in perms])
        await interaction.response.send_message(
            view=_cv2(
                f"### <:MekoDeveloper:1575876956459896953> {self.member.name}'s Permissions\n"
                f"-# Guild permissions granted\n\n"
                f"{perm_text}"
            ),
            ephemeral=True
        )


# ─────────────────────────── COG ─────────────────────────── #

class Svinfo(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="serverinfo", aliases=["sinfo", "si"], with_app_command=True)
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def serverinfo(self, ctx: commands.Context):
        view = ServerInfoView(guild=ctx.guild, author=ctx.author)
        await ctx.send(
            view=view,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @commands.hybrid_command(name="userinfo", aliases=["ui", "whois"], with_app_command=True)
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def userinfo(self, ctx: commands.Context, *, member: discord.Member = None):
        member = member or ctx.author
        view = UserInfoView(member=member, author=ctx.author)
        await ctx.send(
            view=view,
            allowed_mentions=discord.AllowedMentions.none(),
        )


async def setup(bot):
    await bot.add_cog(Svinfo(bot))