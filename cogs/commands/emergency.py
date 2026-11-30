import discord
from discord.ext import commands
import aiosqlite
from utils.Tools import *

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

# ── Confirm View ──────────────────────────────────────────────────────────────

class EmergencyRestoreView(discord.ui.View):
    def __init__(self, ctx):
        super().__init__(timeout=60)
        self.ctx = ctx
        self.value = None

    @discord.ui.button(label="Yes", style=discord.ButtonStyle.green)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.ctx.author:
            return await interaction.response.send_message("Only the Server Owner can use this button.", ephemeral=True)
        self.value = True
        await interaction.response.defer()
        self.stop()

    @discord.ui.button(label="No", style=discord.ButtonStyle.red)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.ctx.author:
            return await interaction.response.send_message("Only the Server Owner can use this button.", ephemeral=True)
        self.value = False
        await interaction.response.defer()
        self.stop()


class Emergency(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self.db_path = "db/emergency.db"
        self.bot.loop.create_task(self.initialize_database())

    async def initialize_database(self):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS authorised_users (
                    guild_id INTEGER,
                    user_id INTEGER
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS emergency_roles (
                    guild_id INTEGER,
                    role_id INTEGER
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS restore_roles (
                    guild_id INTEGER NOT NULL,
                    role_id INTEGER NOT NULL,
                    disabled_perms TEXT NOT NULL,
                    PRIMARY KEY (guild_id, role_id)
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS role_positions (
                    guild_id INTEGER,
                    role_id INTEGER,
                    previous_position INTEGER
                )
            """)
            await db.commit()

    async def is_guild_owner(self, ctx):
        return ctx.guild and ctx.author.id == ctx.guild.owner_id

    async def is_guild_owner_or_authorised(self, ctx):
        if await self.is_guild_owner(ctx):
            return True
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT 1 FROM authorised_users WHERE guild_id = ? AND user_id = ?",
                (ctx.guild.id, ctx.author.id)
            ) as cursor:
                return await cursor.fetchone() is not None

    # ── emergency group ───────────────────────────────────────────────────────

    @commands.group(name="emergency", aliases=["emg"],
                    help="Lists all the commands in the emergency group.",
                    invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def emergency(self, ctx):
        p = ctx.clean_prefix
        await send_help(
            ctx,
            title="Emergency [5]",
            description=(
                "`<..>` `<required>` | `[..]` `[optional]`\n\n"
                "Designed to protect your server from malicious activity. "
                "Disables dangerous permissions from roles instantly."
            ),
            commands_info=[
                (f"{p}emergency enable",
                 "Enable emergency mode — adds all roles with dangerous permissions to the emergency list."),
                (f"{p}emergency disable",
                 "Disable emergency mode and clear the emergency role list."),
                (f"{p}emergency authorise",
                 "Manage authorized users for executing `emergencysituation`."),
                (f"{p}emergency role",
                 "Manage roles in the emergency list (add/remove/list)."),
                (f"{p}emergencysituation / {p}emgs",
                 "Execute the emergency — disables dangerous perms & moves the largest role to safety.\n"
                 "> Restore with `emgrestore`."),
            ],
        )

    # ── enable ────────────────────────────────────────────────────────────────

    @emergency.command(name="enable", help="Enable emergency mode and add all roles with dangerous permissions.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def enable(self, ctx):
        Olympus = ['1465650123320066182']
        if ctx.author.id != ctx.guild.owner_id and str(ctx.author.id) not in Olympus:
            embed = discord.Embed(title="<:hedwig_wrong:1575869075660214303> Error",
                                  description="Only the server owner can enable emergency mode.", color=0x1A1818)
            return await ctx.reply(embed=embed)

        dangerous_permissions = ["administrator", "ban_members", "kick_members",
                                  "manage_channels", "manage_roles", "manage_guild"]
        roles_added = []

        async with aiosqlite.connect(self.db_path) as db:
            for role in ctx.guild.roles:
                if role.managed or role.is_bot_managed():
                    continue
                if role.position >= ctx.guild.me.top_role.position:
                    continue
                if any(getattr(role.permissions, perm, False) for perm in dangerous_permissions):
                    async with db.execute(
                        "SELECT 1 FROM emergency_roles WHERE guild_id = ? AND role_id = ?",
                        (ctx.guild.id, role.id)
                    ) as cursor:
                        if not await cursor.fetchone():
                            await db.execute(
                                "INSERT INTO emergency_roles (guild_id, role_id) VALUES (?, ?)",
                                (ctx.guild.id, role.id)
                            )
                            roles_added.append(role)
            await db.commit()

        if roles_added:
            description = "\n".join([f"{role.mention}" for role in roles_added])
            embed = discord.Embed(
                title="<:Lovebite_Tick:1575858735887159316> Success",
                description=f"The following roles have been added to the **emergency list**:\n{description}",
                color=0x1A1818
            )
            embed.set_footer(text="Roles with position >= my top role were skipped.",
                             icon_url=self.bot.user.display_avatar.url)
        else:
            embed = discord.Embed(title="<:hedwig_wrong:1575869075660214303> Error",
                                  description="No new roles with dangerous permissions were found.", color=0x1A1818)
        await ctx.reply(embed=embed)

    # ── disable ───────────────────────────────────────────────────────────────

    @emergency.command(name="disable", help="Disable emergency mode and clear the emergency role list.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def disable(self, ctx):
        Olympus = ['1465650123320066182']
        if ctx.author.id != ctx.guild.owner_id and str(ctx.author.id) not in Olympus:
            embed = discord.Embed(title="<:hedwig_wrong:1575869075660214303> Error",
                                  description="Only the server owner can disable emergency mode.", color=0x1A1818)
            return await ctx.reply(embed=embed)

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM emergency_roles WHERE guild_id = ?", (ctx.guild.id,))
            await db.commit()

        embed = discord.Embed(
            title="<:Lovebite_Tick:1575858735887159316> Success",
            description="Emergency mode has been disabled and all emergency roles have been cleared.",
            color=0x1A1818
        )
        await ctx.reply(embed=embed)

    # ── authorise group ───────────────────────────────────────────────────────

    @emergency.group(name="authorise", aliases=["ath"],
                     help="Manage authorized users for emergency actions.",
                     invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def authorise(self, ctx):
        if ctx.subcommand_passed is None:
            p = ctx.clean_prefix
            await send_help(
                ctx,
                title="Emergency Authorise [3]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}emergency authorise add <@user>",    "Add a user to the authorised list (max 5)."),
                    (f"{p}emergency authorise remove <@user>", "Remove a user from the authorised list."),
                    (f"{p}emergency authorise list",           "View all authorised users."),
                ],
            )
            ctx.command.reset_cooldown(ctx)

    @authorise.command(name="add", help="Adds a user to the authorised group.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def authorise_add(self, ctx, member: discord.Member):
        if not await self.is_guild_owner(ctx):
            embed = discord.Embed(title="<:hedwig_wrong:1575869075660214303> Error",
                                  description="Only the server owner can add authorised users.", color=0x1A1818)
            return await ctx.reply(embed=embed)

        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT COUNT(*) FROM authorised_users WHERE guild_id = ?", (ctx.guild.id,)
            ) as cursor:
                count = (await cursor.fetchone())[0]
            if count >= 5:
                embed = discord.Embed(title="<a:WARN:1575859117623353424> Access Denied",
                                      description="Only up to 5 authorised users can be added.", color=0x1A1818)
                return await ctx.reply(embed=embed)

            async with db.execute(
                "SELECT 1 FROM authorised_users WHERE guild_id = ? AND user_id = ?",
                (ctx.guild.id, member.id)
            ) as cursor:
                if await cursor.fetchone():
                    embed = discord.Embed(title="<:hedwig_wrong:1575869075660214303> Error",
                                          description="This user is already authorised.", color=0x1A1818)
                    return await ctx.reply(embed=embed)

            await db.execute(
                "INSERT INTO authorised_users (guild_id, user_id) VALUES (?, ?)", (ctx.guild.id, member.id)
            )
            await db.commit()

        embed = discord.Embed(
            title="<:Lovebite_Tick:1575858735887159316> Success",
            description=f"**{member.display_name}** has been authorised to use `emergency-situation`.",
            color=0x1A1818
        )
        await ctx.reply(embed=embed)

    @authorise.command(name="remove", help="Removes a user from the authorised group.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def authorise_remove(self, ctx, member: discord.Member):
        if not await self.is_guild_owner(ctx):
            embed = discord.Embed(title="<a:WARN:1575859117623353424> Access Denied",
                                  description="Only the server owner can remove authorised users.", color=0x1A1818)
            return await ctx.reply(embed=embed)

        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT 1 FROM authorised_users WHERE guild_id = ? AND user_id = ?",
                (ctx.guild.id, member.id)
            ) as cursor:
                if not await cursor.fetchone():
                    embed = discord.Embed(title="<:hedwig_wrong:1575869075660214303> Error",
                                          description="This user is not authorised.", color=0x1A1818)
                    return await ctx.reply(embed=embed)

            await db.execute(
                "DELETE FROM authorised_users WHERE guild_id = ? AND user_id = ?", (ctx.guild.id, member.id)
            )
            await db.commit()

        embed = discord.Embed(
            title="<:Lovebite_Tick:1575858735887159316> Success",
            description=f"**{member.display_name}** has been removed from the authorised list.",
            color=0x1A1818
        )
        await ctx.reply(embed=embed)

    @authorise.command(name="list", aliases=["view", "config"], help="Lists all authorised users.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def list_authorized(self, ctx):
        if not await self.is_guild_owner(ctx):
            embed = discord.Embed(title="<a:WARN:1575859117623353424> Access Denied",
                                  description="Only the server owner can view authorised users.", color=0x1A1818)
            return await ctx.reply(embed=embed)

        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT user_id FROM authorised_users WHERE guild_id = ?", (ctx.guild.id,)
            )
            authorized_users = await cursor.fetchall()

        if not authorized_users:
            await ctx.reply(embed=discord.Embed(title="Authorized Users",
                                                description="No authorized users found.", color=0x1A1818))
            return

        description = "\n".join([
            f"{index + 1}. [{ctx.guild.get_member(user[0]).name}](https://discord.com/users/{user[0]}) - {user[0]}"
            for index, user in enumerate(authorized_users)
        ])
        await ctx.reply(embed=discord.Embed(title="Authorized Users", description=description, color=0x1A1818))

    # ── role group ────────────────────────────────────────────────────────────

    @emergency.group(name="role", help="Manage roles in the emergency list.",
                     invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def role(self, ctx):
        if ctx.subcommand_passed is None:
            p = ctx.clean_prefix
            await send_help(
                ctx,
                title="Emergency Role [3]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}emergency role add <@role>",    "Add a role to the emergency list (max 25)."),
                    (f"{p}emergency role remove <@role>", "Remove a role from the emergency list."),
                    (f"{p}emergency role list",           "View all roles in the emergency list."),
                ],
            )
            ctx.command.reset_cooldown(ctx)

    @role.command(name="add", help="Adds a role to the emergency role list.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def role_add(self, ctx, role: discord.Role):
        if not await self.is_guild_owner(ctx):
            embed = discord.Embed(title="<a:WARN:1575859117623353424> Access Denied",
                                  description="Only the server owner can add roles to the emergency list.", color=0x1A1818)
            return await ctx.reply(embed=embed)

        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT COUNT(*) FROM emergency_roles WHERE guild_id = ?", (ctx.guild.id,)
            ) as cursor:
                count = (await cursor.fetchone())[0]
            if count >= 25:
                embed = discord.Embed(title="<a:WARN:1575859117623353424> Error",
                                      description="Only up to 25 roles can be added.", color=0x1A1818)
                return await ctx.reply(embed=embed)

            async with db.execute(
                "SELECT 1 FROM emergency_roles WHERE guild_id = ? AND role_id = ?", (ctx.guild.id, role.id)
            ) as cursor:
                if await cursor.fetchone():
                    embed = discord.Embed(title="<:hedwig_wrong:1575869075660214303> Error",
                                          description="This role is already in the emergency list.", color=0x1A1818)
                    return await ctx.reply(embed=embed)

            await db.execute(
                "INSERT INTO emergency_roles (guild_id, role_id) VALUES (?, ?)", (ctx.guild.id, role.id)
            )
            await db.commit()

        embed = discord.Embed(
            title="<:Lovebite_Tick:1575858735887159316> Success",
            description=f"**{role.name}** has been **added** to the emergency list.", color=0x1A1818
        )
        await ctx.reply(embed=embed)

    @role.command(name="remove", help="Removes a role from the emergency role list.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def role_remove(self, ctx, role: discord.Role):
        if not await self.is_guild_owner(ctx):
            embed = discord.Embed(title="<a:WARN:1575859117623353424> Access Denied",
                                  description="Only the server owner can remove roles from the emergency list.", color=0x1A1818)
            return await ctx.reply(embed=embed)

        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT 1 FROM emergency_roles WHERE guild_id = ? AND role_id = ?", (ctx.guild.id, role.id)
            ) as cursor:
                if not await cursor.fetchone():
                    embed = discord.Embed(title="<:hedwig_wrong:1575869075660214303> Error",
                                          description="This role is not in the emergency list.", color=0x1A1818)
                    return await ctx.reply(embed=embed)

            await db.execute(
                "DELETE FROM emergency_roles WHERE guild_id = ? AND role_id = ?", (ctx.guild.id, role.id)
            )
            await db.commit()

        embed = discord.Embed(
            title="<:Lovebite_Tick:1575858735887159316> Success",
            description=f"**{role.name}** has been removed from the emergency list.", color=0x1A1818
        )
        await ctx.reply(embed=embed)

    @role.command(name="list", aliases=["view", "config"], help="Lists all roles in the emergency list.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def list_roles(self, ctx):
        if not await self.is_guild_owner_or_authorised(ctx):
            embed = discord.Embed(title="<a:WARN:1575859117623353424> Access Denied",
                                  description="You are not authorised to view the emergency role list.", color=0x1A1818)
            return await ctx.reply(embed=embed)

        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT role_id FROM emergency_roles WHERE guild_id = ?", (ctx.guild.id,)
            )
            roles = await cursor.fetchall()

        if not roles:
            await ctx.reply(embed=discord.Embed(title="Emergency Roles",
                                                description="No roles added for emergency situation.", color=0x1A1818))
            return

        description = "\n".join([f"{index + 1}. <@&{role[0]}> - {role[0]}" for index, role in enumerate(roles)])
        await ctx.reply(embed=discord.Embed(title="Emergency Roles", description=description, color=0x1A1818))

    # ── emergencysituation ────────────────────────────────────────────────────

    @commands.command(name="emergencysituation",
                      help="Disable dangerous permissions from roles in the emergency list.",
                      aliases=["emergency-situation", "emgs"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 40, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.bot_has_permissions(manage_roles=True)
    async def emergencysituation(self, ctx):
        Olympus = ['1465650123320066182']
        guild_id = ctx.guild.id

        if not await self.is_guild_owner_or_authorised(ctx) and str(ctx.author.id) not in Olympus:
            return await ctx.reply(embed=discord.Embed(
                title="<a:WARN:1575859117623353424> Access Denied",
                description="You are not authorised to execute the emergency situation.",
                color=0x1A1818))

        processing_message = await ctx.send(embed=discord.Embed(
            title="Processing Emergency Situation, please wait...", color=0x1A1818))

        antinuke_enabled = False
        async with aiosqlite.connect('db/anti.db') as anti:
            async with anti.execute("SELECT status FROM antinuke WHERE guild_id = ?", (guild_id,)) as cursor:
                antinuke_status = await cursor.fetchone()
            if antinuke_status:
                antinuke_enabled = True
                await anti.execute('DELETE FROM antinuke WHERE guild_id = ?', (guild_id,))
                await anti.commit()

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM restore_roles WHERE guild_id = ?", (ctx.guild.id,))
            await db.commit()

        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT role_id FROM emergency_roles WHERE guild_id = ?", (ctx.guild.id,)
            )
            emergency_roles = await cursor.fetchall()

        if not emergency_roles:
            await processing_message.delete()
            return await ctx.reply(embed=discord.Embed(
                title="<:hedwig_wrong:1575869075660214303> Error",
                description="No roles have been added for the emergency situation.",
                color=0x1A1818))

        bot_highest_role = ctx.guild.me.top_role
        dangerous_permissions = [
            "administrator", "ban_members", "kick_members",
            "manage_channels", "manage_roles", "manage_guild"
        ]

        modified_roles = []
        unchanged_roles = []

        async with aiosqlite.connect(self.db_path) as db:
            for role_data in emergency_roles:
                role = ctx.guild.get_role(role_data[0])
                if not role:
                    continue
                if role.position >= bot_highest_role.position or role.managed:
                    unchanged_roles.append(role)
                    continue

                permissions_changed = False
                role_permissions = role.permissions
                disabled_perms = []

                for perm in dangerous_permissions:
                    if getattr(role_permissions, perm, False):
                        setattr(role_permissions, perm, False)
                        permissions_changed = True
                        disabled_perms.append(perm)

                if permissions_changed:
                    try:
                        await role.edit(permissions=role_permissions,
                                        reason="Emergency Situation: Disabled dangerous permissions")
                        modified_roles.append(role)
                        await db.execute(
                            "INSERT INTO restore_roles (guild_id, role_id, disabled_perms) VALUES (?, ?, ?)",
                            (ctx.guild.id, role.id, ','.join(disabled_perms))
                        )
                        await db.commit()
                    except discord.Forbidden:
                        unchanged_roles.append(role)

        success_message = "\n".join([f"{role.mention}" for role in modified_roles]) or "No roles were modified."
        error_message   = "\n".join([f"{role.mention}" for role in unchanged_roles]) or "No roles had permission errors."

        most_mem = max(
            [role for role in ctx.guild.roles if not role.managed
             and role.position < bot_highest_role.position
             and role != ctx.guild.default_role],
            key=lambda role: len(role.members),
            default=None
        )

        if most_mem:
            target_position = bot_highest_role.position - 1
            try:
                await most_mem.edit(position=target_position, reason="Emergency Situation: Role moved for safety")
                await ctx.reply(embed=discord.Embed(
                    title="Emergency Situation",
                    description=(
                        f"**<:Lovebite_Tick:1575858735887159316> Roles Modified:**\n{success_message}\n\n"
                        f"**<a:WARN:1575859117623353424> Role Moved:** {most_mem.mention} moved below my top role.\n\n"
                        f"**Errors:**\n{error_message}"
                    ),
                    color=0x1A1818))
            except discord.Forbidden:
                await ctx.reply(embed=discord.Embed(
                    title="Emergency Situation",
                    description=(
                        f"**<:Lovebite_Tick:1575858735887159316> Roles Modified:**\n{success_message}\n\n"
                        f"**<:warning:1474412006932222095> Role Could Not Move:** {most_mem.mention}\n\n"
                        f"**Errors:**\n{error_message}"
                    ),
                    color=0x1A1818))
        else:
            await ctx.reply(embed=discord.Embed(
                title="Emergency Situation",
                description=f"**<:Lovebite_Tick:1575858735887159316> Roles Modified:**\n{success_message}\n\n**Errors:**\n{error_message}",
                color=0x1A1818))

        if antinuke_enabled:
            async with aiosqlite.connect('db/anti.db') as anti:
                await anti.execute("INSERT INTO antinuke (guild_id, status) VALUES (?, 1)", (guild_id,))
                await anti.commit()

        await processing_message.delete()

    # ── emergencyrestore ──────────────────────────────────────────────────────

    @commands.command(name="emergencyrestore",
                      aliases=["emgrestore", "emgsrestore", "emgbackup"],
                      help="Restore disabled permissions to roles.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 30, commands.BucketType.user)
    @commands.guild_only()
    @commands.bot_has_permissions(manage_roles=True)
    async def emergencyrestore(self, ctx):
        Olympus = ['1465650123320066182']
        if ctx.author.id != ctx.guild.owner_id and str(ctx.author.id) not in Olympus:
            return await ctx.reply(embed=discord.Embed(
                title="<a:WARN:1575859117623353424> Access Denied",
                description="Only the server owner can execute the emergency restore command.",
                color=0x1A1818))

        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT role_id, disabled_perms FROM restore_roles WHERE guild_id = ?", (ctx.guild.id,)
            )
            restore_roles = await cursor.fetchall()

        if not restore_roles:
            return await ctx.reply(embed=discord.Embed(
                title="<:hedwig_wrong:1575869075660214303> Error",
                description="No roles were found with disabled permissions for restore.",
                color=0x1A1818))

        confirmation_embed = discord.Embed(
            title="Confirm Restoration",
            description="This will restore previously disabled permissions for emergency roles. Do you want to proceed?",
            color=0x1A1818
        )
        view = EmergencyRestoreView(ctx)
        await ctx.send(embed=confirmation_embed, view=view)
        await view.wait()

        if view.value is None:
            return await ctx.reply(embed=discord.Embed(title="Restore Cancelled",
                                                       description="The restore process timed out.", color=0x1A1818))
        if view.value is False:
            return await ctx.reply(embed=discord.Embed(title="Restore Cancelled",
                                                       description="Restoring permissions has been cancelled.", color=0x1A1818))

        modified_roles = []
        unchanged_roles = []

        async with aiosqlite.connect(self.db_path) as db:
            for role_id, disabled_perms in restore_roles:
                role = ctx.guild.get_role(role_id)
                if not role:
                    continue
                role_permissions = role.permissions
                permissions_restored = False
                for perm in disabled_perms.split(','):
                    if hasattr(role_permissions, perm):
                        setattr(role_permissions, perm, True)
                        permissions_restored = True
                if permissions_restored:
                    try:
                        await role.edit(permissions=role_permissions, reason="Emergency Restore: Restored permissions")
                        modified_roles.append(role)
                    except discord.Forbidden:
                        unchanged_roles.append(role)
            await db.execute("DELETE FROM restore_roles WHERE guild_id = ?", (ctx.guild.id,))
            await db.commit()

        success_message = "\n".join([f"{role.mention}" for role in modified_roles]) or "No roles were restored."
        error_message   = "\n".join([f"{role.mention}" for role in unchanged_roles]) or "No roles had permission errors."

        await ctx.reply(embed=discord.Embed(
            title="Emergency Restore",
            description=(
                f"**<:Lovebite_Tick:1575858735887159316> Permissions Restored:**\n{success_message}\n\n"
                f"**Errors:**\n{error_message}\n\n"
                f"Database of previously disabled permissions has been cleared."
            ),
            color=0x1A1818))


async def setup(bot):
    await bot.add_cog(Emergency(bot))