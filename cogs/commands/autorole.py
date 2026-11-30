from __future__ import annotations
import discord
import aiosqlite
import json
import logging
from discord.ext import commands
from discord.ui import LayoutView, Container, Section, TextDisplay, Separator
from typing import List, Dict
from utils.Tools import *

logging.basicConfig(
    level=logging.INFO,
    format="\x1b[38;5;197m[\x1b[0m%(asctime)s\x1b[38;5;197m]\x1b[0m -> \x1b[38;5;197m%(message)s\x1b[0m",
    datefmt="%H:%M:%S",
)

DATABASE_PATH = "db/autorole.db"
ACCENT_COLOR  = 0x1A1818


# ── Shared ZEON-style help embed + button view ────────────────────────────────

class HelpView(discord.ui.View):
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
    embed        = _help_embed(title, description, commands_info, ctx, page)
    view         = HelpView(ctx)
    view.message = await ctx.send(embed=embed, view=view)


# ── CV2 helpers ───────────────────────────────────────────────────────────────

def _lv(text: str, accent: int = ACCENT_COLOR) -> LayoutView:
    v = LayoutView(timeout=30)
    v.add_item(Container(TextDisplay(text), accent_color=accent))
    return v


# ── DB helpers ────────────────────────────────────────────────────────────────

