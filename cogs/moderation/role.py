import discord
from discord.ext import commands, tasks
import asyncio
import datetime
import re
from typing import *
from utils.Tools import *
from discord import ui
from typing import Union, Optional
from io import BytesIO
import requests
import aiohttp
import time
from datetime import datetime, timezone, timedelta
from difflib import SequenceMatcher

time_regex = re.compile(r"(?:(\d{1,5})(h|s|m|d))+?")
time_dict = {"h": 3600, "s": 1, "m": 60, "d": 86400}

def convert(argument):
    args = argument.lower()
    matches = re.findall(time_regex, args)
    time = 0
    for key, value in matches:
        try:
            time += time_dict[value] * float(key)
        except KeyError:
            raise commands.BadArgument(f"{value} is an invalid time key! h|m|s|d are valid arguments")
        except ValueError:
            raise commands.BadArgument(f"{key} is not a number!")
    return round(time)

def find_matching_role(guild, role_input):
    """Find a role by ID, mention, or fuzzy matching against role names"""
    role_input = role_input.strip()
    
    if role_input.isdigit():
        role = guild.get_role(int(role_input))
        if role: return role
    
    if role_input.startswith("<@&") and role_input.endswith(">"):
        try:
            role_id = int(role_input[3:-1])
            role = guild.get_role(role_id)
            if role: return role
        except (ValueError, IndexError):
            pass
    
    role_input_lower = role_input.lower()
    best_match = None
    best_ratio = 0
    
    for role in guild.roles:
        ratio = SequenceMatcher(None, role_input_lower, role.name.lower()).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_match = role
    
    if best_ratio > 0.6:
        return best_match
    return None

