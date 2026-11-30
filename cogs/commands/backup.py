import discord
from discord.ext import commands
from discord.ui import View, Select, Button
from datetime import datetime
import sqlite3
import random
import string
import aiohttp
import asyncio
import logging
import json
import io
import os

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

DB_PATH = os.path.join("db", "backup.db")

OWNER_IDS = [1465650123320066182]
GUILD_ID = 1505901375207374924

# ──────────────────────────────────────────────
# Custom emoji constants
# ──────────────────────────────────────────────
E_CROSS  = "<:crossout:1575858163004088370>"
E_TICK   = "<:Lovebite_Tick:1575858735887159316>"
E_WARN   = "<:warn:1512680496491003924>"


# ──────────────────────────────────────────────
# Database setup
# ──────────────────────────────────────────────

def get_db():
    """Return a thread-local SQLite connection."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Create the backups table if it doesn't exist."""
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS backups (
                backup_id   TEXT PRIMARY KEY,
                guild_id    INTEGER NOT NULL,
                guild_name  TEXT NOT NULL,
                creator_id  INTEGER NOT NULL,
                created_at  TEXT NOT NULL,
                roles       TEXT NOT NULL DEFAULT '[]',
                categories  TEXT NOT NULL DEFAULT '[]',
                channels    TEXT NOT NULL DEFAULT '[]',
                emojis      TEXT NOT NULL DEFAULT '[]'
            )
        """)
        conn.commit()


def generate_backup_id(length=8):
    """Generate a unique backup ID."""
    with get_db() as conn:
        while True:
            backup_id = ''.join(random.choices(string.ascii_letters + string.digits, k=length))
            row = conn.execute(
                "SELECT 1 FROM backups WHERE backup_id = ?", (backup_id,)
            ).fetchone()
            if not row:
                return backup_id


def count_user_backups(creator_id: int) -> int:
    with get_db() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM backups WHERE creator_id = ?", (creator_id,)
        ).fetchone()
        return row[0] if row else 0


def get_user_backups(creator_id: int) -> list:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM backups WHERE creator_id = ?", (creator_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_backup(backup_id: str) -> dict | None:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM backups WHERE backup_id = ?", (backup_id,)
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        for field in ("roles", "categories", "channels", "emojis"):
            data[field] = json.loads(data[field])
        data["created_at"] = datetime.fromisoformat(data["created_at"])
        return data


def get_backup_owned(backup_id: str, creator_id: int) -> dict | None:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM backups WHERE backup_id = ? AND creator_id = ?",
            (backup_id, creator_id)
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        for field in ("roles", "categories", "channels", "emojis"):
            data[field] = json.loads(data[field])
        data["created_at"] = datetime.fromisoformat(data["created_at"])
        return data


def insert_backup(backup_id, guild_id, guild_name, creator_id, roles, categories, channels, emojis):
    created_at = datetime.utcnow().isoformat()
    with get_db() as conn:
        conn.execute(
            """INSERT INTO backups
               (backup_id, guild_id, guild_name, creator_id, created_at, roles, categories, channels, emojis)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                backup_id, guild_id, guild_name, creator_id, created_at,
                json.dumps(roles), json.dumps(categories),
                json.dumps(channels), json.dumps(emojis)
            )
        )
        conn.commit()


def delete_backup(backup_id: str, creator_id: int) -> bool:
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM backups WHERE backup_id = ? AND creator_id = ?",
            (backup_id, creator_id)
        )
        conn.commit()
        return cur.rowcount > 0


def transfer_backup(backup_id: str, old_creator: int, new_creator: int) -> bool:
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE backups SET creator_id = ? WHERE backup_id = ? AND creator_id = ?",
            (new_creator, backup_id, old_creator)
        )
        conn.commit()
        return cur.rowcount > 0


def get_latest_backup() -> dict | None:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM backups ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        for field in ("roles", "categories", "channels", "emojis"):
            data[field] = json.loads(data[field])
        data["created_at"] = datetime.fromisoformat(data["created_at"])
        return data


def count_all_backups() -> int:
    with get_db() as conn:
        row = conn.execute("SELECT COUNT(*) FROM backups").fetchone()
        return row[0] if row else 0


# ──────────────────────────────────────────────
# Cog
# ──────────────────────────────────────────────