async def _create_table():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS autorole (
                guild_id INTEGER PRIMARY KEY,
                bots     TEXT    NOT NULL DEFAULT '[]',
                humans   TEXT    NOT NULL DEFAULT '[]'
            )
        """)
        await db.commit()


async def _get_autorole(guild_id: int) -> Dict[str, List[int]]:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT bots, humans FROM autorole WHERE guild_id = ?", (guild_id,)
        ) as cursor:
            row = await cursor.fetchone()
    if not row:
        return {"bots": [], "humans": []}
    bots_raw, humans_raw = row
    try:
        bots   = json.loads(bots_raw   or "[]")
    except Exception:
        bots   = []
    try:
        humans = json.loads(humans_raw or "[]")
    except Exception:
        humans = []
    return {"bots": bots, "humans": humans}


async def _save_autorole(guild_id: int, data: Dict[str, List[int]]):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            """
            INSERT INTO autorole (guild_id, bots, humans) VALUES (?, ?, ?)
            ON CONFLICT(guild_id) DO UPDATE SET
                bots   = excluded.bots,
                humans = excluded.humans
            """,
            (guild_id, json.dumps(data["bots"]), json.dumps(data["humans"])),
        )
        await db.commit()


async def _save_humans(guild_id: int, humans: List[int]):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            """
            INSERT INTO autorole (guild_id, bots, humans) VALUES (?, '[]', ?)
            ON CONFLICT(guild_id) DO UPDATE SET humans = excluded.humans
            """,
            (guild_id, json.dumps(humans)),
        )
        await db.commit()


async def _save_bots(guild_id: int, bots: List[int]):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            """
            INSERT INTO autorole (guild_id, bots, humans) VALUES (?, ?, '[]')
            ON CONFLICT(guild_id) DO UPDATE SET bots = excluded.bots
            """,
            (guild_id, json.dumps(bots)),
        )
        await db.commit()


# ── Cog ───────────────────────────────────────────────────────────────────────

class AutoRole(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.bot.loop.create_task(_create_table())

    # ── Listener ──────────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        data = await _get_autorole(member.guild.id)
        ids  = data["bots"] if member.bot else data["humans"]
        if not ids:
            return
        roles = [member.guild.get_role(r) for r in ids if member.guild.get_role(r)]
        if roles:
            try:
                await member.add_roles(*roles, reason="AutoRole on join")
            except Exception as exc:
                logging.warning(f"[AutoRole] Failed to assign roles to {member}: {exc}")

    # ── autorole (group) ──────────────────────────────────────────────────────

    @commands.group(name="autorole", invoke_without_command=True)
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def _autorole(self, ctx):
        p = ctx.clean_prefix
        await send_help(
            ctx,
            title="AutoRole [7]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (f"{p}autorole config",                   "Show the current autorole configuration."),
                (f"{p}autorole humans add <@role / id>",  "Add a role to human autoroles (max 10)."),
                (f"{p}autorole humans remove <@role / id>", "Remove a role from human autoroles."),
                (f"{p}autorole bots add <@role / id>",    "Add a role to bot autoroles (max 10)."),
                (f"{p}autorole bots remove <@role / id>", "Remove a role from bot autoroles."),
                (f"{p}autorole reset humans",             "Clear all human autoroles in this server."),
                (f"{p}autorole reset bots",               "Clear all bot autoroles in this server."),
            ],
        )

    # ── config ────────────────────────────────────────────────────────────────

    @_autorole.command(name="config", help="Shows the current autorole configuration.")
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def _ar_config(self, ctx):
        data        = await _get_autorole(ctx.guild.id)
        human_roles = [ctx.guild.get_role(r) for r in data["humans"] if ctx.guild.get_role(r)]
        bot_roles   = [ctx.guild.get_role(r) for r in data["bots"]   if ctx.guild.get_role(r)]

        humans_txt = "\n".join(f"> {r.mention}" for r in human_roles) or "> None"
        bots_txt   = "\n".join(f"> {r.mention}" for r in bot_roles)   or "> None"

        lv = LayoutView(timeout=30)
        lv.add_item(Container(
            TextDisplay(
                f"###  Autorole Configuration — {ctx.guild.name}\n\n"
                f"**Humans ({len(human_roles)})**\n{humans_txt}\n\n"
                f"**Bots ({len(bot_roles)})**\n{bots_txt}"
            ),
            accent_color=ACCENT_COLOR,
        ))
        await ctx.reply(view=lv)

    # ── humans group ──────────────────────────────────────────────────────────

    @_autorole.group(name="humans", help="Setup autoroles for humans.")
    @blacklist_check()
    @ignore_check()
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _autorole_humans(self, ctx):
        if ctx.subcommand_passed is None:
            p = ctx.clean_prefix
            await send_help(
                ctx,
                title="AutoRole — Humans [2]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}autorole humans add <@role / id>",    "Add a role to human autoroles (max 10)."),
                    (f"{p}autorole humans remove <@role / id>", "Remove a role from human autoroles."),
                ],
            )

    @_autorole_humans.command(name="add", help="Add a role to human autoroles.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _autorole_humans_add(self, ctx, *, role: discord.Role = None):
        if not role:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="AutoRole — Humans Add [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}autorole humans add <@role / id>", "Add a role to human autoroles (max 10)."),
                ],
            )

        data   = await _get_autorole(ctx.guild.id)
        humans = data["humans"]

        if role.id in humans:
            return await ctx.reply(view=_lv(
                f"### <a:WARN:1575859117623353424> Already Added\n\n"
                f"> {role.mention} is already in human autoroles.",
                0xFAA81A,
            ))
        if len(humans) >= 10:
            return await ctx.reply(view=_lv(
                "### <a:WARN:1575859117623353424> Limit Reached\n\n"
                "> You can only add up to **10** human autoroles.",
                0xFAA81A,
            ))

        humans.append(role.id)
        await _save_humans(ctx.guild.id, humans)
        await ctx.reply(view=_lv(
            f"### <:Lovebite_Tick:1575858735887159316> Success\n\n"
            f"> {role.mention} has been added to human autoroles.\n"
            f"> **Total:** `{len(humans)}/10`",
            0x57F287,
        ))

    @_autorole_humans.command(name="remove", help="Remove a role from human autoroles.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _autorole_humans_remove(self, ctx, *, role: discord.Role = None):
        if not role:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="AutoRole — Humans Remove [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}autorole humans remove <@role / id>", "Remove a role from human autoroles."),
                ],
            )

        data   = await _get_autorole(ctx.guild.id)
        humans = data["humans"]

        if role.id not in humans:
            return await ctx.reply(view=_lv(
                f"### <:hedwig_wrong:1575869075660214303> Not Found\n\n"
                f"> {role.mention} is not in human autoroles.",
                0xFF4444,
            ))

        humans.remove(role.id)
        await _save_humans(ctx.guild.id, humans)
        await ctx.reply(view=_lv(
            f"### <:Lovebite_Tick:1575858735887159316> Success\n\n"
            f"> {role.mention} has been removed from human autoroles.\n"
            f"> **Remaining:** `{len(humans)}/10`",
            0x57F287,
        ))

    # ── bots group ────────────────────────────────────────────────────────────

    @_autorole.group(name="bots", help="Setup autoroles for bots.")
    @blacklist_check()
    @ignore_check()
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _autorole_bots(self, ctx):
        if ctx.subcommand_passed is None:
            p = ctx.clean_prefix
            await send_help(
                ctx,
                title="AutoRole — Bots [2]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}autorole bots add <@role / id>",    "Add a role to bot autoroles (max 10)."),
                    (f"{p}autorole bots remove <@role / id>", "Remove a role from bot autoroles."),
                ],
            )

    @_autorole_bots.command(name="add", help="Add a role to bot autoroles.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _autorole_bots_add(self, ctx, *, role: discord.Role = None):
        if not role:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="AutoRole — Bots Add [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}autorole bots add <@role / id>", "Add a role to bot autoroles (max 10)."),
                ],
            )

        data = await _get_autorole(ctx.guild.id)
        bots = data["bots"]

        if role.id in bots:
            return await ctx.reply(view=_lv(
                f"### <a:WARN:1575859117623353424> Already Added\n\n"
                f"> {role.mention} is already in bot autoroles.",
                0xFAA81A,
            ))
        if len(bots) >= 10:
            return await ctx.reply(view=_lv(
                "### <a:WARN:1575859117623353424> Limit Reached\n\n"
                "> You can only add up to **10** bot autoroles.",
                0xFAA81A,
            ))

        bots.append(role.id)
        await _save_bots(ctx.guild.id, bots)
        await ctx.reply(view=_lv(
            f"### <:Lovebite_Tick:1575858735887159316> Success\n\n"
            f"> {role.mention} has been added to bot autoroles.\n"
            f"> **Total:** `{len(bots)}/10`",
            0x57F287,
        ))

    @_autorole_bots.command(name="remove", help="Remove a role from bot autoroles.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _autorole_bots_remove(self, ctx, *, role: discord.Role = None):
        if not role:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="AutoRole — Bots Remove [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}autorole bots remove <@role / id>", "Remove a role from bot autoroles."),
                ],
            )

        data = await _get_autorole(ctx.guild.id)
        bots = data["bots"]

        if role.id not in bots:
            return await ctx.reply(view=_lv(
                f"### <:hedwig_wrong:1575869075660214303> Not Found\n\n"
                f"> {role.mention} is not in bot autoroles.",
                0xFF4444,
            ))

        bots.remove(role.id)
        await _save_bots(ctx.guild.id, bots)
        await ctx.reply(view=_lv(
            f"### <:Lovebite_Tick:1575858735887159316> Success\n\n"
            f"> {role.mention} has been removed from bot autoroles.\n"
            f"> **Remaining:** `{len(bots)}/10`",
            0x57F287,
        ))

    # ── reset group ───────────────────────────────────────────────────────────

    @_autorole.group(name="reset", help="Clear autorole config in the guild.")
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def _autorole_reset(self, ctx):
        if ctx.subcommand_passed is None:
            p = ctx.clean_prefix
            await send_help(
                ctx,
                title="AutoRole — Reset [3]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}autorole reset humans", "Clear all human autoroles in this server."),
                    (f"{p}autorole reset bots",   "Clear all bot autoroles in this server."),
                    (f"{p}autorole reset all",    "Clear all autoroles (humans + bots) in this server."),
                ],
            )

    @_autorole_reset.command(name="humans", help="Clear autorole configuration for humans.")
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def _autorole_humans_reset(self, ctx):
        data = await _get_autorole(ctx.guild.id)
        if not data["humans"]:
            return await ctx.reply(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> Nothing to Clear\n\n"
                "> No human autoroles are set in this guild.",
                0xFF4444,
            ))
        await _save_humans(ctx.guild.id, [])
        await ctx.reply(view=_lv(
            "### <:Lovebite_Tick:1575858735887159316> Success\n\n"
            "> Cleared all human autoroles in this guild.",
            0x57F287,
        ))

    @_autorole_reset.command(name="bots", help="Clear autorole configuration for bots.")
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def _autorole_bots_reset(self, ctx):
        data = await _get_autorole(ctx.guild.id)
        if not data["bots"]:
            return await ctx.reply(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> Nothing to Clear\n\n"
                "> No bot autoroles are set in this guild.",
                0xFF4444,
            ))
        await _save_bots(ctx.guild.id, [])
        await ctx.reply(view=_lv(
            "### <:Lovebite_Tick:1575858735887159316> Success\n\n"
            "> Cleared all bot autoroles in this guild.",
            0x57F287,
        ))

    @_autorole_reset.command(name="all", help="Clear all autorole configuration in the guild.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _autorole_reset_all(self, ctx):
        data = await _get_autorole(ctx.guild.id)
        if not data["humans"] and not data["bots"]:
            return await ctx.reply(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> Nothing to Clear\n\n"
                "> No autoroles are set in this guild.",
                0xFF4444,
            ))
        await _save_autorole(ctx.guild.id, {"bots": [], "humans": []})
        await ctx.reply(view=_lv(
            "### <:Lovebite_Tick:1575858735887159316> Success\n\n"
            "> Cleared all autoroles in this guild.",
            0x57F287,
        ))


async def setup(bot):
    await bot.add_cog(AutoRole(bot))