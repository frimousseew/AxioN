import discord
from discord.ext import commands
from discord import ui
from utils.Tools import *

# ─── V2 Layout Helper ────────────────────────────────────────────────────────
def v2_msg(title: str, description: str, author=None, content: str = None) -> ui.LayoutView:
    view = ui.LayoutView()
    c = ui.Container()
    text = ""
    
    if content:
        text += f"{content}\n\n"
    if title:
        text += f"### {title}\n"
    text += description
    
    c.add_item(ui.TextDisplay(text))
    
    if author:
        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        c.add_item(ui.TextDisplay(f"-#  Requested by {author.display_name} "))
        
    view.add_item(c)
    return view

class Status(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="status", help="Shows the status of the user in detail.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def status(self, ctx, user: discord.User = None):
        user = user or ctx.author
        
        # Initial processing message
        processing = await ctx.send("<a:loading:1467512660538167339> **Fetching status details...**")

        status_emojis = {
            "online": "<:online:1575941986991739053> Online",
            "idle": "<:idle:1575942316168843264> Idle",
            "dnd": "<:dnd:1575941990552440862> Do Not Disturb",
            "offline": "<:offline:1575941994037907486> Offline"
        }

        # Attempt to find the user in a shared guild to get presence data
        member = None
        for guild in self.bot.guilds:
            member = guild.get_member(user.id)
            if member:
                break

        # Start building the CV2 Layout
        view = ui.LayoutView()
        container = ui.Container()
        
        container.add_item(ui.TextDisplay(f"### Presence: {user.display_name}"))
        
        # Status & Client Type
        presence_info = ""
        if member:
            current_status = status_emojis.get(str(member.status), status_emojis["offline"])
            presence_info += f"**Status:** {current_status}\n"
            
            clients = []
            if member.mobile_status != discord.Status.offline: clients.append("Mobile 📱")
            if member.desktop_status != discord.Status.offline: clients.append("Desktop 💻")
            if member.web_status != discord.Status.offline: clients.append("Web 🌐")
            
            if clients:
                presence_info += f"**Active on:** {', '.join(clients)}\n"
        else:
            presence_info += f"**Status:** {status_emojis['offline']} (User not in shared servers)\n"

        container.add_item(ui.TextDisplay(presence_info))

        # Custom Status and Activities
        if member and member.activities:
            container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
            
            custom_status = self.get_custom_status(member)
            if custom_status:
                container.add_item(ui.TextDisplay(f"**Custom Status:**\n{custom_status}"))
                container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))

            activity_text = self.get_activity_text(member.activities)
            if activity_text:
                container.add_item(ui.TextDisplay(f"**Activities:**\n{activity_text}"))

        # Footer
        container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        container.add_item(ui.TextDisplay(f"-#  User ID: `{user.id}`  Requested by {ctx.author.display_name}"))
        
        view.add_item(container)
        
        # Edit the processing message with the new View
        await processing.edit(content=None, view=view)

    def get_custom_status(self, member):
        for activity in member.activities:
            if isinstance(activity, discord.CustomActivity):
                status_text = activity.name or ""
                # Filter out the default "Custom Status" placeholder string
                if activity.name == "Custom Status":
                    status_text = ""
                
                status_emoji = str(activity.emoji) if activity.emoji else ""

                if status_emoji and not status_text:
                    return status_emoji
                elif status_emoji and status_text:
                    return f"{status_emoji} {status_text}"
                elif status_text:
                    return status_text
        return None

    def get_activity_text(self, activities):
        activity_list = []
        for activity in activities:
            if isinstance(activity, discord.Game):
                activity_list.append(f"🎮 Playing **{activity.name}**")
            elif isinstance(activity, discord.Streaming):
                activity_list.append(f"🎬 Streaming **{activity.name}** on [Twitch]({activity.url})")
            elif isinstance(activity, discord.Spotify):
                # Using standard markdown for links in TextDisplay
                activity_list.append(f"🎧 Listening to **{activity.title}** by **{activity.artist}**")
            elif isinstance(activity, discord.Activity):
                activity_list.append(f"✨ {activity.type.name.capitalize()} **{activity.name}**")
        
        return "\n".join(activity_list) if activity_list else None

async def setup(bot):
    await bot.add_cog(Status(bot))