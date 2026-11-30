import discord 
from discord.ext import commands 
import aiosqlite 
import asyncio 
import datetime 
import pytz 
from cogs.antinuke.whitelist_utils import is_whitelisted

class AntiChannelCreate(commands.Cog):
    def __init__(self, bot):
        self.bot = bot 
        self.event_limits = {}
        self.cooldowns = {}

    def can_fetch_audit(self, guild_id, event_name, max_requests=6, interval=10, cooldown_duration=300):
        now = datetime.datetime.now()
        self.event_limits.setdefault(guild_id, {}).setdefault(event_name, []).append(now)

        timestamps = self.event_limits[guild_id][event_name]
        timestamps = [t for t in timestamps if (now - t).total_seconds() <= interval]
        self.event_limits[guild_id][event_name] = timestamps 

        if len(timestamps) > max_requests:
            self.cooldowns.setdefault(guild_id, {})[event_name] = now 
            return False 
        return True 

    async def fetch_audit_logs(self, guild, action, target_id, delay=1):
        if not guild.me.guild_permissions.ban_members:
            return None 
        try:
            async for entry in guild.audit_logs(action=action, limit=1):
                if entry.target.id == target_id:
                    now = datetime.datetime.now(pytz.utc)
                    if (now - entry.created_at).total_seconds() * 1000 >= 3600000:
                        return None 
                    await asyncio.sleep(delay)
                    return entry 
        except Exception as e:
            pass 
        return None 

    async def move_role_below_bot(self, guild):
        bot_top_role = guild.me.top_role 
        most_populated_role = max(
            [role for role in guild.roles if role.position < bot_top_role.position and not role.managed and role != guild.default_role],
            key=lambda r: len(r.members),
            default=None
        )
        if most_populated_role:
            try:
                await most_populated_role.edit(position=bot_top_role.position -1, reason="Emergency: Adjusting roles for security")
            except discord.Forbidden:
                pass 
            except discord.HTTPException:
                pass 

    async def delete_channel_and_ban(self, channel, executor, delay=2, retries=3):
        is_category = isinstance(channel, discord.CategoryChannel)
        reason_str = "Category" if is_category else "Channel"

        while retries > 0:
            try:
                await channel.delete(reason=f"{reason_str} created by unwhitelisted user")
                await channel.guild.ban(executor, reason=f"{reason_str} Create | Unwhitelisted User")
                return 
            except discord.Forbidden:
                return 
            except discord.HTTPException as e:
                if e.status == 429:
                    retry_after = e.response.headers.get('Retry-After', delay)
                    await asyncio.sleep(float(retry_after))
                    retries -= 1 
            except Exception as e:
                return 

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel):
        guild = channel.guild 

        if not guild.me.guild_permissions.ban_members or not guild.me.guild_permissions.manage_channels:
            return 

        async with aiosqlite.connect('db/anti.db') as db:
            async with db.execute("SELECT status FROM antinuke WHERE guild_id = ?", (guild.id,)) as cursor:
                antinuke_status = await cursor.fetchone()
            if not antinuke_status or not antinuke_status[0]:
                return 

            logs = await self.fetch_audit_logs(guild, discord.AuditLogAction.channel_create, channel.id, delay=1)
            if logs is None:
                return 

            executor = logs.user 
            if executor.id in {guild.owner_id, self.bot.user.id}:
                return 

            async with db.execute("SELECT owner_id FROM extraowners WHERE guild_id = ? AND owner_id = ?", (guild.id, executor.id)) as cursor:
                if await cursor.fetchone():
                    return 

            # Using 'chcr' whitelist column to handle both channel and category creations
            if await is_whitelisted(db, guild, executor, "chcr"):
                return 

            if executor.bot:
                await self.delete_channel_and_ban(channel, executor, delay=0)
                return 

            # Identify if the creation event is for a category vs a normal channel
            is_category = isinstance(channel, discord.CategoryChannel)
            event_name = "category_create" if is_category else "channel_create"

            if not self.can_fetch_audit(guild.id, event_name):
                await self.move_role_below_bot(guild)
                await asyncio.sleep(2)

            await self.delete_channel_and_ban(channel, executor, delay=1)