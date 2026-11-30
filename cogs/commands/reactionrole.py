import discord
from discord.ext import commands
import json
import os

class ReactionRoles(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.data_file = "reactionrole.json"
        self.load_data()

    def load_data(self):
        if os.path.exists(self.data_file):
            with open(self.data_file, "r") as f:
                self.reactions = json.load(f)
        else:
            self.reactions = {}

    def save_data(self):
        with open(self.data_file, "w") as f:
            json.dump(self.reactions, f, indent=4)

    # --- Error Handler for Cooldowns ---
    async def cog_command_error(self, ctx, error):
        if isinstance(error, commands.CommandOnCooldown):
            embed = discord.Embed(
                description=f"<:hedwig_wrong:1575869075660214303> | Slow down! Try again in **{error.retry_after:.1f}s**.",
                color=0xEDE4DF
            )
            await ctx.send(embed=embed, delete_after=5)
        elif isinstance(error, commands.MissingPermissions):
            embed = discord.Embed(
                description="<:hedwig_wrong:1575869075660214303> | You need `Manage Roles` permissions.",
                color=0xEDE4DF
            )
            await ctx.send(embed=embed, delete_after=5)

    @commands.hybrid_group(name="reactionrole", aliases=["rr"], invoke_without_command=True)
    @commands.has_permissions(manage_roles=True)
    @commands.guild_only()
    @commands.cooldown(1, 5, commands.BucketType.user) # 5s Cooldown
    async def reactionrole(self, ctx):
        await ctx.send_help(ctx.command)

    @reactionrole.command(name="add", help="Adds Reaction Role To Msg")
    @commands.has_permissions(manage_roles=True)
    @commands.cooldown(1, 5, commands.BucketType.user) # 5s Cooldown
    async def rr_add(self, ctx, message_id: int, emoji: str, role: discord.Role):
        guild_id = str(ctx.guild.id)
        
        try:
            msg = await ctx.channel.fetch_message(message_id)
        except Exception:
            embed = discord.Embed(description="<:hedwig_wrong:1575869075660214303> | Message not found in this channel.", color=0xEDE4DF)
            return await ctx.send(embed=embed)

        if guild_id not in self.reactions:
            self.reactions[guild_id] = {}
        
        mid_str = str(message_id)
        if mid_str not in self.reactions[guild_id]:
            self.reactions[guild_id][mid_str] = []

        self.reactions[guild_id][mid_str].append({
            "emoji": emoji,
            "role_id": role.id
        })
        
        try:
            await msg.add_reaction(emoji)
            self.save_data()
            embed = discord.Embed(description=f"<:Lovebite_Tick:1575858735887159316> | Successfully added {emoji} for {role.mention}", color=0x1A1818)
            await ctx.send(embed=embed)
        except Exception:
            embed = discord.Embed(description="<:hedwig_wrong:1575869075660214303> | I cannot use that emoji or add reactions.", color=0xEDE4DF)
            await ctx.send(embed=embed)

    @reactionrole.command(name="remove", help="Removes a specific reaction role")
    @commands.has_permissions(manage_roles=True)
    @commands.cooldown(1, 5, commands.BucketType.user) # 5s Cooldown
    async def rr_remove(self, ctx, message_id: int, emoji: str):
        guild_id = str(ctx.guild.id)
        mid_str = str(message_id)

        if guild_id in self.reactions and mid_str in self.reactions[guild_id]:
            initial_count = len(self.reactions[guild_id][mid_str])
            self.reactions[guild_id][mid_str] = [r for r in self.reactions[guild_id][mid_str] if r['emoji'] != emoji]
            
            if len(self.reactions[guild_id][mid_str]) < initial_count:
                self.save_data()
                embed = discord.Embed(description=f"<:Lovebite_Tick:1575858735887159316> | Removed reaction {emoji} from message `{message_id}`", color=0x1A1818)
                return await ctx.send(embed=embed)

        embed = discord.Embed(description="<:hedwig_wrong:1575869075660214303> | Reaction role not found.", color=0xEDE4DF)
        await ctx.send(embed=embed)

    @reactionrole.command(name="reset", help="Removes all reaction Roles of msg id")
    @commands.has_permissions(manage_roles=True)
    @commands.cooldown(1, 5, commands.BucketType.user) # 5s Cooldown
    async def rr_reset(self, ctx, message_id: int):
        guild_id = str(ctx.guild.id)
        mid_str = str(message_id)

        if guild_id in self.reactions and mid_str in self.reactions[guild_id]:
            del self.reactions[guild_id][mid_str]
            self.save_data()
            embed = discord.Embed(description=f"<:Lovebite_Tick:1575858735887159316> | All reaction roles for message `{message_id}` have been cleared.", color=0x1A1818)
            return await ctx.send(embed=embed)

        embed = discord.Embed(description="<:hedwig_wrong:1575869075660214303> | No reaction roles found for that message.", color=0xEDE4DF)
        await ctx.send(embed=embed)

    @reactionrole.command(name="list", help="Shows all reaction roles of server")
    @commands.has_permissions(manage_roles=True)
    @commands.cooldown(1, 5, commands.BucketType.user) # 5s Cooldown
    async def rr_list(self, ctx):
        guild_id = str(ctx.guild.id)
        if guild_id not in self.reactions or not self.reactions[guild_id]:
            embed = discord.Embed(description="<:hedwig_wrong:1575869075660214303> | No reaction roles set in this server.", color=0xEDE4DF)
            return await ctx.send(embed=embed)

        embed = discord.Embed(title=f"Reaction Roles - {ctx.guild.name}", color=0x1A1818)
        for msg_id, data in self.reactions[guild_id].items():
            content = ""
            for item in data:
                role = ctx.guild.get_role(item['role_id'])
                role_name = role.mention if role else "Deleted Role"
                content += f"{item['emoji']} -> {role_name}\n"
            embed.add_field(name=f"Message ID: {msg_id}", value=content, inline=False)
        
        await ctx.send(embed=embed)

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload):
        if payload.member.bot:
            return
        
        guild_id = str(payload.guild_id)
        msg_id = str(payload.message_id)
        emoji = str(payload.emoji)

        if guild_id in self.reactions and msg_id in self.reactions[guild_id]:
            for item in self.reactions[guild_id][msg_id]:
                if item['emoji'] == emoji:
                    role = payload.member.guild.get_role(item['role_id'])
                    if role:
                        try:
                            await payload.member.add_roles(role, reason="Reaction Role")
                        except:
                            pass

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload):
        guild_id = str(payload.guild_id)
        msg_id = str(payload.message_id)
        emoji = str(payload.emoji)

        if guild_id in self.reactions and msg_id in self.reactions[guild_id]:
            for item in self.reactions[guild_id][msg_id]:
                if item['emoji'] == emoji:
                    guild = self.bot.get_guild(payload.guild_id)
                    member = guild.get_member(payload.user_id)
                    role = guild.get_role(item['role_id'])
                    if role and member:
                        try:
                            await member.remove_roles(role, reason="Reaction Role Removed")
                        except:
                            pass

async def setup(bot):
    await bot.add_cog(ReactionRoles(bot))