class Role(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.color = 0x5865F2

    @commands.group(name="role", invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.has_permissions(manage_roles=True)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @blacklist_check()
    async def role(self, ctx, member: discord.Member, *, role_input: str):
        if not ctx.guild.me.guild_permissions.manage_roles:
            return await ctx.send("<a:WARN:1575859117623353424> I don't have permission to manage roles!")

        role = find_matching_role(ctx.guild, role_input)
        if role is None:
            v = ui.LayoutView()
            c = ui.Container()
            c.add_item(ui.TextDisplay(f"### <:crossx:1531646651163217920> Role Not Found\nCould not find a role matching '{role_input}'.\n\n**Try using:**\n• Role name: `test`\n• Role ID: `123456789`\n• Role mention: `@RoleName`"))
            v.add_item(c)
            return await ctx.send(view=v)

        if role >= ctx.guild.me.top_role:
            v = ui.LayoutView()
            c = ui.Container()
            c.add_item(ui.TextDisplay(f"### <:crossx:1531646651163217920> Hierarchy Error\nI can't manage the role **{role.name}** because it is higher than or equal to my top role!"))
            v.add_item(c)
            return await ctx.send(view=v)

        if ctx.author != ctx.guild.owner and role >= ctx.author.top_role:
            v = ui.LayoutView()
            c = ui.Container()
            c.add_item(ui.TextDisplay(f"### <:crossx:1531646651163217920> Access Denied\nYou can't manage the role **{role.name}** because it is higher than or equal to your top role!"))
            v.add_item(c)
            return await ctx.send(view=v)

        if ctx.author != ctx.guild.owner and ctx.author.top_role <= member.top_role:
            v = ui.LayoutView()
            c = ui.Container()
            c.add_item(ui.TextDisplay(f"### <:crossx:1531646651163217920> Access Denied\nYou can't manage roles for a user with a higher or equal role than yours!"))
            v.add_item(c)
            return await ctx.send(view=v)

        # Determine action
        action = "add" if role not in member.roles else "remove"
        action_text = f"add {role.mention} to {member.mention}" if action == "add" else f"remove {role.mention} from {member.mention}"

        async def cb_confirm(it: discord.Interaction):
            if it.user != ctx.author:
                return await it.response.send_message("<:crossx:1531646651163217920> This action is not for you!", ephemeral=True)
            
            try:
                if action == "add":
                    await member.add_roles(role, reason=f"Role added by {ctx.author} (ID: {ctx.author.id})")
                    sv = ui.LayoutView()
                    sc = ui.Container()
                    sc.add_item(ui.TextDisplay(f"### <:Lovebite_Tick:1575858735887159316> Role Added\nSuccessfully added {role.mention} to {member.mention}."))
                    sv.add_item(sc)
                else:
                    await member.remove_roles(role, reason=f"Role removed by {ctx.author} (ID: {ctx.author.id})")
                    sv = ui.LayoutView()
                    sc = ui.Container()
                    sc.add_item(ui.TextDisplay(f"### <:delete:1475508497675190282> Role Removed\nSuccessfully removed {role.mention} from {member.mention}."))
                    sv.add_item(sc)
                
                await it.response.edit_message(view=sv, embed=None)
            except discord.Forbidden:
                ev = ui.LayoutView()
                ec = ui.Container()
                ec.add_item(ui.TextDisplay("<a:WARN:1575859117623353424> I don't have permission to manage roles for this user!"))
                ev.add_item(ec)
                await it.response.edit_message(view=ev, embed=None)
            except Exception as e:
                ev = ui.LayoutView()
                ec = ui.Container()
                ec.add_item(ui.TextDisplay(f"<a:WARN:1575859117623353424> An unexpected error occurred: {str(e)}"))
                ev.add_item(ec)
                await it.response.edit_message(view=ev, embed=None)

        async def cb_cancel(it: discord.Interaction):
            if it.user != ctx.author:
                return await it.response.send_message("<:crossx:1531646651163217920> This action is not for you!", ephemeral=True)
            v = ui.LayoutView()
            c = ui.Container()
            c.add_item(ui.TextDisplay(f"### <:crossx:1531646651163217920> Cancelled\nAction cancelled. {role.mention} will not be {('added to' if action == 'add' else 'removed from')} {member.mention}."))
            v.add_item(c)
            await it.response.edit_message(view=v, embed=None)

        view = ui.LayoutView()
        container = ui.Container()
        container.add_item(ui.TextDisplay(f"### <:users:1478599146356347071> Confirmation\nAre you sure you want to {action_text}?"))
        view.add_item(container)
        
        row = ui.ActionRow()
        btn_confirm = ui.Button(label="Confirm", style=discord.ButtonStyle.green, emoji="<:Lovebite_Tick:1575858735887159316>")
        btn_cancel = ui.Button(label="Cancel", style=discord.ButtonStyle.red, emoji="<:crossx:1531646651163217920>")
        btn_confirm.callback = cb_confirm
        btn_cancel.callback = cb_cancel
        row.add_item(btn_confirm)
        row.add_item(btn_cancel)
        view.add_item(row)
        await ctx.send(view=view)

    @role.command(help="Give role to member for particular time")
    @commands.bot_has_permissions(manage_roles=True)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 7, commands.BucketType.user)
    @commands.has_permissions(manage_roles=True)
    async def temp(self, ctx, role: discord.Role, time, *, user: discord.Member):
        if ctx.author != ctx.guild.owner and role.position >= ctx.author.top_role.position:
            return await ctx.send(embed=discord.Embed(description="You can't manage a role that is higher or equal to your top role!", color=self.color))
        if role.position >= ctx.guild.me.top_role.position:
            return await ctx.send(embed=discord.Embed(description=f"{role} is higher than my top role, move my role above {role}.", color=self.color))
        
        seconds = convert(time)
        await user.add_roles(role, reason=None)
        await ctx.send(embed=discord.Embed(description=f"Successfully added {role.mention} to {user.mention} .", color=self.color))
        await asyncio.sleep(seconds)
        await user.remove_roles(role)

    @role.command(help="Delete a role in the guild")
    @blacklist_check()
    @ignore_check()
    @top_check()
    @commands.cooldown(1, 7, commands.BucketType.user)
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True)
    async def delete(self, ctx, *, role: discord.Role):
        if ctx.author != ctx.guild.owner and role.position >= ctx.author.top_role.position:
            return await ctx.send(embed=discord.Embed(description="You cannot delete a role that is higher or equal to your top role!", color=self.color))
        if role.position >= ctx.guild.me.top_role.position:
            return await ctx.send(embed=discord.Embed(description=f"I cannot delete {role} because it is higher than my top role. Please move my role above {role}.", color=self.color))

        await role.delete()
        await ctx.send(embed=discord.Embed(description=f"<:Lovebite_Tick:1575858735887159316> Successfully Deleted Role {role.name}.", color=self.color))
      
    @role.command(help="Create a role in the guild")
    @blacklist_check()
    @ignore_check()
    @top_check()
    @commands.cooldown(1, 7, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    @commands.bot_has_permissions(manage_roles=True)
    async def create(self, ctx, *, name):
        await ctx.guild.create_role(name=name, color=discord.Color.default())
        await ctx.send(embed=discord.Embed(description=f"<:Lovebite_Tick:1575858735887159316> Successfully created a role {name}.", color=self.color))

    @role.command(help="Renames a role in the server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    @commands.bot_has_permissions(manage_roles=True)
    async def rename(self, ctx, role: discord.Role, *, newname):
        if role.position >= ctx.author.top_role.position:
            return await ctx.send(embed=discord.Embed(description=f"You can't manage the role {role.mention} because it is higher or equal to your top role.", color=self.color))
        if role.position >= ctx.guild.me.top_role.position:
            return await ctx.send(embed=discord.Embed(description=f"I can't manage the role {role.mention} because it is higher than my top role.", color=self.color))

        await role.edit(name=newname)
        await ctx.send(embed=discord.Embed(description=f"Role {role.mention} has been renamed to {newname}.", color=self.color))

    # --- Mass Role Commands Translated to CV2 ---

    @role.command(name="humans", help="Gives role to all humans in the guild")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 15, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def role_humans(self, ctx, *, role: discord.Role):
        if ctx.author == ctx.guild.owner or ctx.author.top_role.position > ctx.guild.me.top_role.position:
            async def cb_confirm(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                if it.guild.me.guild_permissions.manage_roles:
                    v = ui.LayoutView()
                    c = ui.Container()
                    c.add_item(ui.TextDisplay(f"Assigning {role.mention} to all humans..."))
                    v.add_item(c)
                    await it.response.edit_message(view=v, embed=None)
                    
                    count = 0
                    for member in it.guild.members:
                        if not member.bot and role not in member.roles:
                            try:
                                await member.add_roles(role, reason=f"Role Humans Command used by: {ctx.author}")
                                count += 1
                            except: pass

                    sv = ui.LayoutView()
                    sc = ui.Container()
                    sc.add_item(ui.TextDisplay(f"<:Lovebite_Tick:1575858735887159316> | Successfully assigned {role.mention} to {count} human(s)."))
                    sv.add_item(sc)
                    await it.channel.send(view=sv)
                else:
                    ev = ui.LayoutView()
                    ec = ui.Container()
                    ec.add_item(ui.TextDisplay("<a:WARN:1575859117623353424> I am missing the required permissions. Please grant the necessary permissions and try again."))
                    ev.add_item(ec)
                    await it.response.edit_message(view=ev, embed=None)

            async def cb_cancel(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"Action cancelled. No humans will be assigned the role {role.mention}."))
                v.add_item(c)
                await it.response.edit_message(view=v, embed=None)

            members_without_role = [m for m in ctx.guild.members if not m.bot and role not in m.roles]
            if not members_without_role:
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"<a:WARN:1575859117623353424> | All humans already have the {role.mention} role."))
                v.add_item(c)
                return await ctx.reply(view=v, mention_author=False)

            view = ui.LayoutView()
            container = ui.Container()
            container.add_item(ui.TextDisplay(f"Are you sure you want to assign {role.mention} to {len(members_without_role)} members?"))
            view.add_item(container)
            
            row = ui.ActionRow()
            btn_confirm = ui.Button(label="Confirm", style=discord.ButtonStyle.green, emoji="<:Lovebite_Tick:1575858735887159316>")
            btn_cancel = ui.Button(label="Cancel", style=discord.ButtonStyle.red, emoji="<:hedwig_wrong:1575869075660214303>")
            btn_confirm.callback = cb_confirm
            btn_cancel.callback = cb_cancel
            row.add_item(btn_confirm)
            row.add_item(btn_cancel)
            view.add_item(row)
            await ctx.reply(view=view, mention_author=False)
        else:
            await ctx.send(embed=discord.Embed(title="<a:WARN:1575859117623353424> Access Denied", description="You must outrank my top role.", color=0x1A1818), mention_author=False)

    @role.command(name="bots", help="Gives role to all the bots in the guild")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def role_bots(self, ctx, *, role: discord.Role):
        if ctx.author == ctx.guild.owner or ctx.author.top_role.position > ctx.guild.me.top_role.position:
            async def cb_confirm(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                if it.guild.me.guild_permissions.manage_roles:
                    v = ui.LayoutView()
                    c = ui.Container()
                    c.add_item(ui.TextDisplay(f"Adding {role.mention} to all bots..."))
                    v.add_item(c)
                    await it.response.edit_message(view=v, embed=None)
                    
                    count = 0
                    for member in it.guild.members:
                        if member.bot and role not in member.roles:
                            try:
                                await member.add_roles(role, reason=f"Role Bots Command used by: {ctx.author}")
                                count += 1
                            except: pass

                    sv = ui.LayoutView()
                    sc = ui.Container()
                    sc.add_item(ui.TextDisplay(f"<:Lovebite_Tick:1575858735887159316> | Successfully added {role.mention} to {count} bot(s)."))
                    sv.add_item(sc)
                    await it.channel.send(view=sv)
                else:
                    ev = ui.LayoutView()
                    ec = ui.Container()
                    ec.add_item(ui.TextDisplay("I am missing the required permission. Please grant the necessary permissions and try again."))
                    ev.add_item(ec)
                    await it.response.edit_message(view=ev, embed=None)

            async def cb_cancel(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"Action cancelled. No bots will be assigned the role {role.mention}."))
                v.add_item(c)
                await it.response.edit_message(view=v, embed=None)

            bots_without_role = [m for m in ctx.guild.members if m.bot and role not in m.roles]
            if not bots_without_role:
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"<a:WARN:1575859117623353424> | All bots already have the {role.mention} role."))
                v.add_item(c)
                return await ctx.reply(view=v, mention_author=False)

            view = ui.LayoutView()
            container = ui.Container()
            container.add_item(ui.TextDisplay(f"**Are you sure you want to give {role.mention} to {len(bots_without_role)} bots?**"))
            view.add_item(container)
            
            row = ui.ActionRow()
            btn_confirm = ui.Button(label="Confirm", style=discord.ButtonStyle.green, emoji="<:Lovebite_Tick:1575858735887159316>")
            btn_cancel = ui.Button(label="Cancel", style=discord.ButtonStyle.red, emoji="<:hedwig_wrong:1575869075660214303>")
            btn_confirm.callback = cb_confirm
            btn_cancel.callback = cb_cancel
            row.add_item(btn_confirm)
            row.add_item(btn_cancel)
            view.add_item(row)
            await ctx.reply(view=view, mention_author=False)
        else:
            await ctx.send(embed=discord.Embed(title="<:hedwig_wrong:1575869075660214303> Access Denied", description="You must outrank my top role.", color=0x1A1818), mention_author=False)

    @role.command(name="unverified", help="Gives role to all the unverified members in the guild")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def role_unverified(self, ctx, *, role: discord.Role):
        if ctx.author == ctx.guild.owner or ctx.author.top_role.position > ctx.guild.me.top_role.position:
            async def cb_confirm(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                if it.guild.me.guild_permissions.manage_roles:
                    v = ui.LayoutView()
                    c = ui.Container()
                    c.add_item(ui.TextDisplay(f"Adding {role.mention} to all unverified members."))
                    v.add_item(c)
                    await it.response.edit_message(view=v, embed=None)
                    
                    count = 0
                    for member in it.guild.members:
                        if member.avatar is None and role not in member.roles:
                            try:
                                await member.add_roles(role, reason=f"Role Unverified Command used by: {ctx.author}")
                                count += 1
                            except: pass

                    sv = ui.LayoutView()
                    sc = ui.Container()
                    sc.add_item(ui.TextDisplay(f"<:Lovebite_Tick:1575858735887159316> | Successfully added {role.mention} to {count} unverified member(s)."))
                    sv.add_item(sc)
                    await it.channel.send(view=sv)
                else:
                    ev = ui.LayoutView()
                    ec = ui.Container()
                    ec.add_item(ui.TextDisplay("I am missing the required permission. Please grant the necessary permissions and try again."))
                    ev.add_item(ec)
                    await it.response.edit_message(view=ev, embed=None)

            async def cb_cancel(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"Action cancelled. No unverified members will be assigned the role {role.mention}."))
                v.add_item(c)
                await it.response.edit_message(view=v, embed=None)

            view = ui.LayoutView()
            container = ui.Container()
            container.add_item(ui.TextDisplay(f"**Are you sure you want to give {role.mention} to all unverified members in this guild?**"))
            view.add_item(container)
            
            row = ui.ActionRow()
            btn_confirm = ui.Button(label="Confirm", style=discord.ButtonStyle.green, emoji="<:Lovebite_Tick:1575858735887159316>")
            btn_cancel = ui.Button(label="Cancel", style=discord.ButtonStyle.red, emoji="<:hedwig_wrong:1575869075660214303>")
            btn_confirm.callback = cb_confirm
            btn_cancel.callback = cb_cancel
            row.add_item(btn_confirm)
            row.add_item(btn_cancel)
            view.add_item(row)
            await ctx.reply(view=view, mention_author=False)
        else:
            await ctx.send(embed=discord.Embed(title="<:hedwig_wrong:1575869075660214303> Access Denied", description="You must outrank my top role.", color=0x1A1818), mention_author=False)

    @role.command(name="all", help="Gives role to all the members in the guild")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 15, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def role_all(self, ctx, *, role: discord.Role):
        if ctx.author == ctx.guild.owner or ctx.author.top_role.position > ctx.guild.me.top_role.position:
            async def cb_confirm(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                if it.guild.me.guild_permissions.manage_roles:
                    v = ui.LayoutView()
                    c = ui.Container()
                    c.add_item(ui.TextDisplay(f"Adding {role.mention} to all members."))
                    v.add_item(c)
                    await it.response.edit_message(view=v, embed=None)
                    
                    count = 0
                    for member in it.guild.members:
                        try:
                            await member.add_roles(role, reason=f"Role All Command used by: {ctx.author}")
                            count += 1
                        except: pass

                    sv = ui.LayoutView()
                    sc = ui.Container()
                    sc.add_item(ui.TextDisplay(f"<:Lovebite_Tick:1575858735887159316> | Successfully added {role.mention} to {count} member(s)."))
                    sv.add_item(sc)
                    await it.channel.send(view=sv)
                else:
                    ev = ui.LayoutView()
                    ec = ui.Container()
                    ec.add_item(ui.TextDisplay("I am missing the required permission. Please grant the necessary permissions and try again."))
                    ev.add_item(ec)
                    await it.response.edit_message(view=ev, embed=None)

            async def cb_cancel(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"Action cancelled. No members will be assigned the role {role.mention}."))
                v.add_item(c)
                await it.response.edit_message(view=v, embed=None)

            members_without_role = [m for m in ctx.guild.members if role not in m.roles]
            if not members_without_role:
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"<a:WARN:1575859117623353424> | {role.mention} is already given to all the members of the server."))
                v.add_item(c)
                return await ctx.reply(view=v, mention_author=False)

            view = ui.LayoutView()
            container = ui.Container()
            container.add_item(ui.TextDisplay(f"**Are you sure you want to give {role.mention} to {len(members_without_role)} members?**"))
            view.add_item(container)
            
            row = ui.ActionRow()
            btn_confirm = ui.Button(label="Confirm", style=discord.ButtonStyle.green, emoji="<:Lovebite_Tick:1575858735887159316>")
            btn_cancel = ui.Button(label="Cancel", style=discord.ButtonStyle.red, emoji="<:hedwig_wrong:1575869075660214303>")
            btn_confirm.callback = cb_confirm
            btn_cancel.callback = cb_cancel
            row.add_item(btn_confirm)
            row.add_item(btn_cancel)
            view.add_item(row)
            await ctx.reply(view=view, mention_author=False)
        else:
            await ctx.send(embed=discord.Embed(title="<:hedwig_wrong:1575869075660214303> Access Denied", description="You must outrank my top role.", color=0x1A1818), mention_author=False)

    @commands.group(name="removerole", invoke_without_command=True, aliases=['rrole'], help="remove a role from all members .")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def rrole(self, ctx):
        if ctx.subcommand_passed is None:
            await ctx.send_help(ctx.command)
            ctx.command.reset_cooldown(ctx)

    @rrole.command(name="humans", help="Removes a role from all the humans in the server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def rrole_humans(self, ctx, *, role: discord.Role):
        if ctx.author == ctx.guild.owner or ctx.author.top_role.position > ctx.guild.me.top_role.position:
            async def cb_confirm(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                if it.guild.me.guild_permissions.manage_roles:
                    v = ui.LayoutView()
                    c = ui.Container()
                    c.add_item(ui.TextDisplay(f"Removing {role.mention} from all humans."))
                    v.add_item(c)
                    await it.response.edit_message(view=v, embed=None)
                    
                    count = 0
                    for member in it.guild.members:
                        if not member.bot and role in member.roles:
                            try:
                                await member.remove_roles(role, reason=f"Remove Role Humans Command used by: {ctx.author}")
                                count += 1
                            except: pass

                    sv = ui.LayoutView()
                    sc = ui.Container()
                    sc.add_item(ui.TextDisplay(f"<:Lovebite_Tick:1575858735887159316>| Successfully removed {role.mention} from {count} human(s)."))
                    sv.add_item(sc)
                    await it.channel.send(view=sv)
                else:
                    ev = ui.LayoutView()
                    ec = ui.Container()
                    ec.add_item(ui.TextDisplay("I am missing the required permission. Please grant the necessary permissions and try again."))
                    ev.add_item(ec)
                    await it.response.edit_message(view=ev, embed=None)

            async def cb_cancel(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"Action cancelled. {role.mention} will not be removed from any humans."))
                v.add_item(c)
                await it.response.edit_message(view=v, embed=None)

            humans_with_role = [m for m in ctx.guild.members if not m.bot and role in m.roles]
            if not humans_with_role:
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"| Already no humans have {role.mention}."))
                v.add_item(c)
                return await ctx.reply(view=v, mention_author=False)

            view = ui.LayoutView()
            container = ui.Container()
            container.add_item(ui.TextDisplay(f"**Are you sure you want to remove {role.mention} from {len(humans_with_role)} humans in this guild?**"))
            view.add_item(container)
            
            row = ui.ActionRow()
            btn_confirm = ui.Button(label="Confirm", style=discord.ButtonStyle.green, emoji="<:Lovebite_Tick:1575858735887159316>")
            btn_cancel = ui.Button(label="Cancel", style=discord.ButtonStyle.red, emoji="<:hedwig_wrong:1575869075660214303>")
            btn_confirm.callback = cb_confirm
            btn_cancel.callback = cb_cancel
            row.add_item(btn_confirm)
            row.add_item(btn_cancel)
            view.add_item(row)
            await ctx.reply(view=view, mention_author=False)
        else:
            await ctx.send(embed=discord.Embed(title="<:hedwig_wrong:1575869075660214303> Access Denied", description="You must outrank my top role.", color=0x1A1818), mention_author=False)

    @rrole.command(name="bots", help="Removes a role from all the bots in the server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def rrole_bots(self, ctx, *, role: discord.Role):
        if ctx.author == ctx.guild.owner or ctx.author.top_role.position > ctx.guild.me.top_role.position:
            async def cb_confirm(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                if it.guild.me.guild_permissions.manage_roles:
                    v = ui.LayoutView()
                    c = ui.Container()
                    c.add_item(ui.TextDisplay(f"Removing {role.mention} from all bots..."))
                    v.add_item(c)
                    await it.response.edit_message(view=v, embed=None)
                    
                    count = 0
                    for member in it.guild.members:
                        if member.bot and role in member.roles:
                            try:
                                await member.remove_roles(role, reason=f"Remove Role Bots Command used by: {ctx.author}")
                                count += 1
                            except: pass

                    sv = ui.LayoutView()
                    sc = ui.Container()
                    sc.add_item(ui.TextDisplay(f"<:Lovebite_Tick:1575858735887159316> | Successfully removed {role.mention} from {count} bot(s)."))
                    sv.add_item(sc)
                    await it.channel.send(view=sv)
                else:
                    ev = ui.LayoutView()
                    ec = ui.Container()
                    ec.add_item(ui.TextDisplay("I am missing the required permission. Please grant the necessary permissions and try again."))
                    ev.add_item(ec)
                    await it.response.edit_message(view=ev, embed=None)

            async def cb_cancel(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"Action cancelled. {role.mention} will not be removed from any bots."))
                v.add_item(c)
                await it.response.edit_message(view=v, embed=None)

            bots_with_role = [m for m in ctx.guild.members if m.bot and role in m.roles]
            if not bots_with_role:
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"| Already no bots have {role.mention}."))
                v.add_item(c)
                return await ctx.reply(view=v, mention_author=False)

            view = ui.LayoutView()
            container = ui.Container()
            container.add_item(ui.TextDisplay(f"**Are you sure you want to remove {role.mention} from {len(bots_with_role)} bots in this guild?**"))
            view.add_item(container)
            
            row = ui.ActionRow()
            btn_confirm = ui.Button(label="Confirm", style=discord.ButtonStyle.green, emoji="<:Lovebite_Tick:1575858735887159316>")
            btn_cancel = ui.Button(label="Cancel", style=discord.ButtonStyle.red, emoji="<:hedwig_wrong:1575869075660214303>")
            btn_confirm.callback = cb_confirm
            btn_cancel.callback = cb_cancel
            row.add_item(btn_confirm)
            row.add_item(btn_cancel)
            view.add_item(row)
            await ctx.reply(view=view, mention_author=False)
        else:
            await ctx.send(embed=discord.Embed(title="<:hedwig_wrong:1575869075660214303> Access Denied", description="You must outrank my top role.", color=0x1A1818), mention_author=False)

    @rrole.command(name="all", help="Removes a role from all members in the server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def rrole_all(self, ctx, *, role: discord.Role):
        if ctx.author == ctx.guild.owner or ctx.author.top_role.position > ctx.guild.me.top_role.position:
            async def cb_confirm(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                if it.guild.me.guild_permissions.manage_roles:
                    v = ui.LayoutView()
                    c = ui.Container()
                    c.add_item(ui.TextDisplay(f"Removing {role.mention} from all members."))
                    v.add_item(c)
                    await it.response.edit_message(view=v, embed=None)
                    
                    count = 0
                    for member in it.guild.members:
                        if role in member.roles:
                            try:
                                await member.remove_roles(role, reason=f"Remove Role All Command used by: {ctx.author}")
                                count += 1
                            except: pass

                    sv = ui.LayoutView()
                    sc = ui.Container()
                    sc.add_item(ui.TextDisplay(f"<:Lovebite_Tick:1575858735887159316>| Successfully removed {role.mention} from {count} member(s)."))
                    sv.add_item(sc)
                    await it.channel.send(view=sv)
                else:
                    ev = ui.LayoutView()
                    ec = ui.Container()
                    ec.add_item(ui.TextDisplay("I am missing the required permission. Please grant the necessary permissions and try again."))
                    ev.add_item(ec)
                    await it.response.edit_message(view=ev, embed=None)

            async def cb_cancel(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"Action cancelled. {role.mention} will not be removed from anyone."))
                v.add_item(c)
                await it.response.edit_message(view=v, embed=None)

            members_with_role = [m for m in ctx.guild.members if role in m.roles]
            if not members_with_role:
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"| No members currently have {role.mention}."))
                v.add_item(c)
                return await ctx.reply(view=v, mention_author=False)

            view = ui.LayoutView()
            container = ui.Container()
            container.add_item(ui.TextDisplay(f"**Are you sure you want to remove {role.mention} from {len(members_with_role)} members in this guild?**"))
            view.add_item(container)
            
            row = ui.ActionRow()
            btn_confirm = ui.Button(label="Confirm", style=discord.ButtonStyle.green, emoji="<:Lovebite_Tick:1575858735887159316>")
            btn_cancel = ui.Button(label="Cancel", style=discord.ButtonStyle.red, emoji="<:hedwig_wrong:1575869075660214303>")
            btn_confirm.callback = cb_confirm
            btn_cancel.callback = cb_cancel
            row.add_item(btn_confirm)
            row.add_item(btn_cancel)
            view.add_item(row)
            await ctx.reply(view=view, mention_author=False)
        else:
            await ctx.send(embed=discord.Embed(title="<:hedwig_wrong:1575869075660214303> Access Denied", description="You must outrank my top role.", color=0x1A1818), mention_author=False)

    @rrole.command(name="unverified", help="Removes a role from all the unverified members in the server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def rrole_unverified(self, ctx, *, role: discord.Role):
        if ctx.author == ctx.guild.owner or ctx.author.top_role.position > ctx.guild.me.top_role.position:
            async def cb_confirm(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                if it.guild.me.guild_permissions.manage_roles:
                    v = ui.LayoutView()
                    c = ui.Container()
                    c.add_item(ui.TextDisplay(f"Removing {role.mention} from all unverified members."))
                    v.add_item(c)
                    await it.response.edit_message(view=v, embed=None)
                    
                    count = 0
                    for member in it.guild.members:
                        if member.avatar is None and role in member.roles:
                            try:
                                await member.remove_roles(role, reason=f"Remove Role Unverified Command used by: {ctx.author}")
                                count += 1
                            except: pass

                    sv = ui.LayoutView()
                    sc = ui.Container()
                    sc.add_item(ui.TextDisplay(f"<:Lovebite_Tick:1575858735887159316> | Successfully removed {role.mention} from {count} unverified member(s)."))
                    sv.add_item(sc)
                    await it.channel.send(view=sv)
                else:
                    ev = ui.LayoutView()
                    ec = ui.Container()
                    ec.add_item(ui.TextDisplay("I am missing the required permission. Please grant the necessary permissions and try again."))
                    ev.add_item(ec)
                    await it.response.edit_message(view=ev, embed=None)

            async def cb_cancel(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("This action is not for you!", ephemeral=True)
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"Action cancelled. {role.mention} will not be removed from any unverified members."))
                v.add_item(c)
                await it.response.edit_message(view=v, embed=None)

            unverified_members = [m for m in ctx.guild.members if m.avatar is None and role in m.roles]
            if not unverified_members:
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"| Already no unverified members have {role.mention}."))
                v.add_item(c)
                return await ctx.reply(view=v, mention_author=False)

            view = ui.LayoutView()
            container = ui.Container()
            container.add_item(ui.TextDisplay(f"**Are you sure you want to remove {role.mention} from {len(unverified_members)} unverified members in this guild?**"))
            view.add_item(container)
            
            row = ui.ActionRow()
            btn_confirm = ui.Button(label="Yes", style=discord.ButtonStyle.green, emoji="<:Lovebite_Tick:1575858735887159316>")
            btn_cancel = ui.Button(label="No", style=discord.ButtonStyle.red, emoji="<:hedwig_wrong:1575869075660214303>")
            btn_confirm.callback = cb_confirm
            btn_cancel.callback = cb_cancel
            row.add_item(btn_confirm)
            row.add_item(btn_cancel)
            view.add_item(row)
            await ctx.reply(view=view, mention_author=False)
        else:
            await ctx.send(embed=discord.Embed(title="<:hedwig_wrong:1575869075660214303> Access Denied", description="You must outrank my top role.", color=0x1A1818), mention_author=False)

    @role.command(name="allbots", help="Gives a role to all bots in the server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def role_allbots(self, ctx, *, role: discord.Role):
        if ctx.author == ctx.guild.owner or ctx.author.top_role.position > ctx.guild.me.top_role.position:
            async def cb_confirm(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("<:crossx:1531646651163217920> This action is not for you!", ephemeral=True)
                if it.guild.me.guild_permissions.manage_roles:
                    v = ui.LayoutView()
                    c = ui.Container()
                    c.add_item(ui.TextDisplay(f"### <a:bots:1471886040523473056> Processing...\nAdding {role.mention} to all bots."))
                    v.add_item(c)
                    await it.response.edit_message(view=v, embed=None)

                    count = 0
                    for member in it.guild.members:
                        if member.bot and role not in member.roles:
                            try:
                                await member.add_roles(role, reason=f"Role All Bots Command used by: {ctx.author}")
                                count += 1
                            except: pass

                    sv = ui.LayoutView()
                    sc = ui.Container()
                    sc.add_item(ui.TextDisplay(f"### <:Lovebite_Tick:1575858735887159316> Success\nSuccessfully added {role.mention} to **{count}** bot(s)."))
                    sv.add_item(sc)
                    await it.channel.send(view=sv)
                else:
                    ev = ui.LayoutView()
                    ec = ui.Container()
                    ec.add_item(ui.TextDisplay("<:crossx:1531646651163217920> I am missing the required permission. Please grant the necessary permissions and try again."))
                    ev.add_item(ec)
                    await it.response.edit_message(view=ev, embed=None)

            async def cb_cancel(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("<:crossx:1531646651163217920> This action is not for you!", ephemeral=True)
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"### <:crossx:1531646651163217920> Cancelled\nAction cancelled. {role.mention} will not be added to any bots."))
                v.add_item(c)
                await it.response.edit_message(view=v, embed=None)

            bots_without_role = [m for m in ctx.guild.members if m.bot and role not in m.roles]
            if not bots_without_role:
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"### <:warning:1474412006932222095> No Bots Available\nAll bots already have {role.mention}."))
                v.add_item(c)
                return await ctx.reply(view=v, mention_author=False)

            view = ui.LayoutView()
            container = ui.Container()
            container.add_item(ui.TextDisplay(f"### <a:bots:1471886040523473056> Confirmation Required\nAre you sure you want to add {role.mention} to **{len(bots_without_role)}** bot(s) in this guild?"))
            view.add_item(container)
            
            row = ui.ActionRow()
            btn_confirm = ui.Button(label="Confirm", style=discord.ButtonStyle.green, emoji="<:Lovebite_Tick:1575858735887159316>")
            btn_cancel = ui.Button(label="Cancel", style=discord.ButtonStyle.red, emoji="<:crossx:1531646651163217920>")
            btn_confirm.callback = cb_confirm
            btn_cancel.callback = cb_cancel
            row.add_item(btn_confirm)
            row.add_item(btn_cancel)
            view.add_item(row)
            await ctx.reply(view=view, mention_author=False)
        else:
            await ctx.send(embed=discord.Embed(title="<:crossx:1531646651163217920> Access Denied", description="You must outrank my top role to use this command.", color=0xED4245), mention_author=False)

    @role.command(name="allhumans", help="Gives a role to all humans in the server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def role_allhumans(self, ctx, *, role: discord.Role):
        if ctx.author == ctx.guild.owner or ctx.author.top_role.position > ctx.guild.me.top_role.position:
            async def cb_confirm(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("<:crossx:1531646651163217920> This action is not for you!", ephemeral=True)
                if it.guild.me.guild_permissions.manage_roles:
                    v = ui.LayoutView()
                    c = ui.Container()
                    c.add_item(ui.TextDisplay(f"### <:users:1478599146356347071> Processing...\nAdding {role.mention} to all humans."))
                    v.add_item(c)
                    await it.response.edit_message(view=v, embed=None)

                    count = 0
                    for member in it.guild.members:
                        if not member.bot and role not in member.roles:
                            try:
                                await member.add_roles(role, reason=f"Role All Humans Command used by: {ctx.author}")
                                count += 1
                            except: pass

                    sv = ui.LayoutView()
                    sc = ui.Container()
                    sc.add_item(ui.TextDisplay(f"### <:Lovebite_Tick:1575858735887159316> Success\nSuccessfully added {role.mention} to **{count}** human(s)."))
                    sv.add_item(sc)
                    await it.channel.send(view=sv)
                else:
                    ev = ui.LayoutView()
                    ec = ui.Container()
                    ec.add_item(ui.TextDisplay("<:crossx:1531646651163217920> I am missing the required permission. Please grant the necessary permissions and try again."))
                    ev.add_item(ec)
                    await it.response.edit_message(view=ev, embed=None)

            async def cb_cancel(it: discord.Interaction):
                if it.user != ctx.author: return await it.response.send_message("<:crossx:1531646651163217920> This action is not for you!", ephemeral=True)
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"### <:crossx:1531646651163217920> Cancelled\nAction cancelled. {role.mention} will not be added to any humans."))
                v.add_item(c)
                await it.response.edit_message(view=v, embed=None)

            humans_without_role = [m for m in ctx.guild.members if not m.bot and role not in m.roles]
            if not humans_without_role:
                v = ui.LayoutView()
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"### <:warning:1474412006932222095> No Humans Available\nAll humans already have {role.mention}."))
                v.add_item(c)
                return await ctx.reply(view=v, mention_author=False)

            view = ui.LayoutView()
            container = ui.Container()
            container.add_item(ui.TextDisplay(f"### <:users:1478599146356347071> Confirmation Required\nAre you sure you want to add {role.mention} to **{len(humans_without_role)}** human(s) in this guild?"))
            view.add_item(container)
            
            row = ui.ActionRow()
            btn_confirm = ui.Button(label="Confirm", style=discord.ButtonStyle.green, emoji="<:Lovebite_Tick:1575858735887159316>")
            btn_cancel = ui.Button(label="Cancel", style=discord.ButtonStyle.red, emoji="<:crossx:1531646651163217920>")
            btn_confirm.callback = cb_confirm
            btn_cancel.callback = cb_cancel
            row.add_item(btn_confirm)
            row.add_item(btn_cancel)
            view.add_item(row)
            await ctx.reply(view=view, mention_author=False)
        else:
            await ctx.send(embed=discord.Embed(title="<:crossx:1531646651163217920> Access Denied", description="You must outrank my top role to use this command.", color=0xED4245), mention_author=False)

"""
@Author: Aarav
    + Discord: user_aarav
    + Community: AxioN 
    + for any queries reach out Community or DM me.
"""

async def setup(bot):
    await bot.add_cog(Role(bot))