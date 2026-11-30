import discord
from discord import app_commands
from discord.ext import commands
from discord.ext.commands import Context
from discord.ui import LayoutView, Container, TextDisplay, Separator
import aiosqlite
import asyncio
from utils.Tools import *
from typing import List, Tuple

DATABASE_PATH  = 'db/customrole.db'
DATABASE_PATH2 = 'db/np.db'

# ── Helpers ───────────────────────────────────────────────────────────────────

def _lv(text: str, accent: int = 0x1A1818) -> LayoutView:
    v = LayoutView(timeout=30)
    v.add_item(Container(TextDisplay(text), accent_color=accent))
    return v

# ── ZEON-style help ───────────────────────────────────────────────────────────

class HelpView(discord.ui.View):
    def __init__(self, ctx: commands.Context):
        super().__init__(timeout=120)
        self.ctx = ctx
        self.message: discord.Message | None = None

    async def _guard(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                "Only the command invoker can use these buttons.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="<<", style=discord.ButtonStyle.secondary, disabled=True)
    async def first_page(self, interaction, button): await interaction.response.defer()

    @discord.ui.button(label="<", style=discord.ButtonStyle.secondary, disabled=True)
    async def prev_page(self, interaction, button): await interaction.response.defer()

    @discord.ui.button(emoji="🗑️", style=discord.ButtonStyle.secondary)
    async def delete_msg(self, interaction: discord.Interaction, button):
        if not await self._guard(interaction): return
        await interaction.message.delete()

    @discord.ui.button(label=">", style=discord.ButtonStyle.secondary, disabled=True)
    async def next_page(self, interaction, button): await interaction.response.defer()

    @discord.ui.button(label=">>", style=discord.ButtonStyle.secondary, disabled=True)
    async def last_page(self, interaction, button): await interaction.response.defer()

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        try:
            await self.message.edit(view=self)
        except Exception:
            pass


def _help_embed(title, description, commands_info, ctx, page="Page 1/1"):
    embed = discord.Embed(title=title, color=discord.Color.from_str("#2b2d31"))
    embed.description = description
    for usage, desc in commands_info:
        embed.add_field(name=f"`{usage}`", value=f"> {desc}", inline=False)
    embed.set_footer(text=f"{page} | Requested by {ctx.author.display_name}")
    return embed


async def send_help(ctx, title, description, commands_info, page="Page 1/1"):
    embed = _help_embed(title, description, commands_info, ctx, page)
    view = HelpView(ctx)
    view.message = await ctx.send(embed=embed, view=view)

# ── Cog ───────────────────────────────────────────────────────────────────────

class Customrole(commands.Cog):

    def __init__(self, bot):
        self.bot              = bot
        self.cooldown         = {}
        self.rate_limit       = {}
        self.rate_limit_timeout = 5
        self.bot.loop.create_task(self.create_tables())

    async def reset_rate_limit(self, user_id):
        await asyncio.sleep(self.rate_limit_timeout)
        self.rate_limit.pop(user_id, None)

    async def add_role(self, *, role_id: int, member: discord.Member):
        if member.guild.me.guild_permissions.manage_roles:
            await member.add_roles(discord.Object(id=role_id), reason="AxioN Customrole | Role Added")
        else:
            raise discord.Forbidden("Bot does not have permission to manage roles.")

    async def remove_role(self, *, role_id: int, member: discord.Member):
        if member.guild.me.guild_permissions.manage_roles:
            await member.remove_roles(discord.Object(id=role_id), reason="AxioN Customrole | Role Removed")
        else:
            raise discord.Forbidden("Bot does not have permission to manage roles.")

    async def add_role2(self, *, role: int, member: discord.Member):
        if member.guild.me.guild_permissions.manage_roles:
            await member.add_roles(discord.Object(id=int(role)), reason="AxioN Customrole | Role Added")

    async def remove_role2(self, *, role: int, member: discord.Member):
        if member.guild.me.guild_permissions.manage_roles:
            await member.remove_roles(discord.Object(id=int(role)), reason="AxioN Customrole | Role Removed")

    async def handle_role_command(self, context: Context, member: discord.Member, role_type: str):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            async with db.execute(
                f"SELECT reqrole, {role_type} FROM roles WHERE guild_id = ?",
                (context.guild.id,),
            ) as cursor:
                data = await cursor.fetchone()

        if not data:
            return await context.reply(view=_lv(
                f"### <:hedwig_wrong:1575869075660214303> Not Configured\n\n"
                f"> Roles configuration is not set up in **{context.guild.name}**.",
                0xFF4444,
            ))

        reqrole_id, role_id = data
        reqrole = context.guild.get_role(reqrole_id)
        role    = context.guild.get_role(role_id)

        if not reqrole:
            return await context.reply(view=_lv(
                f"### <:hedwig_wrong:1575869075660214303> Not Configured\n\n"
                f"> Required role is not set up in **{context.guild.name}**.",
                0xFF4444,
            ))

        if context.author != context.guild.owner and reqrole not in context.author.roles:
            return await context.reply(view=_lv(
                f"### <:hedwig_wrong:1575869075660214303> Access Denied\n\n"
                f"> You need {reqrole.mention} to run this command.",
                0xFF4444,
            ))

        if not role:
            return await context.reply(view=_lv(
                f"### <:hedwig_wrong:1575869075660214303> Role Missing\n\n"
                f"> The `{role_type}` role is not set up in **{context.guild.name}**.",
                0xFF4444,
            ))

        if role not in member.roles:
            await self.add_role2(role=role_id, member=member)
            await context.reply(view=_lv(
                f"### <:Lovebite_Tick:1575858735887159316> Success\n\n"
                f"> **Given** {role.mention} to {member.mention}.",
                0x57F287,
            ))
        else:
            await self.remove_role2(role=role_id, member=member)
            await context.reply(view=_lv(
                f"### <:Lovebite_Tick:1575858735887159316> Success\n\n"
                f"> **Removed** {role.mention} from {member.mention}.",
                0x57F287,
            ))

    async def create_tables(self):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute('''
                CREATE TABLE IF NOT EXISTS roles (
                    guild_id INTEGER PRIMARY KEY,
                    staff    INTEGER,
                    girl     INTEGER,
                    vip      INTEGER,
                    guest    INTEGER,
                    frnd     INTEGER,
                    reqrole  INTEGER
                )
            ''')
            await db.execute('''
                CREATE TABLE IF NOT EXISTS custom_roles (
                    guild_id INTEGER,
                    name     TEXT,
                    role_id  INTEGER,
                    PRIMARY KEY (guild_id, name)
                )
            ''')
            await db.commit()

    async def fetch_role_data(self, guild_id):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            async with db.execute(
                "SELECT staff, girl, vip, guest, frnd, reqrole FROM roles WHERE guild_id = ?",
                (guild_id,),
            ) as cursor:
                return await cursor.fetchone()

    async def update_role_data(self, guild_id, column, value):
        try:
            async with aiosqlite.connect(DATABASE_PATH) as db:
                await db.execute(
                    f"INSERT OR REPLACE INTO roles (guild_id, {column}) VALUES (?, ?) "
                    f"ON CONFLICT(guild_id) DO UPDATE SET {column} = ?",
                    (guild_id, value, value),
                )
                await db.commit()
        except Exception as e:
            print(f"Error updating role data: {e}")

    async def fetch_custom_role_data(self, guild_id):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            async with db.execute(
                "SELECT name, role_id FROM custom_roles WHERE guild_id = ?", (guild_id,)
            ) as cursor:
                return await cursor.fetchall()

    # ── setup group ───────────────────────────────────────────────────────────

    @commands.hybrid_group(name="setup",
                           description="Setups custom roles for the server.",
                           help="Setups custom roles for the server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def set(self, context: Context):
        if context.subcommand_passed is None:
            p = context.clean_prefix
            await send_help(
                context,
                title="Setup [8]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}setup staff <@role>",   "Set the Staff role."),
                    (f"{p}setup girl <@role>",    "Set the Girl role."),
                    (f"{p}setup vip <@role>",     "Set the VIP role."),
                    (f"{p}setup guest <@role>",   "Set the Guest role."),
                    (f"{p}setup friend <@role>",  "Set the Friend role."),
                    (f"{p}setup reqrole <@role>", "Set the required role for custom role commands."),
                    (f"{p}setup config",          "View current custom role configuration."),
                    (f"{p}setup create <name> <@role>", "Create a custom role command."),
                    (f"{p}setup delete <name>",   "Delete a custom role command."),
                    (f"{p}setup list",            "List all custom role commands."),
                    (f"{p}setup reset",           "Reset all custom role configuration."),
                ],
            )
            context.command.reset_cooldown(context)

    @set.command(name="staff", description="Setup staff role in guild", help="Setup staff role in Guild")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    @app_commands.describe(role="Role to be added")
    async def staff(self, context: Context, role: discord.Role) -> None:
        if context.author != context.guild.owner and \
                context.author.top_role.position <= context.guild.me.top_role.position:
            return await context.reply(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> Access Denied\n\n> You must outrank my top role.",
                0xFF4444,
            ))
        await self.update_role_data(context.guild.id, 'staff', role.id)
        await context.reply(view=_lv(
            f"### <:Lovebite_Tick:1575858735887159316> Success\n\n"
            f"> {role.mention} set as **Staff** role.\n"
            f"> Use `staff <user>` to toggle the role on a member.",
            0x57F287,
        ))

    @set.command(name="girl", description="Setup girl role in the Guild", help="Setup girl role in the Guild")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    @app_commands.describe(role="Role to be added")
    async def girl(self, context: Context, role: discord.Role) -> None:
        if context.author != context.guild.owner and \
                context.author.top_role.position <= context.guild.me.top_role.position:
            return await context.reply(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> Access Denied\n\n> You must outrank my top role.",
                0xFF4444,
            ))
        await self.update_role_data(context.guild.id, 'girl', role.id)
        await context.reply(view=_lv(
            f"### <:Lovebite_Tick:1575858735887159316> Success\n\n"
            f"> {role.mention} set as **Girl** role.\n"
            f"> Use `girl <user>` to toggle the role on a member.",
            0x57F287,
        ))

    @set.command(name="vip", description="Setups vip role in the Guild", help="Setups vip role in the Guild")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    @app_commands.describe(role="Role to be added")
    async def vip(self, context: Context, role: discord.Role) -> None:
        if context.author != context.guild.owner and \
                context.author.top_role.position <= context.guild.me.top_role.position:
            return await context.reply(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> Access Denied\n\n> You must outrank my top role.",
                0xFF4444,
            ))
        await self.update_role_data(context.guild.id, 'vip', role.id)
        await context.reply(view=_lv(
            f"### <:Lovebite_Tick:1575858735887159316> Success\n\n"
            f"> {role.mention} set as **VIP** role.\n"
            f"> Use `vip <user>` to toggle the role on a member.",
            0x57F287,
        ))

    @set.command(name="guest", description="Setup guest role in the Guild", help="Setup guest role in the Guild")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    @app_commands.describe(role="Role to be added")
    async def guest(self, context: Context, role: discord.Role) -> None:
        if context.author != context.guild.owner and \
                context.author.top_role.position <= context.guild.me.top_role.position:
            return await context.reply(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> Access Denied\n\n> You must outrank my top role.",
                0xFF4444,
            ))
        await self.update_role_data(context.guild.id, 'guest', role.id)
        await context.reply(view=_lv(
            f"### <:Lovebite_Tick:1575858735887159316> Success\n\n"
            f"> {role.mention} set as **Guest** role.\n"
            f"> Use `guest <user>` to toggle the role on a member.",
            0x57F287,
        ))

    @set.command(name="friend", description="Setup friend role in the Guild", help="Setup friend role in the Guild")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    @app_commands.describe(role="Role to be added")
    async def friend(self, context: Context, role: discord.Role) -> None:
        if context.author != context.guild.owner and \
                context.author.top_role.position <= context.guild.me.top_role.position:
            return await context.reply(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> Access Denied\n\n> You must outrank my top role.",
                0xFF4444,
            ))
        await self.update_role_data(context.guild.id, 'frnd', role.id)
        await context.reply(view=_lv(
            f"### <:Lovebite_Tick:1575858735887159316> Success\n\n"
            f"> {role.mention} set as **Friend** role.\n"
            f"> Use `friend <user>` to toggle the role on a member.",
            0x57F287,
        ))

    @set.command(name="reqrole", description="Setup required role for custom role commands",
                 help="Setup required role for custom role commands")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    @app_commands.describe(role="Role to be added")
    async def req_role(self, context: Context, role: discord.Role) -> None:
        if context.author != context.guild.owner and \
                context.author.top_role.position <= context.guild.me.top_role.position:
            return await context.reply(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> Access Denied\n\n> You must outrank my top role.",
                0xFF4444,
            ))
        await self.update_role_data(context.guild.id, 'reqrole', role.id)
        await context.reply(view=_lv(
            f"### <:Lovebite_Tick:1575858735887159316> Success\n\n"
            f"> {role.mention} set as the **Required Role** for custom role commands in **{context.guild.name}**.",
            0x57F287,
        ))

    @set.command(name="config", description="Shows the current custom role configuration.",
                 help="Shows the current custom role configuration in the Guild.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def config(self, context: Context) -> None:
        role_data = await self.fetch_role_data(context.guild.id)
        if not role_data:
            return await context.reply(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> Not Configured\n\n"
                "> No custom role configuration found in this server.",
                0xFF4444,
            ))

        def role_mention(rid):
            if not rid:
                return "Not set"
            r = context.guild.get_role(rid)
            return r.mention if r else "*(deleted)*"

        lines = [
            f"### Custom Role Config — {context.guild.name}\n",
            f"> **Staff Role:** {role_mention(role_data[0])}",
            f"> **Girl Role:** {role_mention(role_data[1])}",
            f"> **VIP Role:** {role_mention(role_data[2])}",
            f"> **Guest Role:** {role_mention(role_data[3])}",
            f"> **Friend Role:** {role_mention(role_data[4])}",
            f"> **Required Role:** {role_mention(role_data[5])}",
            "\n-# Use commands to assign a role; run again on the same user to remove it.",
        ]
        await context.reply(view=_lv("\n".join(lines), 0x1A1818))

    @set.command(name="create", description="Creates a custom role command.",
                 help="Creates a custom role command")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    @app_commands.describe(name="Command name", role="Role to be assigned")
    async def create(self, context: Context, name: str, role: discord.Role) -> None:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            async with db.execute(
                "SELECT COUNT(*) FROM custom_roles WHERE guild_id = ?", (context.guild.id,)
            ) as cursor:
                count = (await cursor.fetchone())[0]
            if count >= 56:
                return await context.reply(view=_lv(
                    "### <:hedwig_wrong:1575869075660214303> Limit Reached\n\n"
                    "> Maximum 56 custom role commands per server.",
                    0xFF4444,
                ))
            async with db.execute(
                "SELECT name FROM custom_roles WHERE guild_id = ?", (context.guild.id,)
            ) as cursor:
                existing = await cursor.fetchall()
            if any(name == row[0] for row in existing):
                return await context.reply(view=_lv(
                    f"### <:hedwig_wrong:1575869075660214303> Already Exists\n\n"
                    f"> A custom role command named `{name}` already exists.\n"
                    f"> Delete it before creating a new one.",
                    0xFF4444,
                ))
            await db.execute(
                "INSERT INTO custom_roles (guild_id, name, role_id) VALUES (?, ?, ?)",
                (context.guild.id, name, role.id),
            )
            await db.commit()

        await context.reply(view=_lv(
            f"### <:Lovebite_Tick:1575858735887159316> Created\n\n"
            f"> Command `{name}` → {role.mention}\n"
            f"> Use `{name} <user>` to assign/remove the role.\n"
            f"> Works for users with **Manage Roles** permission.",
            0x57F287,
        ))

    @set.command(name="delete", aliases=["remove"],
                 description="Deletes a custom role command.",
                 help="Deletes a custom role command.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    @app_commands.describe(name="Command name to be deleted")
    async def delete(self, context: Context, name: str) -> None:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            async with db.execute(
                "SELECT name FROM custom_roles WHERE guild_id = ? AND name = ?",
                (context.guild.id, name),
            ) as cursor:
                if not await cursor.fetchone():
                    return await context.reply(view=_lv(
                        f"### <:hedwig_wrong:1575869075660214303> Not Found\n\n"
                        f"> No custom role command named `{name}` was found.",
                        0xFF4444,
                    ))
            await db.execute(
                "DELETE FROM custom_roles WHERE guild_id = ? AND name = ?",
                (context.guild.id, name),
            )
            await db.commit()

        await context.reply(view=_lv(
            f"### <:Lovebite_Tick:1575858735887159316> Deleted\n\n"
            f"> Custom role command `{name}` has been removed.",
            0x57F287,
        ))

    @set.command(name="list", description="List all the custom roles setup for the server.",
                 help="List all the custom roles setup for the server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def list(self, context: Context) -> None:
        custom_roles = await self.fetch_custom_role_data(context.guild.id)
        if not custom_roles:
            return await context.reply(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> No Custom Roles\n\n"
                "> No custom roles have been created for this server.",
                0xFF4444,
            ))
        pages = [custom_roles[i:i + 7] for i in range(0, len(custom_roles), 7)]
        total = len(pages)
        for idx, chunk in enumerate(pages):
            lines = [f"### Custom Role Commands — Page {idx + 1}/{total}\n"]
            for name, role_id in chunk:
                role = context.guild.get_role(role_id)
                role_str = role.mention if role else "*(deleted)*"
                lines.append(f"> `{name}` → {role_str}")
            lines.append(f"\n-# Members with Manage Roles can use these commands.")
            lv = LayoutView(timeout=30)
            lv.add_item(Container(TextDisplay("\n".join(lines)), accent_color=0x1A1818))
            await context.reply(view=lv)

    @set.command(name="reset", description="Resets custom role configuration for the server.",
                 help="Resets custom role configuration for the server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def reset(self, context: Context) -> None:
        if context.author != context.guild.owner and \
                context.author.top_role.position <= context.guild.me.top_role.position:
            return await context.reply(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> Access Denied\n\n> You must outrank my top role.",
                0xFF4444,
            ))
        role_data = await self.fetch_role_data(context.guild.id)
        if not role_data:
            return await context.reply(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> Not Configured\n\n"
                "> No configuration found for this server.",
                0xFF4444,
            ))
        removed_roles = []
        role_cols = ["staff", "girl", "vip", "guest", "frnd", "reqrole"]
        for i, col in enumerate(role_cols):
            role_id = role_data[i]
            if role_id:
                role = context.guild.get_role(role_id)
                if role:
                    removed_roles.append(f"> **{col.capitalize()}:** {role.mention}")
                await self.update_role_data(context.guild.id, col, None)
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute("DELETE FROM custom_roles WHERE guild_id = ?", (context.guild.id,))
            await db.commit()
        removed_str = "\n".join(removed_roles) if removed_roles else "> None were previously set."
        await context.reply(view=_lv(
            f"### <:Lovebite_Tick:1575858735887159316> Reset Complete\n\n"
            f"> All custom role commands deleted.\n\n"
            f"**Removed Roles:**\n{removed_str}",
            0x57F287,
        ))

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.content or not message.guild:
            return
        prefixes = await self.bot.get_prefix(message)
        if not prefixes:
            return
        if not any(message.content.startswith(p) for p in prefixes):
            return
        command_name = None
        for prefix in prefixes:
            if message.content.startswith(prefix):
                parts = message.content[len(prefix):].split()
                if parts:
                    command_name = parts[0]
                break
        if not command_name:
            return
        guild_id = message.guild.id
        async with aiosqlite.connect(DATABASE_PATH) as db:
            async with db.execute(
                "SELECT role_id FROM custom_roles WHERE guild_id = ? AND name = ?",
                (guild_id, command_name),
            ) as cursor:
                result = await cursor.fetchone()
        if not result:
            return
        role_id = result[0]
        role    = message.guild.get_role(role_id)
        async with aiosqlite.connect(DATABASE_PATH) as db:
            async with db.execute(
                "SELECT reqrole FROM roles WHERE guild_id = ?", (guild_id,)
            ) as cursor:
                reqrole_result = await cursor.fetchone()
        reqrole_id = reqrole_result[0] if reqrole_result else None
        reqrole    = message.guild.get_role(reqrole_id) if reqrole_id else None
        if reqrole is None:
            await message.channel.send(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> Not Configured\n\n"
                "> The required role is not set up. Use `setup reqrole` first.",
                0xFF4444,
            ))
            return
        if reqrole not in message.author.roles:
            await message.channel.send(view=_lv(
                f"### <:hedwig_wrong:1575869075660214303> Access Denied\n\n"
                f"> You need {reqrole.mention} to use this command.",
                0xFF4444,
            ))
            return
        member = message.mentions[0] if message.mentions else None
        if not member:
            await message.channel.send(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> Missing User\n\n"
                "> Please mention a user to assign the role.",
                0xFF4444,
            ))
            return
        now = asyncio.get_event_loop().time()
        if guild_id in self.cooldown and now - self.cooldown[guild_id] < 10:
            await message.channel.send(
                view=_lv(
                    "### <:MekoTimer:1575871857880600667> Cooldown\n\n> Please wait a moment before using another command.",
                    0xFF4444,
                ),
                delete_after=5,
            )
            return
        self.cooldown[guild_id] = now
        try:
            if role in member.roles:
                await self.remove_role(role_id=role_id, member=member)
                await message.channel.send(view=_lv(
                    f"### <:Lovebite_Tick:1575858735887159316> Success\n\n"
                    f"> **Removed** {role.mention} from {member.mention}.",
                    0x57F287,
                ))
            else:
                await self.add_role(role_id=role_id, member=member)
                await message.channel.send(view=_lv(
                    f"### <:Lovebite_Tick:1575858735887159316> Success\n\n"
                    f"> **Added** {role.mention} to {member.mention}.",
                    0x57F287,
                ))
        except discord.Forbidden:
            await message.channel.send(view=_lv(
                "### <:hedwig_wrong:1575869075660214303> No Permission\n\n"
                "> I don't have permission to manage this role.",
                0xFF4444,
            ))

    @commands.hybrid_command(name="staff", aliases=['official'],
                             description="Gives the staff role to the user.",
                             help="Gives the staff role to the user.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def _staff(self, context: Context, member: discord.Member) -> None:
        await self.handle_role_command(context, member, 'staff')

    @commands.hybrid_command(name="girl", aliases=['qt'],
                             description="Gives the girl role to the user.",
                             help="Gives the girl role to the user.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def _girl(self, context: Context, member: discord.Member) -> None:
        await self.handle_role_command(context, member, 'girl')

    @commands.hybrid_command(name="vip",
                             description="Gives the VIP role to the user.",
                             help="Gives the VIP role to the user.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def _vip(self, context: Context, member: discord.Member) -> None:
        await self.handle_role_command(context, member, 'vip')

    @commands.hybrid_command(name="guest",
                             description="Gives the guest role to the user.",
                             help="Gives the guest role to the user.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def _guest(self, context: Context, member: discord.Member) -> None:
        await self.handle_role_command(context, member, 'guest')

    @commands.hybrid_command(name="friend", aliases=['frnd'],
                             description="Gives the friend role to the user.",
                             help="Gives the friend role to the user.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def _friend(self, context: Context, member: discord.Member) -> None:
        await self.handle_role_command(context, member, 'frnd')


async def setup(bot):
    await bot.add_cog(Customrole(bot))