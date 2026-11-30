import discord
from discord.ext import commands, tasks
from discord import ui
import sqlite3
from datetime import datetime, timedelta
import re
from utils.Tools import *

DB_FILE = "db/jail.db"

class Jail(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.conn = sqlite3.connect(DB_FILE)
        self.create_tables()
        self.jail_check_loop.start()

    def create_tables(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS jailed (
                guild_id TEXT, user_id TEXT, mod_id TEXT, reason TEXT, 
                jailed_at TEXT, duration INTEGER, roles TEXT,
                PRIMARY KEY (guild_id, user_id)
            );
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS jail_settings (
                guild_id TEXT PRIMARY KEY, jail_role TEXT, jail_channel TEXT
            );
        """)
        self.conn.commit()

    def get_setting(self, guild_id, field):
        cursor = self.conn.execute(f"SELECT {field} FROM jail_settings WHERE guild_id = ?", (str(guild_id),))
        row = cursor.fetchone()
        return row[0] if row else None

    async def send_cv2(self, ctx, title, description):
        view = ui.LayoutView()
        container = ui.Container()
        container.add_item(ui.TextDisplay(f"### {title}"))
        container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        container.add_item(ui.TextDisplay(description))
        view.add_item(container)
        return await ctx.send(view=view)

    # ─── SETUP COMMANDS ──────────────────────────────────────────────────────

    @commands.group(name="jailsetup", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def jailsetup(self, ctx):
        await self.send_cv2(ctx, "Jail Setup", "Commands: `role <role>`, `channel <channel>`")

    @jailsetup.command(name="role")
    async def jailsetup_role(self, ctx, role: discord.Role):
        self.conn.execute("INSERT INTO jail_settings (guild_id, jail_role) VALUES (?, ?) ON CONFLICT(guild_id) DO UPDATE SET jail_role=?", 
                          (str(ctx.guild.id), str(role.id), str(role.id)))
        self.conn.commit()
        await self.send_cv2(ctx, "Setup Success", f"Jail role set to {role.mention}")

    @jailsetup.command(name="channel")
    async def jailsetup_channel(self, ctx, channel: discord.TextChannel):
        self.conn.execute("INSERT INTO jail_settings (guild_id, jail_channel) VALUES (?, ?) ON CONFLICT(guild_id) DO UPDATE SET jail_channel=?", 
                          (str(ctx.guild.id), str(channel.id), str(channel.id)))
        self.conn.commit()
        await self.send_cv2(ctx, "Setup Success", f"Jail channel set to {channel.mention}")

    # ─── JAIL LOGIC ──────────────────────────────────────────────────────────

    @commands.command(name="jail")
    @commands.has_permissions(manage_roles=True)
    async def jail(self, ctx, member: discord.Member, duration_str: str = "perm", *, reason="No reason"):
        # 1. Hierarchy Validation
        if member.top_role >= ctx.guild.me.top_role:
            return await ctx.send("I cannot jail this user because their role is higher than or equal to mine.")
        
        role_id = self.get_setting(ctx.guild.id, "jail_role")
        if not role_id: return await ctx.send("Setup a jail role first.")
        
        jail_role = ctx.guild.get_role(int(role_id))
        if not jail_role or jail_role >= ctx.guild.me.top_role:
            return await ctx.send("The Jail role is higher than my top role. Please move my role above it.")

        # 2. Duration Parsing
        seconds = None
        if duration_str.lower() != "perm":
            match = re.match(r"(\d+)([smhd])", duration_str.lower())
            if match:
                val, unit = match.groups()
                seconds = int(val) * {"s":1, "m":60, "h":3600, "d":86400}[unit]

        # 3. Action
        old_roles = [str(r.id) for r in member.roles if r != ctx.guild.default_role]
        try:
            await member.edit(roles=[jail_role], reason=f"Jail: {reason}")
            self.conn.execute("INSERT INTO jailed VALUES (?,?,?,?,?,?,?)", 
                (str(ctx.guild.id), str(member.id), str(ctx.author.id), reason, datetime.utcnow().isoformat(), seconds, ",".join(old_roles)))
            self.conn.commit()
            
            # Send notification to jail channel if set
            chan_id = self.get_setting(ctx.guild.id, "jail_channel")
            if chan_id:
                chan = ctx.guild.get_channel(int(chan_id))
                if chan: await chan.send(f"{member.mention}, you have been jailed by {ctx.author}. Reason: {reason}")

            await self.send_cv2(ctx, "Member Jailed", f"Successfully jailed {member.name}")
        except discord.Forbidden:
            await ctx.send("Failed: Missing Permissions. Check my role position and 'Manage Roles' permission.")

    @tasks.loop(minutes=1)
    async def jail_check_loop(self):
        now = datetime.utcnow()
        cursor = self.conn.execute("SELECT guild_id, user_id, jailed_at, duration, roles FROM jailed WHERE duration IS NOT NULL")
        for gid, uid, jat, dur, roles in cursor.fetchall():
            if now >= datetime.fromisoformat(jat) + timedelta(seconds=dur):
                guild = self.bot.get_guild(int(gid))
                if not guild: continue
                member = guild.get_member(int(uid))
                if member:
                    await self.unjail_member(guild, member, roles)

    @jail_check_loop.before_loop
    async def before_loop(self):
        await self.bot.wait_until_ready()

async def setup(bot):
    await bot.add_cog(Jail(bot))