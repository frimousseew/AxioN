import discord
from discord.ext import commands, tasks
import aiosqlite
from cogs.antinuke.whitelist_utils import is_whitelisted
import asyncio
import datetime
import json

class AntiChannelDelete(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.channel_snapshots = {}
        self.nuke_detection = {}
        self.emergency_lockdown = {}
        self.active_recoveries = set()  # The lock to prevent concurrent spam
        
        # Start background task safely
        self.snapshot_task.start()

    def cog_unload(self):
        self.snapshot_task.cancel()

    @tasks.loop(minutes=5)
    async def snapshot_task(self):
        """Periodically take snapshots of all protected guilds"""
        for guild in self.bot.guilds:
            try:
                async with aiosqlite.connect('db/anti.db') as db:
                    async with db.execute("SELECT status FROM antinuke WHERE guild_id = ?", (guild.id,)) as cursor:
                        antinuke_status = await cursor.fetchone()
                    if antinuke_status and antinuke_status[0]:
                        await self.take_channel_snapshot(guild)
            except Exception:
                continue

    @snapshot_task.before_loop
    async def before_snapshot_task(self):
        await self.bot.wait_until_ready()

    async def take_channel_snapshot(self, guild):
        """Take a snapshot of all channels for recovery purposes"""
        try:
            snapshot = {
                'categories': [{'id': c.id, 'name': c.name, 'position': c.position} for c in guild.categories],
                'text_channels': [{'id': c.id, 'name': c.name, 'topic': c.topic, 'category_id': c.category.id if c.category else None, 'nsfw': c.nsfw} for c in guild.text_channels],
                'voice_channels': [{'id': c.id, 'name': c.name, 'category_id': c.category.id if c.category else None, 'bitrate': c.bitrate, 'user_limit': c.user_limit} for c in guild.voice_channels],
            }
            self.channel_snapshots[guild.id] = snapshot

            async with aiosqlite.connect('db/anti.db') as db:
                await db.execute('''CREATE TABLE IF NOT EXISTS channel_snapshots 
                                   (guild_id INTEGER PRIMARY KEY, snapshot_data TEXT, created_at TIMESTAMP)''')
                await db.execute('INSERT OR REPLACE INTO channel_snapshots VALUES (?, ?, ?)',
                                 (guild.id, json.dumps(snapshot), datetime.datetime.now(datetime.timezone.utc)))
                await db.commit()
        except Exception:
            pass

    async def detect_nuke_attempt(self, guild_id):
        """Detect if a nuke attempt is happening"""
        now = datetime.datetime.now(datetime.timezone.utc)
        self.nuke_detection.setdefault(guild_id, []).append(now)

        # Clear old events older than 30 seconds
        self.nuke_detection[guild_id] = [
            event for event in self.nuke_detection[guild_id]
            if (now - event).total_seconds() <= 30
        ]
        # Requires at least 3 rapid deletions to count as a full nuke
        return len(self.nuke_detection[guild_id]) >= 3

    async def emergency_lockdown_guild(self, guild, executor):
        if guild.id in self.emergency_lockdown:
            return
        self.emergency_lockdown[guild.id] = True

        dangerous_perms = discord.Permissions(administrator=False, manage_channels=False, manage_roles=False, ban_members=False, kick_members=False)
        bot_top_role = guild.me.top_role

        for role in guild.roles:
            if role.position < bot_top_role.position and not role.is_default():
                try:
                    if role.permissions.administrator or role.permissions.manage_channels:
                        await role.edit(permissions=dangerous_perms, reason="Emergency lockdown - Nuke detected")
                except:
                    continue

        if executor and getattr(executor, 'bot', False):
            try:
                await guild.ban(executor, reason="Bot nuke attempt detected - Emergency ban")
            except:
                pass

    async def full_server_recovery(self, guild):
        """Recover entire server structure from snapshot safely"""
        if guild.id in self.active_recoveries:
            return False  # Already recovering, prevent duplicates
            
        self.active_recoveries.add(guild.id)
        
        try:
            if guild.id not in self.channel_snapshots:
                async with aiosqlite.connect('db/anti.db') as db:
                    async with db.execute('SELECT snapshot_data FROM channel_snapshots WHERE guild_id = ?', (guild.id,)) as cursor:
                        row = await cursor.fetchone()
                        if row:
                            self.channel_snapshots[guild.id] = json.loads(row[0])
                        else:
                            return False

            snapshot = self.channel_snapshots[guild.id]
            category_map = {}
            
            # Fetch current channel names to avoid duplicates
            current_category_names = [c.name for c in guild.categories]
            current_text_names = [c.name for c in guild.text_channels]
            current_voice_names = [c.name for c in guild.voice_channels]

            # Restore Categories
            for cat_data in snapshot['categories']:
                if cat_data['name'] not in current_category_names:
                    try:
                        new_cat = await guild.create_category(name=cat_data['name'])
                        category_map[cat_data['id']] = new_cat
                    except:
                        pass

            # Restore Text Channels
            for ch_data in snapshot['text_channels']:
                if ch_data['name'] not in current_text_names:
                    try:
                        cat = category_map.get(ch_data['category_id'])
                        await guild.create_text_channel(name=ch_data['name'], category=cat, topic=ch_data.get('topic'), nsfw=ch_data.get('nsfw', False))
                    except:
                        pass

            # Restore Voice Channels
            for ch_data in snapshot['voice_channels']:
                if ch_data['name'] not in current_voice_names:
                    try:
                        cat = category_map.get(ch_data['category_id'])
                        await guild.create_voice_channel(name=ch_data['name'], category=cat, bitrate=min(ch_data.get('bitrate', 64000), 384000))
                    except:
                        pass

            return True

        finally:
            # Always remove the lock when finished
            self.active_recoveries.discard(guild.id)
            if guild.id in self.emergency_lockdown:
                del self.emergency_lockdown[guild.id]

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        guild = channel.guild

        # Prevent reacting if we are in active recovery phase
        if guild.id in self.active_recoveries:
            return

        async with aiosqlite.connect('db/anti.db') as db:
            async with db.execute("SELECT status FROM antinuke WHERE guild_id = ?", (guild.id,)) as cursor:
                status = await cursor.fetchone()
            if not status or not status[0]:
                return

            is_nuke_attempt = await self.detect_nuke_attempt(guild.id)
            executor = None

            if guild.me.guild_permissions.view_audit_log:
                now = datetime.datetime.now(datetime.timezone.utc)
                async for entry in guild.audit_logs(action=discord.AuditLogAction.channel_delete, limit=3):
                    if entry.target.id == channel.id and (now - entry.created_at).total_seconds() <= 30:
                        executor = entry.user
                        break

            if executor:
                if executor.id in {guild.owner_id, self.bot.user.id}:
                    return

                async with db.execute("SELECT owner_id FROM extraowners WHERE guild_id = ? AND owner_id = ?", (guild.id, executor.id)) as cursor:
                    if await cursor.fetchone():
                        return

                if await is_whitelisted(db, guild, executor, "chdl"):
                    return

            # Nuke Protocol
            if is_nuke_attempt or (executor and getattr(executor, 'bot', False)):
                if executor:
                    await self.emergency_lockdown_guild(guild, executor)

                # Lower threshold check - checks categories as well to see if server was wiped clean
                total_current_elements = len(guild.channels) + len(guild.categories)
                snapshot_data = self.channel_snapshots.get(guild.id, {})
                total_snapshot_elements = len(snapshot_data.get('text_channels', [])) + len(snapshot_data.get('categories', []))

                if total_current_elements <= 2 and total_snapshot_elements > 5:
                    await self.full_server_recovery(guild)
                    return 

                if executor:
                    try:
                        await guild.ban(executor, reason="NUKE ATTEMPT DETECTED")
                    except:
                        pass

            # Standard singular recreate
            await self.recreate_channel_and_ban(channel, executor)

    async def recreate_channel_and_ban(self, channel, executor):
        guild = channel.guild
        try:
            if isinstance(channel, discord.TextChannel):
                await guild.create_text_channel(name=channel.name, category=channel.category, reason="Anti-Nuke Restore")
            elif isinstance(channel, discord.VoiceChannel):
                await guild.create_voice_channel(name=channel.name, category=channel.category, reason="Anti-Nuke Restore")
            elif isinstance(channel, discord.CategoryChannel):
                await guild.create_category(name=channel.name, position=channel.position, reason="Anti-Nuke Restore")
        except:
            pass

        if executor and not executor.bot:
            try:
                await guild.ban(executor, reason="Anti-Nuke | Unauthorized Channel/Category Deletion")
            except:
                pass

async def setup(bot):
    await bot.add_cog(AntiChannelDelete(bot))