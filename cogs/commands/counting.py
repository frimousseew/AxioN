import discord
from discord.ext import commands
import json
import os
import asyncio

# Emoji Variables
CROSS = "<:hedwig_wrong:1575869075660214303>"
TICK = "<:Lovebite_Tick:1575858735887159316>"
WARNING = "<a:WARN:1575859117623353424>"
BOOK = "<a:RulesBook:1575870983858954260>"
PLAY = "<:play:1188349488184701018>"
PAUSE = "<:pause:1188185761955188737>"
STOP = "<:resume:1188183870298918932>"
NEXT = "<:right:1127618208510255165>"
BACK = "<:left:1127618224595406929>"
ARROW = "<:MekoArrowRight:1575870480756248658>"
PIN = "<:9531purplepin:1575870716375474328>"
STAR = "<:Dil_star:1575870809338155051>"


# ── ZEON-style help embed + button view ───────────────────────────────────────

class HelpView(discord.ui.View):
    """
    ZEON-style pagination bar.
    Nav buttons are disabled (single-page). Trash deletes the message.
    Only the original invoker can interact.
    """

    def __init__(self, ctx: commands.Context):
        super().__init__(timeout=120)
        self.ctx = ctx
        self.message: discord.Message | None = None

    async def _guard(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                "Only the command invoker can use these buttons.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="<<", style=discord.ButtonStyle.secondary, disabled=True)
    async def first_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    @discord.ui.button(label="<", style=discord.ButtonStyle.secondary, disabled=True)
    async def prev_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    @discord.ui.button(emoji="🗑️", style=discord.ButtonStyle.secondary)
    async def delete_msg(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._guard(interaction):
            return
        await interaction.message.delete()

    @discord.ui.button(label=">", style=discord.ButtonStyle.secondary, disabled=True)
    async def next_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    @discord.ui.button(label=">>", style=discord.ButtonStyle.secondary, disabled=True)
    async def last_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        try:
            await self.message.edit(view=self)
        except Exception:
            pass


def _help_embed(
    title: str,
    description: str,
    commands_info: list[tuple[str, str]],
    ctx: commands.Context,
    page: str = "Page 1/1",
) -> discord.Embed:
    embed = discord.Embed(title=title, color=discord.Color.from_str("#2b2d31"))
    embed.description = description
    for usage, desc in commands_info:
        embed.add_field(name=f"`{usage}`", value=f"> {desc}", inline=False)
    embed.set_footer(text=f"{page} | Requested by {ctx.author.display_name}")
    return embed


async def send_help(
    ctx: commands.Context,
    title: str,
    description: str,
    commands_info: list[tuple[str, str]],
    page: str = "Page 1/1",
):
    embed = _help_embed(title, description, commands_info, ctx, page)
    view = HelpView(ctx)
    view.message = await ctx.send(embed=embed, view=view)


# ── Counting Cog ──────────────────────────────────────────────────────────────

class Counting(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.data_file = "db/counting.json"
        if not os.path.exists(self.data_file):
            with open(self.data_file, 'w') as f:
                json.dump({}, f)
        with open(self.data_file, 'r') as f:
            self.counting_data = json.load(f)

    def save_data(self):
        with open(self.data_file, 'w') as f:
            json.dump(self.counting_data, f, indent=4)

    def is_enabled(self, guild_id):
        guild_id = str(guild_id)
        return self.counting_data.get(guild_id, {}).get("enabled", False)

    @commands.group(name="counting", invoke_without_command=True)
    async def counting(self, ctx):
        p = ctx.clean_prefix
        await send_help(
            ctx,
            title="Counting [5]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (
                    f"{p}counting enable",
                    "Enable the counting game in this server.",
                ),
                (
                    f"{p}counting disable",
                    "Disable the counting game in this server.",
                ),
                (
                    f"{p}counting channel <#channel>",
                    "Set the channel where counting takes place.",
                ),
                (
                    f"{p}counting config <reset/continue>",
                    "Set whether counting resets on a wrong number.\n"
                    "> Use `reset` to restart from 0, or `continue` to keep going.",
                ),
                (
                    f"{p}counting reset",
                    "Manually reset the count back to 0.",
                ),
                (
                    f"{p}counting stats",
                    "View the current counting stats for this server.",
                ),
            ],
        )

    @counting.command(name="enable")
    @commands.has_permissions(manage_channels=True)
    async def enable(self, ctx):
        guild_id = str(ctx.guild.id)
        if guild_id not in self.counting_data:
            self.counting_data[guild_id] = {"enabled": True, "channel": None, "count": 0, "reset_on_fail": False}
        else:
            self.counting_data[guild_id]["enabled"] = True
        self.save_data()
        await ctx.send(f"{TICK} Counting has been Enabled!")

    @counting.command(name="disable")
    @commands.has_permissions(manage_channels=True)
    async def disable(self, ctx):
        guild_id = str(ctx.guild.id)
        if guild_id not in self.counting_data:
            p = ctx.clean_prefix
            await send_help(
                ctx,
                title="Counting — Not Enabled",
                description="Counting is not set up in this server yet.",
                commands_info=[
                    (f"{p}counting enable", "Enable counting to get started."),
                ],
            )
            return
        self.counting_data[guild_id]["enabled"] = False
        self.save_data()
        await ctx.send(f"{STOP} Counting has been Disabled!")

    @counting.command(name="channel")
    @commands.has_permissions(manage_channels=True)
    async def channel(self, ctx, channel: discord.TextChannel = None):
        guild_id = str(ctx.guild.id)

        if not channel:
            p = ctx.clean_prefix
            await send_help(
                ctx,
                title="Counting — Set Channel [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}counting channel <#channel>", "Set the channel where counting takes place."),
                ],
            )
            return

        if not self.is_enabled(guild_id):
            p = ctx.clean_prefix
            await send_help(
                ctx,
                title="Counting — Not Enabled",
                description="Counting is not enabled in this server.",
                commands_info=[
                    (f"{p}counting enable", "Enable counting first before setting a channel."),
                ],
            )
            return

        self.counting_data[guild_id]["channel"] = channel.id
        self.save_data()
        await ctx.send(f"{PIN} Counting channel set to {channel.mention}")

    @counting.command(name="config")
    @commands.has_permissions(manage_channels=True)
    async def config(self, ctx, mode: str = None):
        guild_id = str(ctx.guild.id)

        if not mode:
            p = ctx.clean_prefix
            await send_help(
                ctx,
                title="Counting — Config [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (
                        f"{p}counting config <reset/continue>",
                        "Set whether counting resets on a wrong number.\n"
                        "> `reset` — restart from 0 on mistake.\n"
                        "> `continue` — keep the current count on mistake.",
                    ),
                ],
            )
            return

        if not self.is_enabled(guild_id):
            p = ctx.clean_prefix
            await send_help(
                ctx,
                title="Counting — Not Enabled",
                description="Counting is not enabled in this server.",
                commands_info=[
                    (f"{p}counting enable", "Enable counting first."),
                ],
            )
            return

        if mode.lower() in ["reset", "true", "on"]:
            self.counting_data[guild_id]["reset_on_fail"] = True
            msg = f"{TICK} Counting will now reset on mistakes."
        elif mode.lower() in ["continue", "false", "off"]:
            self.counting_data[guild_id]["reset_on_fail"] = False
            msg = f"{TICK} Counting will now continue on mistakes."
        else:
            p = ctx.clean_prefix
            await send_help(
                ctx,
                title="Counting — Invalid Mode",
                description="That mode is not recognised.",
                commands_info=[
                    (
                        f"{p}counting config <reset/continue>",
                        "Use `reset` to restart from 0, or `continue` to keep going.",
                    ),
                ],
            )
            return

        self.save_data()
        await ctx.send(msg)

    @counting.command(name="reset")
    @commands.has_permissions(manage_channels=True)
    async def reset(self, ctx):
        guild_id = str(ctx.guild.id)
        if not self.is_enabled(guild_id):
            p = ctx.clean_prefix
            await send_help(
                ctx,
                title="Counting — Not Enabled",
                description="Counting is not enabled in this server.",
                commands_info=[
                    (f"{p}counting enable", "Enable counting first."),
                ],
            )
            return
        self.counting_data[guild_id]["count"] = 0
        self.save_data()
        await ctx.send(f"{NEXT} Counting has been reset to 0!")

    @counting.command(name="stats")
    async def stats(self, ctx):
        guild_id = str(ctx.guild.id)
        if not self.is_enabled(guild_id):
            p = ctx.clean_prefix
            await send_help(
                ctx,
                title="Counting — Not Enabled",
                description="Counting is not enabled in this server.",
                commands_info=[
                    (f"{p}counting enable", "Enable counting to get started."),
                ],
            )
            return

        data = self.counting_data[guild_id]
        channel = ctx.guild.get_channel(data["channel"]) if data["channel"] else None

        embed = discord.Embed(
            title=f"{BOOK} Counting Stats for {ctx.guild.name}",
            color=discord.Color.from_str("#2b2d31"),
        )
        embed.add_field(name="Current Count", value=str(data["count"]), inline=False)
        embed.add_field(name="Channel", value=channel.mention if channel else "Not Set", inline=False)
        embed.add_field(
            name="Reset on Mistake",
            value=f"{TICK} Yes" if data["reset_on_fail"] else f"{CROSS} No",
            inline=False,
        )
        embed.set_footer(text=f"Page 1/1 | Requested by {ctx.author.display_name}")
        await ctx.send(embed=embed)

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot:
            return

        if not message.guild:
            return

        guild_id = str(message.guild.id)
        if guild_id not in self.counting_data:
            return

        data = self.counting_data[guild_id]
        if not data.get("enabled", False):
            return

        if message.channel.id != data.get("channel"):
            return

        content = message.content.strip()

        if not content.isdigit():
            msg = await message.channel.send(f"{WARNING} Alphabet not allowed!")
            await asyncio.sleep(3)
            await msg.delete()
            await message.delete()
            return

        number = int(content)
        expected_number = data.get("count", 0) + 1

        if number != expected_number:
            msg = await message.channel.send(
                f"{CROSS} Wrong number entered! Expected number is **{expected_number}**"
            )
            await asyncio.sleep(3)
            await msg.delete()
            await message.delete()
            if data.get("reset_on_fail", False):
                self.counting_data[guild_id]["count"] = 0
                self.save_data()
            return

        # Correct number
        self.counting_data[guild_id]["count"] = number
        self.save_data()


def setup(bot):
    bot.add_cog(Counting(bot))