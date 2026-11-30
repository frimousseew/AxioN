import discord
from discord.ext import commands
import json
import os
from datetime import datetime, timedelta
from utils.Tools import *


class ServerSettings(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.temprole_db = "db/temprole.json"
        self._load_temprole_db()

    def _load_temprole_db(self):
        """Load temprole database"""
        if not os.path.exists(self.temprole_db):
            with open(self.temprole_db, 'w') as f:
                json.dump({}, f)

    def _read_temprole_db(self):
        """Read temprole database"""
        with open(self.temprole_db, 'r') as f:
            return json.load(f)

    def _write_temprole_db(self, data):
        """Write temprole database"""
        with open(self.temprole_db, 'w') as f:
            json.dump(data, f, indent=4)

    def _parse_duration(self, duration_str: str) -> timedelta:
        """Parse duration string like 1h, 1w, 1m, 1y"""
        if not duration_str:
            return None
        
        try:
            amount = int(''.join(filter(str.isdigit, duration_str)))
            unit = ''.join(filter(str.isalpha, duration_str)).lower()
            
            if unit == 'h':
                return timedelta(hours=amount)
            elif unit == 'd':
                return timedelta(days=amount)
            elif unit == 'w':
                return timedelta(weeks=amount)
            elif unit == 'm':
                return timedelta(days=amount * 30)
            elif unit == 'y':
                return timedelta(days=amount * 365)
            else:
                return None
        except:
            return None

    # ============ SET COMMANDS ============

    @commands.group()
    @commands.has_permissions(administrator=True)
    async def set(self, ctx):
        """Server settings commands"""
        if ctx.invoked_subcommand is None:
            await ctx.send("Please specify a subcommand: `icon`, `banner`, or `name`")

    @set.command(name="icon")
    @commands.has_permissions(administrator=True)
    async def set_icon(self, ctx, url: str = None):
        """Change Server Icon - Admin/Owner only
        
        Usage: set icon <url> or attach an image
        """
        try:
            icon_data = None
            
            if ctx.message.attachments:
                icon_data = await ctx.message.attachments[0].read()
            elif url:
                import aiohttp
                async with aiohttp.ClientSession() as session:
                    async with session.get(url) as resp:
                        if resp.status == 200:
                            icon_data = await resp.read()
                        else:
                            return await ctx.send("<:crossout:1575858163004088370> Failed to download image from URL")
            else:
                return await ctx.send("<:crossout:1575858163004088370> Please provide an attachment or URL")

            if icon_data:
                await ctx.guild.edit(icon=icon_data)
                embed = discord.Embed(
                    title="<:Lovebite_Tick:1575858735887159316> Server Icon Updated",
                    description=f"Icon changed by {ctx.author.mention}",
                    color=discord.Color.green()
                )
                await ctx.send(embed=embed)
        except Exception as e:
            await ctx.send(f"<:crossout:1575858163004088370> Error: {str(e)}")

    @set.command(name="banner")
    @commands.has_permissions(administrator=True)
    async def set_banner(self, ctx, url: str = None):
        """Change Server Banner - Admin/Owner only
        
        Usage: set banner <url> or attach an image
        """
        try:
            banner_data = None
            
            if ctx.message.attachments:
                banner_data = await ctx.message.attachments[0].read()
            elif url:
                import aiohttp
                async with aiohttp.ClientSession() as session:
                    async with session.get(url) as resp:
                        if resp.status == 200:
                            banner_data = await resp.read()
                        else:
                            return await ctx.send("<:crossout:1575858163004088370> Failed to download image from URL")
            else:
                return await ctx.send("<:crossout:1575858163004088370> Please provide an attachment or URL")

            if banner_data:
                await ctx.guild.edit(banner=banner_data)
                embed = discord.Embed(
                    title="<:Lovebite_Tick:1575858735887159316> Server Banner Updated",
                    description=f"Banner changed by {ctx.author.mention}",
                    color=discord.Color.green()
                )
                await ctx.send(embed=embed)
        except Exception as e:
            await ctx.send(f"<:crossout:1575858163004088370> Error: {str(e)}")

    @set.command(name="name")
    @commands.has_permissions(administrator=True)
    async def set_name(self, ctx, *, name: str):
        """Change Server Name
        
        Usage: set name <new name>
        """
        try:
            if len(name) < 2 or len(name) > 100:
                return await ctx.send("<:crossout:1575858163004088370> Server name must be between 2-100 characters")
            
            old_name = ctx.guild.name
            await ctx.guild.edit(name=name)
            
            embed = discord.Embed(
                title="<:Lovebite_Tick:1575858735887159316> Server Name Updated",
                description=f"**Old Name:** {old_name}\n**New Name:** {name}",
                color=discord.Color.green()
            )
            embed.set_footer(text=f"Changed by {ctx.author}")
            await ctx.send(embed=embed)
        except Exception as e:
            await ctx.send(f"<:crossout:1575858163004088370> Error: {str(e)}")

    # ============ DRAG COMMANDS ============

    @commands.command()
    @commands.has_permissions(move_members=True)
    async def drag(self, ctx, target=None, channel: discord.VoiceChannel = None):
        """Drag member(s) to a voice channel
        
        Usage: 
        - drag @user #channel
        - drag all #from_channel #to_channel
        """
        try:
            if not target:
                return await ctx.send("<:crossout:1575858163004088370> Please specify a user or use 'all'")

            if target.lower() == "all":
                if not channel:
                    return await ctx.send("<:crossout:1575858163004088370> Please specify the target channel")
                
                # Get source channel from argument
                if len(ctx.message.mentions) == 0 and not isinstance(channel, discord.VoiceChannel):
                    return await ctx.send("<:crossout:1575858163004088370> Please specify source and target channels")
                
                source_channel = ctx.author.voice.channel if ctx.author.voice else None
                
                # Try to get source from message
                channels_mentioned = [c for c in ctx.guild.voice_channels]
                
                await ctx.send("<:crossout:1575858163004088370> Invalid usage. Use: `drag all <source_channel> <target_channel>`")
                return

            # Single user drag
            user = None
            if ctx.message.mentions:
                user = ctx.message.mentions[0]
            else:
                try:
                    user = await commands.MemberConverter().convert(ctx, target)
                except:
                    return await ctx.send("<:crossout:1575858163004088370> User not found")

            if not channel:
                return await ctx.send("<:crossout:1575858163004088370> Please specify a voice channel")

            if not user.voice:
                return await ctx.send(f"<:crossout:1575858163004088370> {user.mention} is not in a voice channel")

            await user.move_to(channel)
            embed = discord.Embed(
                title="<:Lovebite_Tick:1575858735887159316> Member Moved",
                description=f"{user.mention} moved to {channel.mention}",
                color=discord.Color.green()
            )
            await ctx.send(embed=embed)

        except Exception as e:
            await ctx.send(f"<:crossout:1575858163004088370> Error: {str(e)}")

    @commands.command()
    @commands.has_permissions(move_members=True)
    async def dragall(self, ctx, source: discord.VoiceChannel, target: discord.VoiceChannel):
        """Move all members from one voice channel to another
        
        Usage: dragall <source_channel> <target_channel>
        """
        try:
            if not source:
                return await ctx.send("<:crossout:1575858163004088370> Source channel not found")
            if not target:
                return await ctx.send("<:crossout:1575858163004088370> Target channel not found")

            members = source.members
            if not members:
                return await ctx.send(f"<:crossout:1575858163004088370> No members in {source.mention}")

            moved_count = 0
            for member in members:
                try:
                    await member.move_to(target)
                    moved_count += 1
                except:
                    pass

            embed = discord.Embed(
                title="<:Lovebite_Tick:1575858735887159316> Members Moved",
                description=f"Moved {moved_count}/{len(members)} members from {source.mention} to {target.mention}",
                color=discord.Color.green()
            )
            await ctx.send(embed=embed)

        except Exception as e:
            await ctx.send(f"<:crossout:1575858163004088370> Error: {str(e)}")

    # ============ TEMPROLE COMMANDS ============

    @commands.group()
    @commands.has_permissions(manage_roles=True)
    async def temprole(self, ctx):
        """Temporary role management commands"""
        if ctx.invoked_subcommand is None:
            await ctx.send("Use: `temprole @user <role> <duration>`, `temprole list`, or `temprole reset`")

    @temprole.command(name="give")
    @commands.has_permissions(manage_roles=True)
    async def temprole_give(self, ctx, user: discord.Member, role, duration: str):
        """Give a temporary role to a user
        
        Usage: temprole @user <role_mention/id> <duration>
        Example: temprole @user @Member 1h
        """
        try:
            # Parse role
            try:
                role_obj = await commands.RoleConverter().convert(ctx, role)
            except:
                return await ctx.send("<:crossout:1575858163004088370> Role not found")

            # Parse duration
            delta = self._parse_duration(duration)
            if not delta:
                return await ctx.send("<:crossout:1575858163004088370> Invalid duration. Use format like: 1h, 1d, 1w, 1m, 1y")

            expiry_time = datetime.utcnow() + delta

            # Add role to user
            await user.add_roles(role_obj)

            # Store in database
            db = self._read_temprole_db()
            guild_id = str(ctx.guild.id)
            user_id = str(user.id)
            role_id = str(role_obj.id)

            if guild_id not in db:
                db[guild_id] = {}
            if user_id not in db[guild_id]:
                db[guild_id][user_id] = []

            db[guild_id][user_id].append({
                "role_id": role_id,
                "expiry": expiry_time.isoformat(),
                "duration": duration
            })

            self._write_temprole_db(db)

            embed = discord.Embed(
                title="<:Lovebite_Tick:1575858735887159316> Temporary Role Added",
                description=f"**User:** {user.mention}\n**Role:** {role_obj.mention}\n**Duration:** {duration}\n**Expires:** <t:{int(expiry_time.timestamp())}:R>",
                color=discord.Color.green()
            )
            await ctx.send(embed=embed)

        except Exception as e:
            await ctx.send(f"<:crossout:1575858163004088370> Error: {str(e)}")

    @temprole.command(name="list")
    async def temprole_list(self, ctx):
        """List all temporary roles"""
        try:
            db = self._read_temprole_db()
            guild_id = str(ctx.guild.id)

            if guild_id not in db or not db[guild_id]:
                return await ctx.send("<:crossout:1575858163004088370> No temporary roles in this server")

            embed = discord.Embed(
                title="<:Commands:1462107056290140286> Temporary Roles",
                color=discord.Color.blue()
            )

            for user_id, roles in db[guild_id].items():
                try:
                    user = await self.bot.fetch_user(int(user_id))
                    role_list = []
                    for role_data in roles:
                        role = ctx.guild.get_role(int(role_data["role_id"]))
                        if role:
                            expiry = datetime.fromisoformat(role_data["expiry"])
                            role_list.append(f"{role.mention} (expires <t:{int(expiry.timestamp())}:R>)")
                    
                    if role_list:
                        embed.add_field(name=str(user), value="\n".join(role_list), inline=False)
                except:
                    pass

            await ctx.send(embed=embed)

        except Exception as e:
            await ctx.send(f"<:crossout:1575858163004088370> Error: {str(e)}")

    @temprole.command(name="reset")
    @commands.has_permissions(manage_roles=True)
    async def temprole_reset(self, ctx):
        """Reset all temporary roles and remove expired roles"""
        try:
            db = self._read_temprole_db()
            guild_id = str(ctx.guild.id)

            if guild_id not in db:
                return await ctx.send("<:crossout:1575858163004088370> No temporary roles to reset")

            removed_count = 0
            for user_id, roles in db[guild_id].items():
                try:
                    member = await ctx.guild.fetch_member(int(user_id))
                    for role_data in roles:
                        role = ctx.guild.get_role(int(role_data["role_id"]))
                        if role and role in member.roles:
                            await member.remove_roles(role)
                            removed_count += 1
                except:
                    pass

            db[guild_id] = {}
            self._write_temprole_db(db)

            embed = discord.Embed(
                title="<:Lovebite_Tick:1575858735887159316> Temporary Roles Reset",
                description=f"Removed {removed_count} temporary role(s)",
                color=discord.Color.green()
            )
            await ctx.send(embed=embed)

        except Exception as e:
            await ctx.send(f"<:crossout:1575858163004088370> Error: {str(e)}")

    # ============ HARDBAN / HARDKICK ============

    @commands.command()
    @commands.has_permissions(ban_members=True)
    async def hardban(self, ctx, user: discord.User, *, reason: str = "No reason provided"):
        """Ban a user and delete their message history
        
        Usage: hardban @user [reason]
        """
        try:
            guild_member = ctx.guild.get_member(user.id)
            
            if guild_member and guild_member.top_role >= ctx.author.top_role:
                return await ctx.send("<:crossout:1575858163004088370> You cannot ban this user (insufficient permissions)")

            # Delete messages and ban
            await ctx.guild.ban(user, reason=reason, delete_message_seconds=604800)  # 7 days of messages

            embed = discord.Embed(
                title="<:Lovebite_Tick:1575858735887159316> User Banned",
                description=f"**User:** {user.mention}\n**Reason:** {reason}\n**Messages Deleted:** 7 days",
                color=discord.Color.red()
            )
            embed.set_footer(text=f"Banned by {ctx.author}")
            await ctx.send(embed=embed)

        except Exception as e:
            await ctx.send(f"<:crossout:1575858163004088370> Error: {str(e)}")

    @commands.command()
    @commands.has_permissions(kick_members=True)
    async def hardkick(self, ctx, user: discord.Member, *, reason: str = "No reason provided"):
        """Kick a user from the server
        
        Usage: hardkick @user [reason]
        """
        try:
            if user.top_role >= ctx.author.top_role:
                return await ctx.send("<:crossout:1575858163004088370> You cannot kick this user (insufficient permissions)")

            await user.kick(reason=reason)

            embed = discord.Embed(
                title="<:Lovebite_Tick:1575858735887159316> User Kicked",
                description=f"**User:** {user.mention}\n**Reason:** {reason}",
                color=discord.Color.orange()
            )
            embed.set_footer(text=f"Kicked by {ctx.author}")
            await ctx.send(embed=embed)

        except Exception as e:
            await ctx.send(f"<:crossout:1575858163004088370> Error: {str(e)}")

    # ============ REVEAL COMMAND ============

    @commands.command()
    @commands.has_permissions(manage_channels=True)
    async def reveal(self, ctx, target):
        """Reveal a channel to a member or role
        
        Usage: reveal @user or reveal @role or reveal <user_id> or reveal <role_id>
        """
        try:
            user = None
            role = None

            # Try to get user mention
            if ctx.message.mentions:
                user = ctx.message.mentions[0]
            else:
                # Try user ID
                try:
                    user = await self.bot.fetch_user(int(target))
                except:
                    pass

            # Try to get role
            if not user:
                try:
                    role = await commands.RoleConverter().convert(ctx, target)
                except:
                    pass

            if not user and not role:
                return await ctx.send("<:crossout:1575858163004088370> User or role not found")

            # Reveal current channel
            channel = ctx.channel

            if user:
                await channel.set_permissions(user, view_channel=True)
                embed = discord.Embed(
                    title="<:Lovebite_Tick:1575858735887159316> Channel Revealed",
                    description=f"Channel revealed to {user.mention}",
                    color=discord.Color.green()
                )
            else:
                await channel.set_permissions(role, view_channel=True)
                embed = discord.Embed(
                    title="<:Lovebite_Tick:1575858735887159316> Channel Revealed",
                    description=f"Channel revealed to {role.mention}",
                    color=discord.Color.green()
                )

            await ctx.send(embed=embed)

        except Exception as e:
            await ctx.send(f"<:crossout:1575858163004088370> Error: {str(e)}")


async def setup(bot):
    await bot.add_cog(ServerSettings(bot))


"""
@Author: Aarav
    + Discord: user_aarav
    + Community: AxioN 
    + for any queries reach out Community or DM me.
"""
