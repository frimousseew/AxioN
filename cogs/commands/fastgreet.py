import discord
from discord.ext import commands
from discord import ui
import sqlite3
import asyncio
import os

DB_PATH = "./db/fastgreet.db"


def _ok(text: str) -> ui.LayoutView:
    lv = ui.LayoutView(timeout=60)
    c  = ui.Container(accent_color=0x57F287)
    c.add_item(ui.TextDisplay(text))
    lv.add_item(c)
    return lv

def _err(text: str) -> ui.LayoutView:
    lv = ui.LayoutView(timeout=60)
    c  = ui.Container(accent_color=0xFF4444)
    c.add_item(ui.TextDisplay(text))
    lv.add_item(c)
    return lv

def _info(text: str) -> ui.LayoutView:
    lv = ui.LayoutView(timeout=60)
    c  = ui.Container(accent_color=0x5865F2)
    c.add_item(ui.TextDisplay(text))
    lv.add_item(c)
    return lv


class FastGreet(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        os.makedirs("./db", exist_ok=True)
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS greet_channels (
                    guild_id   INTEGER,
                    channel_id INTEGER,
                    PRIMARY KEY (guild_id, channel_id)
                )
            """)

    # ── root command ──────────────────────────────────────────────────────────

    @commands.hybrid_group(
        name="fastgreet",
        aliases=["fg"],
        invoke_without_command=True,
        help="Manage fast-greet channels.",
    )
    @commands.guild_only()
    async def fastgreet(self, ctx: commands.Context):
        prefix = ctx.prefix
        lv     = ui.LayoutView(timeout=60)
        c      = ui.Container(accent_color=0x5865F2)
        c.add_item(ui.TextDisplay("## Fast Greet"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(
            "Automatically mentions a new member in a channel for **2 seconds**, "
            "then deletes the message — a fast, clean greeting.\n\n"
            f"`{prefix}fastgreet add <#channel>` — Add a greet channel\n"
            f"`{prefix}fastgreet remove <#channel>` — Remove a greet channel\n"
            f"`{prefix}fastgreet list` — List all configured greet channels"
        ))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay("-# Only administrators can add or remove channels."))
        lv.add_item(c)
        await ctx.send(view=lv)

    # ── add ───────────────────────────────────────────────────────────────────

    @fastgreet.command(name="add", help="Add a channel to the fast-greet list.")
    @commands.has_permissions(administrator=True)
    @commands.guild_only()
    async def fastgreet_add(self, ctx: commands.Context, channel: discord.TextChannel):
        perms = channel.permissions_for(ctx.guild.me)
        if not perms.send_messages or not perms.manage_messages:
            return await ctx.send(view=_err(
                f"### <:crossout:1575858163004088370> Missing Permissions\n\n"
                f"> I need **Send Messages** and **Manage Messages** in {channel.mention} "
                f"to send and delete greet messages."
            ))

        with sqlite3.connect(DB_PATH) as conn:
            cur     = conn.execute(
                "SELECT 1 FROM greet_channels WHERE guild_id = ? AND channel_id = ?",
                (ctx.guild.id, channel.id),
            )
            exists  = cur.fetchone()
            if exists:
                return await ctx.send(view=_err(
                    f"### <:crossout:1575858163004088370> Already Added\n\n"
                    f"> {channel.mention} is already a greet channel."
                ))
            conn.execute(
                "INSERT OR IGNORE INTO greet_channels (guild_id, channel_id) VALUES (?, ?)",
                (ctx.guild.id, channel.id),
            )

        await ctx.send(view=_ok(
            f"### <:Lovebite_Tick:1575858735887159316> Greet Channel Added\n\n"
            f"> {channel.mention} will now be used for fast greets."
        ))

    # ── remove ────────────────────────────────────────────────────────────────

    @fastgreet.command(name="remove", aliases=["rem", "delete", "del"], help="Remove a channel from the fast-greet list.")
    @commands.has_permissions(administrator=True)
    @commands.guild_only()
    async def fastgreet_remove(self, ctx: commands.Context, channel: discord.TextChannel):
        with sqlite3.connect(DB_PATH) as conn:
            cur    = conn.execute(
                "SELECT 1 FROM greet_channels WHERE guild_id = ? AND channel_id = ?",
                (ctx.guild.id, channel.id),
            )
            exists = cur.fetchone()
            if not exists:
                return await ctx.send(view=_err(
                    f"### <:crossout:1575858163004088370> Not Found\n\n"
                    f"> {channel.mention} is not in the greet channel list."
                ))
            conn.execute(
                "DELETE FROM greet_channels WHERE guild_id = ? AND channel_id = ?",
                (ctx.guild.id, channel.id),
            )

        await ctx.send(view=_ok(
            f"### <:Lovebite_Tick:1575858735887159316> Greet Channel Removed\n\n"
            f"> {channel.mention} has been removed from the greet channel list."
        ))

    # ── list ──────────────────────────────────────────────────────────────────

    @fastgreet.command(name="list", aliases=["ls", "show"], help="List all configured greet channels.")
    @commands.guild_only()
    async def fastgreet_list(self, ctx: commands.Context):
        with sqlite3.connect(DB_PATH) as conn:
            cur  = conn.execute(
                "SELECT channel_id FROM greet_channels WHERE guild_id = ?",
                (ctx.guild.id,),
            )
            rows = cur.fetchall()

        lv = ui.LayoutView(timeout=60)
        c  = ui.Container(accent_color=0x5865F2)
        c.add_item(ui.TextDisplay("## Fast Greet — Channel List"))
        c.add_item(ui.Separator())

        if not rows:
            c.add_item(ui.TextDisplay(
                "> No greet channels configured yet.\n"
                f"> Use `{ctx.prefix}fastgreet add #channel` to add one."
            ))
        else:
            lines = [f"> **{i}.** <#{cid[0]}>" for i, cid in enumerate(rows, 1)]
            c.add_item(ui.TextDisplay(
                f"-# {len(rows)} channel{'s' if len(rows) != 1 else ''} configured\n\n"
                + "\n".join(lines)
            ))

        lv.add_item(c)
        await ctx.send(view=lv)

    # ── on_member_join ────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        with sqlite3.connect(DB_PATH) as conn:
            cur      = conn.execute(
                "SELECT channel_id FROM greet_channels WHERE guild_id = ?",
                (member.guild.id,),
            )
            channels = [row[0] for row in cur.fetchall()]

        for channel_id in channels:
            channel = self.bot.get_channel(channel_id)
            if not channel:
                continue
            try:
                msg = await channel.send(f"{member.mention} Welcome!")
                await asyncio.sleep(2)
                await msg.delete()
            except (discord.Forbidden, discord.HTTPException):
                continue

    # ── error handlers ────────────────────────────────────────────────────────

    @fastgreet_add.error
    @fastgreet_remove.error
    async def admin_error(self, ctx: commands.Context, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send(view=_err(
                "### <:crossout:1575858163004088370> Access Denied\n\n"
                "> You need **Administrator** permission to use this command."
            ))
        elif isinstance(error, commands.ChannelNotFound):
            await ctx.send(view=_err(
                "### <:crossout:1575858163004088370> Channel Not Found\n\n"
                "> Please mention a valid text channel or provide its ID."
            ))


async def setup(bot):
    await bot.add_cog(FastGreet(bot))