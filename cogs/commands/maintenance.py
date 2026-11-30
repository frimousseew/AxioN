import discord
from discord.ext import commands
from typing import Optional

class Maintenance(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.hidden_channels = {}  # Store hidden channels per guild

    def _footer(self, ctx) -> str:
        return f"-#  Maintenance • Requested by {ctx.author.display_name} "

    @commands.group(name="maintenance", aliases=["maint"], invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def maintenance(self, ctx):
        """Maintenance mode management commands."""
        await ctx.send(
            embed=discord.Embed(
                title="🔧 Maintenance Commands",
                description=(
                    "`maintenance enable` - Enable maintenance mode\n"
                    "`maintenance disable` - Disable maintenance mode"
                ),
                color=discord.Color.orange()
            )
        )

    @maintenance.command(name="enable")
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 5, commands.BucketType.guild)
    async def maintenance_enable(self, ctx):
        """Enable maintenance mode - hide all channels and create maintenance channels."""
        try:
            guild = ctx.guild
            status_msg = await ctx.send(
                embed=discord.Embed(
                    title="🔧 Enabling Maintenance Mode",
                    description="Processing... this may take a moment.",
                    color=discord.Color.orange()
                )
            )

            # Hide all existing channels
            hidden_count = 0
            for channel in guild.channels:
                try:
                    # Store original permissions
                    if guild.id not in self.hidden_channels:
                        self.hidden_channels[guild.id] = {}
                    self.hidden_channels[guild.id][channel.id] = channel.overwrites_for(guild.default_role)
                    
                    # Hide channel
                    await channel.set_permissions(
                        guild.default_role,
                        view_channel=False,
                        reason="Maintenance mode enabled"
                    )
                    hidden_count += 1
                except Exception as e:
                    print(f"Error hiding channel {channel.name}: {e}")

            # Create maintenance-chat
            try:
                maint_chat = await guild.create_text_channel(
                    "maintenance-chat",
                    reason="Maintenance mode enabled"
                )
            except Exception as e:
                print(f"Error creating maintenance-chat: {e}")
                maint_chat = None

            # Create maintenance-announcement (locked)
            try:
                maint_announce = await guild.create_text_channel(
                    "maintenance-announcement",
                    reason="Maintenance mode enabled"
                )
                # Lock the channel - only bot/admins can send messages
                await maint_announce.set_permissions(
                    guild.default_role,
                    send_messages=False,
                    reason="Maintenance announcement channel"
                )
            except Exception as e:
                print(f"Error creating maintenance-announcement: {e}")
                maint_announce = None

            # Create Maintenance VC
            try:
                maint_vc = await guild.create_voice_channel(
                    "Maintenance VC",
                    reason="Maintenance mode enabled"
                )
            except Exception as e:
                print(f"Error creating Maintenance VC: {e}")
                maint_vc = None

            # Send final message
            await status_msg.edit(
                embed=discord.Embed(
                    title="<:Lovebite_Tick:1575858735887159316> Maintenance Mode Enabled",
                    description=(
                        f"✓ Hidden {hidden_count} channels\n"
                        f"✓ Created maintenance-chat\n"
                        f"✓ Created maintenance-announcement (locked)\n"
                        f"✓ Created Maintenance VC\n\n"
                        "Only accessible channels are maintenance channels."
                    ),
                    color=discord.Color.green()
                )
            )
        except Exception as e:
            await ctx.send(
                embed=discord.Embed(
                    title="<:crossout:1575858163004088370> Error",
                    description=f"Failed to enable maintenance mode: {str(e)[:100]}",
                    color=discord.Color.red()
                )
            )

    @maintenance.command(name="disable")
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 5, commands.BucketType.guild)
    async def maintenance_disable(self, ctx):
        """Disable maintenance mode - unhide all channels and delete maintenance channels."""
        try:
            guild = ctx.guild
            status_msg = await ctx.send(
                embed=discord.Embed(
                    title="🔧 Disabling Maintenance Mode",
                    description="Processing... this may take a moment.",
                    color=discord.Color.orange()
                )
            )

            # Unhide all channels
            unhidden_count = 0
            if guild.id in self.hidden_channels:
                for channel_id, original_perms in self.hidden_channels[guild.id].items():
                    try:
                        channel = guild.get_channel(channel_id)
                        if channel:
                            # Restore original permissions
                            await channel.set_permissions(
                                guild.default_role,
                                overwrite=original_perms,
                                reason="Maintenance mode disabled"
                            )
                            unhidden_count += 1
                    except Exception as e:
                        print(f"Error unhiding channel {channel_id}: {e}")
                
                # Clear the stored permissions
                self.hidden_channels[guild.id] = {}

            # Delete maintenance channels
            deleted_channels = []
            for channel in guild.channels:
                if channel.name in ["maintenance-chat", "maintenance-announcement", "Maintenance VC"]:
                    try:
                        await channel.delete(reason="Maintenance mode disabled")
                        deleted_channels.append(channel.name)
                    except Exception as e:
                        print(f"Error deleting channel {channel.name}: {e}")

            # Send final message
            await status_msg.edit(
                embed=discord.Embed(
                    title="<:Lovebite_Tick:1575858735887159316> Maintenance Mode Disabled",
                    description=(
                        f"✓ Unhidden {unhidden_count} channels\n"
                        f"✓ Deleted channels: {', '.join(deleted_channels)}\n\n"
                        "Server is back to normal."
                    ),
                    color=discord.Color.green()
                )
            )
        except Exception as e:
            await ctx.send(
                embed=discord.Embed(
                    title="<:crossout:1575858163004088370> Error",
                    description=f"Failed to disable maintenance mode: {str(e)[:100]}",
                    color=discord.Color.red()
                )
            )


async def setup(bot):
    await bot.add_cog(Maintenance(bot))