class Backup(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.session = aiohttp.ClientSession()
        init_db()

    async def cog_unload(self):
        await self.session.close()
        logger.info("Backup cog unloaded.")

    def is_admin(self, ctx):
        return ctx.author.guild_permissions.administrator or ctx.author.id in OWNER_IDS

    def is_owner(self, user_id):
        return user_id in OWNER_IDS

    async def post_status(self, dest, msg, color=0x000000):
        embed = discord.Embed(description=msg, color=color)
        try:
            await dest.send(embed=embed)
        except discord.HTTPException as e:
            logger.warning(f"Failed to send status: {e}")

    async def safe_delete(self, obj, status_channel):
        if isinstance(obj, discord.Role):
            bot_member = status_channel.guild.get_member(self.bot.user.id)
            if bot_member and obj == bot_member.top_role:
                logger.debug(f"Skipping deletion of bot's own role: {obj.name}")
                return
        try:
            await obj.delete()
            await asyncio.sleep(0.5)
        except discord.HTTPException as e:
            await self.post_status(
                status_channel,
                f"{E_WARN} Failed to delete {obj}: {e}",
                0x000000
            )

    async def create_emoji_with_retry(self, guild, name, image, status, retries=3):
        for attempt in range(retries):
            try:
                await guild.create_custom_emoji(name=name, image=image)
                await asyncio.sleep(0.5)
                return True
            except discord.HTTPException as e:
                if e.status == 429 and attempt < retries - 1:
                    retry_after = e.retry_after if hasattr(e, "retry_after") else 5
                    await self.post_status(
                        status,
                        f"{E_WARN} Rate limit on emoji {name}, retrying in {retry_after}s...",
                        0x000000
                    )
                    await asyncio.sleep(retry_after)
                    continue
                await self.post_status(
                    status,
                    f"{E_WARN} Failed to create emoji {name}: {e}",
                    0x000000
                )
                return False

    # ──────────────────────────────────────────────
    # b!backup  (shows help)
    # ──────────────────────────────────────────────
    @commands.group(name="backup", invoke_without_command=True)
    async def backup(self, ctx):
        """Manage server backups."""
        prefix = ctx.prefix
        embed = discord.Embed(
            title="Backup Commands",
            color=0x5865f2,
            description="Use the commands below to manage server backups."
        )
        embed.add_field(
            name="Commands",
            value=(
                f"`{prefix}backup create` — Create a new backup\n"
                f"`{prefix}backup load <id>` — Restore a backup\n"
                f"`{prefix}backup list` — List your backups\n"
                f"`{prefix}backup delete <id>` — Delete a backup\n"
                f"`{prefix}backup info <id>` — View backup details\n"
                f"`{prefix}backup preview <id>` — Preview backup contents\n"
                f"`{prefix}backup verify <id>` — Verify backup integrity\n"
                f"`{prefix}backup export <id>` — Export backup as JSON\n"
                f"`{prefix}backup import` — Import backup from JSON file\n"
                f"`{prefix}backup transfer <id> <@user>` — Transfer backup ownership\n"
                f"`{prefix}backup stats` — View backup statistics"
            ),
            inline=False
        )
        embed.set_footer(text="Administrator permissions required for most commands.")
        await ctx.send(embed=embed)

    # ──────────────────────────────────────────────
    # b!backup create
    # ──────────────────────────────────────────────
    @backup.command(name="create")
    @commands.cooldown(1, 30, commands.BucketType.user)
    @commands.guild_only()
    async def create(self, ctx):
        """Create a new server backup."""
        if not self.is_admin(ctx):
            return await ctx.send(f"{E_CROSS} Administrator permissions required.")

        user_backup_count = count_user_backups(ctx.author.id)
        if user_backup_count >= 2:
            user_backups = get_user_backups(ctx.author.id)
            embed = discord.Embed(
                title="Backup Limit Reached",
                color=0x000000,
                description="**You've reached the maximum of 2 backups!**\n*Delete one backup to create a new one.*"
            )
            embed.add_field(
                name="Your Current Backups",
                value="\n".join(f"{E_TICK} `{b['backup_id']}` - *{b['guild_name']}*" for b in user_backups),
                inline=False
            )
            embed.set_footer(text=f"Tip: Use '{ctx.prefix}backup delete <id>' to remove a backup")
            return await ctx.send(embed=embed)

        guild = ctx.guild

        # Collect roles
        roles = [
            {
                "id": r.id, "name": r.name, "permissions": r.permissions.value,
                "color": r.color.value, "hoist": r.hoist,
                "mentionable": r.mentionable, "position": r.position
            }
            for r in guild.roles if not r.is_default()
        ]

        # Collect categories (store id so restore can map by id, not just name)
        categories = [{"id": c.id, "name": c.name, "position": c.position} for c in guild.categories]

        # Collect channels (categorised + uncategorised)
        channels = []

        def _collect_channel(ch, category_id):
            overwrites = [
                {
                    "id": t.id,
                    "type": "role" if isinstance(t, discord.Role) else "member",
                    "allow": p.pair()[0].value,
                    "deny": p.pair()[1].value
                }
                for t, p in ch.overwrites.items()
            ]
            if isinstance(ch, discord.TextChannel):
                channels.append({
                    "name": ch.name, "type": "text", "topic": ch.topic,
                    "slowmode": ch.slowmode_delay, "nsfw": ch.nsfw,
                    "category_id": category_id, "overwrites": overwrites
                })
            elif isinstance(ch, discord.VoiceChannel):
                channels.append({
                    "name": ch.name, "type": "voice",
                    "bitrate": min(ch.bitrate, 96000),
                    "user_limit": ch.user_limit,
                    "category_id": category_id, "overwrites": overwrites
                })

        for cat in guild.categories:
            for ch in cat.channels:
                _collect_channel(ch, cat.id)

        # Also capture channels that are not inside any category
        for ch in guild.channels:
            if ch.category is None and not isinstance(ch, discord.CategoryChannel):
                _collect_channel(ch, None)

        # Collect emojis
        emojis = [{"name": e.name, "url": str(e.url)} for e in guild.emojis]

        # Generate ID and save
        backup_id = generate_backup_id()
        try:
            insert_backup(
                backup_id=backup_id,
                guild_id=guild.id,
                guild_name=guild.name,
                creator_id=ctx.author.id,
                roles=roles,
                categories=categories,
                channels=channels,
                emojis=emojis
            )
        except Exception as e:
            logger.error(f"Failed to insert backup: {e}")
            return await ctx.send(f"{E_CROSS} Failed to save backup to database: `{e}`")

        embed = discord.Embed(
            title=f"{E_TICK} Backup Created Successfully!",
            color=0x000000,
            description=f"**Your server backup is ready!**\n**Backup ID:** `{backup_id}`"
        )
        embed.add_field(
            name="Backup Contents",
            value=(
                f"**{len(roles)}** roles\n"
                f"**{len(categories)}** categories\n"
                f"**{len(channels)}** channels\n"
                f"**{len(emojis)}** emojis"
            ),
            inline=True
        )
        embed.add_field(
            name="Server",
            value=f"**{guild.name}**\nCreated by {ctx.author.mention}",
            inline=True
        )
        embed.set_thumbnail(url=guild.icon.url if guild.icon else None)
        embed.set_footer(text=f"Use '{ctx.prefix}backup load {backup_id}' to restore this backup")
        embed.timestamp = datetime.utcnow()
        await ctx.send(embed=embed)

    # ──────────────────────────────────────────────
    # b!backup list
    # ──────────────────────────────────────────────
    @backup.command(name="list")
    @commands.guild_only()
    async def list_backups(self, ctx):
        """List all your server backups."""
        backups = get_user_backups(ctx.author.id)
        if not backups:
            return await ctx.send(f"{E_CROSS} No backups found.")

        embed = discord.Embed(
            title="Your Server Backups",
            color=0x5865f2,
            description="*Here are all your saved server backups:*"
        )
        backup_list = []
        for b in backups:
            created_at = b.get("created_at")
            if isinstance(created_at, str):
                created_at = datetime.fromisoformat(created_at)
            created_date = created_at.strftime("%m/%d/%Y") if created_at else "Unknown"
            backup_list.append(
                f"{E_TICK} **`{b['backup_id']}`**\n   *{b['guild_name']}*\n   *Created: {created_date}*"
            )
        embed.add_field(
            name="Available Backups",
            value="\n\n".join(backup_list) if backup_list else "No backups found",
            inline=False
        )
        embed.set_footer(text=f"Use '{ctx.prefix}backup info <id>' for detailed information")
        await ctx.send(embed=embed)

    # ──────────────────────────────────────────────
    # b!backup delete <id>
    # ──────────────────────────────────────────────
    @backup.command(name="delete")
    @commands.guild_only()
    async def delete(self, ctx, backup_id: str):
        """Delete a server backup by ID."""
        deleted = delete_backup(backup_id, ctx.author.id)
        if deleted:
            embed = discord.Embed(
                title="Backup Deleted Successfully",
                color=0x27ae60,
                description=f"**Backup ID:** `{backup_id}`\n*The backup has been permanently removed.*"
            )
            embed.set_footer(text="You now have an available backup slot")
            await ctx.send(embed=embed)
        else:
            if self.is_admin(ctx):
                with get_db() as conn:
                    cur = conn.execute("DELETE FROM backups WHERE backup_id = ?", (backup_id,))
                    conn.commit()
                if cur.rowcount:
                    return await ctx.send(
                        f"{E_TICK} Backup `{backup_id}` deleted (admin override)."
                    )
            embed = discord.Embed(
                title=f"{E_CROSS} Deletion Failed",
                color=0xe74c3c,
                description=(
                    f"**Backup ID:** `{backup_id}`\n"
                    "*Backup not found or you don't have permission to delete it.*"
                )
            )
            await ctx.send(embed=embed)

    # ──────────────────────────────────────────────
    # b!backup info <id>
    # ──────────────────────────────────────────────
    @backup.command(name="info")
    @commands.guild_only()
    async def info(self, ctx, backup_id: str):
        """View details of a server backup by ID."""
        if not self.is_admin(ctx):
            return await ctx.send(f"{E_CROSS} Administrator permissions required.")

        backup = get_backup(backup_id)
        if not backup:
            return await ctx.send(f"{E_CROSS} Backup not found.")

        embed = discord.Embed(
            title="Backup Information",
            color=0x45b7d1,
            description=f"**Backup ID:** `{backup_id}`"
        )
        embed.add_field(
            name="Server Details",
            value=(
                f"**Name:** {backup['guild_name']}\n"
                f"**Creator:** <@{backup['creator_id']}>\n"
                f"**Created:** {backup['created_at'].strftime('%B %d, %Y at %H:%M UTC')}"
            ),
            inline=False
        )
        embed.add_field(name="Roles",      value=f"**{len(backup['roles'])}** roles",           inline=True)
        embed.add_field(name="Categories", value=f"**{len(backup['categories'])}** categories", inline=True)
        embed.add_field(name="Channels",   value=f"**{len(backup['channels'])}** channels",     inline=True)
        embed.add_field(name="Emojis",     value=f"**{len(backup['emojis'])}** emojis",         inline=True)
        embed.add_field(name="Storage",    value="SQLite (local)",                               inline=True)
        embed.add_field(name="Status",     value=f"{E_TICK} Ready to load",                     inline=True)
        embed.set_footer(text=f"Use '{ctx.prefix}backup load {backup_id}' to restore this backup")
        embed.timestamp = backup["created_at"]
        await ctx.send(embed=embed)

    # ──────────────────────────────────────────────
    # b!backup transfer <id> <@user>
    # ──────────────────────────────────────────────
    @backup.command(name="transfer")
    @commands.guild_only()
    async def transfer(self, ctx, backup_id: str, user: discord.User):
        """Transfer a server backup to another user."""
        if not self.is_admin(ctx):
            return await ctx.send(f"{E_CROSS} Administrator permissions required.")

        success = transfer_backup(backup_id, ctx.author.id, user.id)
        if success:
            embed = discord.Embed(
                title="Backup Transferred Successfully",
                color=0x27ae60,
                description=f"**Backup ID:** `{backup_id}`\n*Ownership transferred to {user.mention}*"
            )
            embed.add_field(
                name="Transfer Details",
                value=f"**From:** {ctx.author.mention}\n**To:** {user.mention}\n**Status:** {E_TICK} Complete",
                inline=False
            )
            await ctx.send(embed=embed)
        else:
            embed = discord.Embed(
                title=f"{E_CROSS} Transfer Failed",
                color=0xe74c3c,
                description=f"**Backup ID:** `{backup_id}`\n*Backup not found or not owned by you.*"
            )
            await ctx.send(embed=embed)

    # ──────────────────────────────────────────────
    # b!backup preview <id>
    # ──────────────────────────────────────────────
    @backup.command(name="preview")
    @commands.guild_only()
    async def preview(self, ctx, backup_id: str):
        """Preview the contents of a server backup."""
        if not self.is_admin(ctx):
            return await ctx.send(f"{E_CROSS} Administrator permissions required.")

        backup = get_backup(backup_id)
        if not backup:
            return await ctx.send(f"{E_CROSS} Backup not found.")

        embed = discord.Embed(
            title="Backup Preview",
            color=0xf39c12,
            description=(
                f"**Backup ID:** `{backup_id}`\n"
                f"**Server:** {backup['guild_name']}\n"
                f"**Creator:** <@{backup['creator_id']}>\n"
                f"**Created:** {backup['created_at'].strftime('%B %d, %Y')}"
            )
        )

        def truncate_list(items, key, max_chars=1000):
            result = []
            total_chars = 0
            for item in items:
                line = (
                    f"- {item[key]} (Position: {item['position']})"
                    if key == "name" and "position" in item
                    else f"- {item[key]}"
                )
                if total_chars + len(line) + 1 > max_chars:
                    break
                result.append(line)
                total_chars += len(line) + 1
            if len(items) > len(result):
                result.append(f"...and {len(items) - len(result)} more")
            return "\n".join(result) or "None"

        embed.add_field(name="Roles",      value=truncate_list(backup["roles"],      "name"), inline=False)
        embed.add_field(name="Categories", value=truncate_list(backup["categories"], "name"), inline=False)
        embed.add_field(name="Channels",   value=truncate_list(backup["channels"],   "name"), inline=False)
        embed.add_field(name="Emojis",     value=truncate_list(backup["emojis"],     "name"), inline=False)
        await ctx.send(embed=embed)

    # ──────────────────────────────────────────────
    # b!backup export <id>
    # ──────────────────────────────────────────────
    @backup.command(name="export")
    @commands.guild_only()
    async def export(self, ctx, backup_id: str):
        """Export a server backup as a JSON file."""
        if not self.is_admin(ctx):
            return await ctx.send(f"{E_CROSS} Administrator permissions required.")

        backup = get_backup_owned(backup_id, ctx.author.id)
        if not backup:
            return await ctx.send(f"{E_CROSS} Backup not found or not owned by you.")

        backup["created_at"] = backup["created_at"].isoformat()
        backup_data = json.dumps(backup, indent=2, default=str).encode()

        if len(backup_data) > 8 * 1024 * 1024:
            return await ctx.send(f"{E_CROSS} Backup too large to export.")

        file = discord.File(io.BytesIO(backup_data), filename=f"backup_{backup_id}.json")
        embed = discord.Embed(
            title="Backup Exported Successfully",
            color=0x3498db,
            description=f"**Backup ID:** `{backup_id}`\n*Your backup has been exported as a JSON file.*"
        )
        embed.add_field(
            name="File Details",
            value=(
                f"**Filename:** `backup_{backup_id}.json`\n"
                f"**Format:** JSON\n"
                f"**Size:** {len(backup_data):,} bytes"
            ),
            inline=False
        )
        embed.set_footer(text=f"Use '{ctx.prefix}backup import' to import this file on another server")
        await ctx.send(embed=embed, file=file)

    # ──────────────────────────────────────────────
    # b!backup import  (attach JSON file to message)
    # ──────────────────────────────────────────────
    @backup.command(name="import")
    @commands.cooldown(1, 30, commands.BucketType.user)
    @commands.guild_only()
    async def import_backup(self, ctx):
        """Import a server backup from a JSON file attachment."""
        if not self.is_admin(ctx):
            return await ctx.send(f"{E_CROSS} Administrator permissions required.")
        if not ctx.message.attachments:
            return await ctx.send(f"{E_CROSS} Please attach a JSON file to your message.")

        attachment = ctx.message.attachments[0]
        if not attachment.filename.endswith(".json"):
            return await ctx.send(f"{E_CROSS} File must be a .json file.")

        try:
            backup_data = json.loads(await attachment.read())
        except json.JSONDecodeError:
            return await ctx.send(f"{E_CROSS} Invalid JSON file.")

        required_fields = ["guild_id", "guild_name", "roles", "categories", "channels", "emojis"]
        for field in required_fields:
            if field not in backup_data or not isinstance(backup_data[field], (list, int, str)):
                return await ctx.send(
                    f"{E_CROSS} Invalid backup: `{field}` missing or incorrect type."
                )

        for role in backup_data["roles"]:
            if not isinstance(role.get("position", -1), int) or role["position"] < 1:
                role["position"] = 1
        for channel in backup_data["channels"]:
            if channel["type"] == "voice":
                channel["bitrate"] = min(channel.get("bitrate", 64000), 96000)

        if count_user_backups(ctx.author.id) >= 2:
            return await ctx.send(f"{E_CROSS} You already have 2 backups. Delete one first.")

        new_id = generate_backup_id()
        try:
            insert_backup(
                backup_id=new_id,
                guild_id=int(backup_data["guild_id"]),
                guild_name=backup_data["guild_name"],
                creator_id=ctx.author.id,
                roles=backup_data["roles"],
                categories=backup_data["categories"],
                channels=backup_data["channels"],
                emojis=backup_data["emojis"]
            )
        except Exception as e:
            logger.error(f"Import DB error: {e}")
            return await ctx.send(f"{E_CROSS} Failed to import backup: `{e}`")

        embed = discord.Embed(
            title="Backup Imported Successfully",
            color=0x27ae60,
            description=f"**New Backup ID:** `{new_id}`\n*Your backup has been imported!*"
        )
        embed.add_field(
            name="Import Details",
            value=(
                f"**Server:** {backup_data['guild_name']}\n"
                f"**Roles:** {len(backup_data['roles'])}\n"
                f"**Channels:** {len(backup_data['channels'])}\n"
                f"**Emojis:** {len(backup_data['emojis'])}"
            ),
            inline=False
        )
        embed.set_footer(text=f"Use '{ctx.prefix}backup load {new_id}' to restore")
        await ctx.send(embed=embed)

    # ──────────────────────────────────────────────
    # b!backup verify <id>
    # ──────────────────────────────────────────────
    @backup.command(name="verify")
    @commands.guild_only()
    async def verify(self, ctx, backup_id: str):
        """Verify the integrity of a server backup."""
        if not self.is_admin(ctx):
            return await ctx.send(f"{E_CROSS} Administrator permissions required.")

        backup = get_backup(backup_id)
        if not backup:
            return await ctx.send(f"{E_CROSS} Backup not found.")

        issues = []
        if not backup.get("roles"):
            issues.append("No roles found.")
        if not backup.get("channels"):
            issues.append("No channels found.")
        if not backup.get("categories"):
            issues.append("No categories found.")
        if not backup.get("emojis"):
            issues.append("No emojis found.")
        for role in backup["roles"]:
            if not isinstance(role.get("position"), int) or role["position"] < 1:
                issues.append(f"Invalid position for role `{role['name']}`.")
        for channel in backup["channels"]:
            if channel["type"] == "voice" and channel.get("bitrate", 64000) > 96000:
                issues.append(f"Invalid bitrate for channel `{channel['name']}`.")

        if issues:
            embed = discord.Embed(
                title=f"{E_WARN} Backup Verification Failed",
                color=0xe74c3c,
                description=f"**Backup ID:** `{backup_id}`\n*Found {len(issues)} issue(s):*"
            )
            embed.add_field(
                name="Issues Found",
                value="\n".join(f"{E_WARN} {issue}" for issue in issues),
                inline=False
            )
            embed.set_footer(text="These issues may cause problems during restoration")
        else:
            embed = discord.Embed(
                title=f"{E_TICK} Backup Verification Passed",
                color=0x27ae60,
                description=f"**Backup ID:** `{backup_id}`\n*This backup is valid and ready for restoration!*"
            )
            embed.add_field(
                name="Verification Results",
                value=(
                    f"{E_TICK} All roles have valid positions\n"
                    f"{E_TICK} All channels are properly configured\n"
                    f"{E_TICK} All data integrity checks passed"
                ),
                inline=False
            )
            embed.set_footer(text="This backup can be safely loaded")
        await ctx.send(embed=embed)

    # ──────────────────────────────────────────────
    # b!backup stats
    # ──────────────────────────────────────────────
    @backup.command(name="stats")
    @commands.guild_only()
    async def stats(self, ctx):
        """View statistics about server backups."""
        total_backups = count_all_backups()
        user_backups = count_user_backups(ctx.author.id)
        latest_backup = get_latest_backup()

        embed = discord.Embed(
            title="Backup Statistics",
            color=0x9b59b6,
            description="*System-wide backup statistics and information*"
        )
        embed.add_field(
            name="Global Stats",
            value=(
                f"**Total Backups:** {total_backups:,}\n"
                f"**Latest Backup:** `{latest_backup['backup_id'] if latest_backup else 'None'}`"
            ),
            inline=True
        )
        embed.add_field(
            name="Your Stats",
            value=f"**Your Backups:** {user_backups}/2\n**Remaining Slots:** {2 - user_backups}",
            inline=True
        )
        embed.add_field(
            name="System Info",
            value="**Max per user:** 2\n**Storage:** SQLite (local)",
            inline=True
        )
        if latest_backup:
            embed.set_footer(
                text=f"Most recent backup created: {latest_backup['created_at'].strftime('%B %d, %Y')}"
            )
        await ctx.send(embed=embed)

    # ──────────────────────────────────────────────
    # b!backupdatabase  (owner only, resets DB)
    # ──────────────────────────────────────────────
    @commands.command(name="backupdatabase")
    @commands.guild_only()
    async def backupdatabase(self, ctx):
        """Reset the entire backup database. Bot owner only."""
        if not self.is_owner(ctx.author.id):
            return await ctx.send(f"{E_CROSS} Bot owner only.")
        if ctx.guild.id != GUILD_ID:
            return await ctx.send(
                f"{E_CROSS} Only usable in the designated guild (ID: {GUILD_ID})."
            )
        try:
            with get_db() as conn:
                cur = conn.execute("DELETE FROM backups")
                conn.commit()
            await ctx.send(f"{E_TICK} {cur.rowcount} backup(s) deleted from the database.")
        except Exception as e:
            await ctx.send(f"{E_CROSS} Failed to reset database: `{e}`")

    # ──────────────────────────────────────────────
    # b!backup load <id>
    # ──────────────────────────────────────────────
    @backup.command(name="load")
    @commands.cooldown(1, 30, commands.BucketType.user)
    @commands.guild_only()
    async def load(self, ctx, backup_id: str):
        """Restore a server backup by ID."""
        if not self.is_admin(ctx):
            return await ctx.send(f"{E_CROSS} Administrator permissions required.")

        backup = get_backup(backup_id)
        if not backup:
            return await ctx.send(f"{E_CROSS} Backup not found.")

        class ConfirmView(View):
            def __init__(self_view):
                super().__init__(timeout=180)
                self_view.selection = None
                self_view.timed_out = False

                select = Select(
                    placeholder="Select what to delete before loading backup",
                    min_values=1,
                    max_values=5,
                    options=[
                        discord.SelectOption(label="Roles",      value="roles"),
                        discord.SelectOption(label="Channels",   value="channels"),
                        discord.SelectOption(label="Categories", value="categories"),
                        discord.SelectOption(label="Emojis",     value="emojis"),
                        discord.SelectOption(label="All",        value="all"),
                    ]
                )
                select.callback = self_view.select_callback
                self_view.add_item(select)

                confirm_button = Button(label="Confirm", style=discord.ButtonStyle.green)
                confirm_button.callback = self_view.confirm_callback
                self_view.add_item(confirm_button)

                cancel_button = Button(label="Cancel", style=discord.ButtonStyle.red)
                cancel_button.callback = self_view.cancel_callback
                self_view.add_item(cancel_button)

            async def select_callback(self_view, interaction: discord.Interaction):
                if interaction.user != ctx.author:
                    await interaction.response.send_message(
                        f"{E_CROSS} Only the command author can choose.", ephemeral=True
                    )
                    return
                await interaction.response.defer(ephemeral=True)
                self_view.selection = interaction.data["values"]
                await interaction.followup.send(
                    f"{E_TICK} Selected: {', '.join(self_view.selection)}. Click **Confirm** to proceed.",
                    ephemeral=True
                )

            async def confirm_callback(self_view, interaction: discord.Interaction):
                if interaction.user != ctx.author:
                    await interaction.response.send_message(
                        f"{E_CROSS} Only the command author can confirm.", ephemeral=True
                    )
                    return
                if self_view.selection is None:
                    await interaction.response.send_message(
                        f"{E_CROSS} Please select what to delete first.", ephemeral=True
                    )
                    return
                await interaction.response.defer(ephemeral=True)
                self_view.stop()

            async def cancel_callback(self_view, interaction: discord.Interaction):
                if interaction.user != ctx.author:
                    await interaction.response.send_message(
                        f"{E_CROSS} Only the command author can cancel.", ephemeral=True
                    )
                    return
                await interaction.response.send_message(
                    f"{E_CROSS} Backup loading cancelled.", ephemeral=True
                )
                self_view.selection = None
                self_view.stop()

            async def on_timeout(self_view):
                self_view.timed_out = True
                for item in self_view.children:
                    item.disabled = True

        view = ConfirmView()
        try:
            await ctx.send("Select parts to delete before loading the backup:", view=view)
        except discord.HTTPException as e:
            logger.error(f"Failed to send view: {e}")
            return

        await view.wait()
        if view.selection is None:
            return await ctx.send(
                f"{E_CROSS} Backup loading timed out."
                if view.timed_out
                else f"{E_CROSS} Backup loading cancelled."
            )

        if not ctx.guild.me.guild_permissions.manage_channels:
            return await ctx.send(f"{E_CROSS} Bot lacks Manage Channels permission.")

        # Get or create status channel
        status = discord.utils.get(ctx.guild.channels, name="backup-status")
        if not status:
            try:
                status = await ctx.guild.create_text_channel("backup-status")
            except discord.HTTPException as e:
                logger.error(f"Failed to create status channel: {e}")
                return

        # ── Deletion phase ──
        await self.post_status(status, "Deleting selected parts...")
        try:
            if "all" in view.selection or "channels" in view.selection:
                for ch in list(ctx.guild.channels):
                    if ch.name != "backup-status":
                        await self.safe_delete(ch, status)
            if "all" in view.selection or "roles" in view.selection:
                for r in list(ctx.guild.roles):
                    if not r.is_default():
                        await self.safe_delete(r, status)
            if "all" in view.selection or "emojis" in view.selection:
                for e in list(ctx.guild.emojis):
                    await self.safe_delete(e, status)
            if "all" in view.selection or "categories" in view.selection:
                for cat in list(ctx.guild.categories):
                    await self.safe_delete(cat, status)
        except Exception as e:
            logger.error(f"Deletion error: {e}")
            await self.post_status(status, f"{E_WARN} Error during deletion: {e}", 0x000000)
            return

        # ── Roles ──
        await self.post_status(status, "Restoring roles...")
        old_to_new_role = {}
        bot_member = ctx.guild.get_member(self.bot.user.id)
        if not bot_member:
            await self.post_status(status, f"{E_WARN} Bot member not found.", 0x000000)
            return

        bot_top_pos = bot_member.top_role.position
        if bot_top_pos < len(backup["roles"]):
            await self.post_status(
                status,
                "Adjusting role positions to stay below bot's top role.",
                0x000000
            )

        for r in sorted(backup["roles"], key=lambda x: x["position"], reverse=True):
            if not isinstance(r["position"], int) or r["position"] < 1:
                await self.post_status(
                    status,
                    f"{E_WARN} Invalid position for role {r['name']}. Setting to 1.",
                    0x000000
                )
                r["position"] = 1
            try:
                new_role = await ctx.guild.create_role(
                    name=r["name"],
                    colour=discord.Colour(r["color"]),
                    hoist=r["hoist"],
                    mentionable=r["mentionable"],
                    permissions=discord.Permissions(r.get("permissions", 0))
                )
                old_to_new_role[r["id"]] = new_role
                await asyncio.sleep(0.5)
            except discord.HTTPException as e:
                await self.post_status(
                    status,
                    f"{E_WARN} Failed to create role {r['name']}: {e}",
                    0x000000
                )

        try:
            max_available_pos = bot_top_pos - 1
            sorted_roles = sorted(backup["roles"], key=lambda x: x["position"], reverse=True)
            role_positions = []
            for idx, r_data in enumerate(sorted_roles):
                new_role = old_to_new_role.get(r_data["id"])
                if new_role:
                    orig_pos = max(r_data["position"], 1)
                    new_pos = orig_pos if orig_pos <= max_available_pos else max_available_pos - idx
                    if new_pos < 1:
                        new_pos = 1
                    role_positions.append((new_role, new_pos, orig_pos))

            for role, pos, orig_pos in sorted(role_positions, key=lambda x: x[1], reverse=True):
                try:
                    await role.edit(position=pos)
                    logger.debug(f"Set role {role.name} to position {pos} (original: {orig_pos})")
                    await asyncio.sleep(0.5)
                except discord.HTTPException as e:
                    logger.error(f"Failed to position role {role.name}: {e}")
                    await self.post_status(
                        status,
                        f"{E_WARN} Failed to position role {role.name}: {e}",
                        0x000000
                    )
        except Exception as e:
            logger.error(f"Role positioning error: {e}")
            await self.post_status(status, f"{E_WARN} Failed to set role positions: {e}", 0x000000)

        # ── Categories ──
        await self.post_status(status, "Restoring categories...")
        # Map original category id → newly created CategoryChannel object
        category_map = {}
        for cat_data in sorted(backup["categories"], key=lambda x: x["position"]):
            try:
                category = await ctx.guild.create_category(cat_data["name"])
                # Support both old backups (no "id" key) and new ones
                cat_key = cat_data.get("id") or cat_data["name"]
                category_map[cat_key] = category
                await asyncio.sleep(0.5)
            except discord.HTTPException as e:
                await self.post_status(
                    status,
                    f"{E_WARN} Failed to create category {cat_data['name']}: {e}",
                    0x000000
                )

        # ── Channels ──
        await self.post_status(status, "Restoring channels...")
        for ch_data in backup["channels"]:
            try:
                # Support both new backups (category_id) and old ones (category name string)
                cat_key = ch_data.get("category_id") or ch_data.get("category")
                category = category_map.get(cat_key) if cat_key is not None else None
                overwrites = {}
                for perm in ch_data["overwrites"]:
                    target_id = perm["id"]
                    target = (
                        old_to_new_role.get(target_id)
                        if perm["type"] == "role"
                        else ctx.guild.get_member(target_id)
                    )
                    if target:
                        overwrites[target] = discord.PermissionOverwrite.from_pair(
                            discord.Permissions(perm["allow"]),
                            discord.Permissions(perm["deny"])
                        )
                channel_name = ch_data["name"][:100]
                if ch_data["type"] == "text":
                    await ctx.guild.create_text_channel(
                        name=channel_name,
                        topic=ch_data.get("topic"),
                        slowmode_delay=ch_data.get("slowmode", 0),
                        nsfw=ch_data.get("nsfw", False),
                        category=category,
                        overwrites=overwrites
                    )
                elif ch_data["type"] == "voice":
                    bitrate = min(ch_data.get("bitrate", 64000), 96000)
                    await ctx.guild.create_voice_channel(
                        name=channel_name,
                        bitrate=bitrate,
                        user_limit=ch_data.get("user_limit", 0),
                        category=category,
                        overwrites=overwrites
                    )
                await asyncio.sleep(0.5)
            except discord.HTTPException as e:
                await self.post_status(
                    status,
                    f"{E_WARN} Failed to create channel {ch_data['name']}: {e}",
                    0x000000
                )

        # ── Emojis ──
        await self.post_status(status, "Restoring emojis...")
        for e_data in backup["emojis"]:
            try:
                async with self.session.get(e_data["url"]) as resp:
                    if resp.status == 200:
                        image = await resp.read()
                        await self.create_emoji_with_retry(ctx.guild, e_data["name"], image, status)
                    else:
                        await self.post_status(
                            status,
                            f"{E_WARN} Failed to fetch emoji {e_data['name']}: HTTP {resp.status}",
                            0x000000
                        )
            except aiohttp.ClientError as e:
                await self.post_status(
                    status,
                    f"{E_WARN} Failed to fetch emoji {e_data['name']}: {e}",
                    0x000000
                )

        await self.post_status(status, f"{E_TICK} Backup restoration complete!", 0x000000)


async def setup(bot):
    await bot.add_cog(Backup(bot))