import discord
from discord.ext import commands
from discord import ui
from datetime import datetime, timezone
from utils.Tools import *

class SnipeView(ui.LayoutView):
    def __init__(self, bot, snipes, user_id, requester):
        super().__init__(timeout=120)
        self.bot = bot
        self.snipes = snipes
        self.index = 0
        self.user_id = user_id
        self.requester = requester 
        self.message = None
        self.build_layout()

    def build_layout(self):
        """Rebuilds the CV2 layout. Uses mentions without triggering pings."""
        self.clear_items()
        snipe = self.snipes[self.index]

        container = ui.Container()
        
        # Header
        container.add_item(ui.TextDisplay(f"### Recently Deleted | {self.index + 1} of {len(self.snipes)}"))
        
        # Author format: Author : @userping (userid)
        # Note: <@id> will look like a mention but allowed_mentions=none prevents the ping
        uid = snipe['author_id']
        header_text = (
            f"**Author :** <@{uid}> (`{uid}`)\n"
            f"**Deleted:** <t:{snipe['deleted_at']}:R>"
        )
        container.add_item(ui.TextDisplay(header_text))
        container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))

        # Content Section
        if snipe['content'] and snipe['content'] != "-":
            container.add_item(ui.TextDisplay(f"**Content:**\n```\n{snipe['content']}```"))
        
        # Footer
        container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        container.add_item(ui.TextDisplay(f"-# Requested by {self.requester.name}"))
        
        self.add_item(container)

        # Navigation ActionRow
        is_single = len(self.snipes) <= 1
        row = ui.ActionRow()
        
        btn_first = ui.Button(label="First", style=discord.ButtonStyle.secondary, disabled=(self.index == 0 or is_single))
        btn_prev = ui.Button(label="Prev", style=discord.ButtonStyle.secondary, disabled=(self.index == 0 or is_single))
        btn_del = ui.Button(label="Delete", style=discord.ButtonStyle.danger)
        btn_next = ui.Button(label="Next", style=discord.ButtonStyle.secondary, disabled=(self.index == len(self.snipes) - 1 or is_single))
        btn_last = ui.Button(label="Last", style=discord.ButtonStyle.secondary, disabled=(self.index == len(self.snipes) - 1 or is_single))

        # Button Callbacks
        async def cb_first(it): 
            self.index = 0
            self.build_layout()
            await it.response.edit_message(view=self, allowed_mentions=discord.AllowedMentions.none())

        async def cb_prev(it): 
            self.index = max(0, self.index - 1)
            self.build_layout()
            await it.response.edit_message(view=self, allowed_mentions=discord.AllowedMentions.none())

        async def cb_del(it): 
            await it.message.delete()

        async def cb_next(it): 
            self.index = min(len(self.snipes) - 1, self.index + 1)
            self.build_layout()
            await it.response.edit_message(view=self, allowed_mentions=discord.AllowedMentions.none())

        async def cb_last(it): 
            self.index = len(self.snipes) - 1
            self.build_layout()
            await it.response.edit_message(view=self, allowed_mentions=discord.AllowedMentions.none())

        btn_first.callback = cb_first
        btn_prev.callback = cb_prev
        btn_del.callback = cb_del
        btn_next.callback = cb_next
        btn_last.callback = cb_last

        for btn in [btn_first, btn_prev, btn_del, btn_next, btn_last]:
            row.add_item(btn)
        
        self.add_item(row)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("This interaction is not for you.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        try:
            if self.message:
                await self.message.edit(view=self)
        except: pass

class Snipe(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.snipes = {}

    @commands.Cog.listener()
    async def on_message_delete(self, message):
        if not message.guild or message.author.bot:
            return
        
        if message.channel.id not in self.snipes:
            self.snipes[message.channel.id] = []
            
        data = {
            'author_name': message.author.name,
            'author_id': message.author.id,
            'content': message.content or "[No Content]",
            'deleted_at': int(datetime.now(timezone.utc).timestamp())
        }

        self.snipes[message.channel.id].insert(0, data)
        self.snipes[message.channel.id] = self.snipes[message.channel.id][:10]

    @commands.hybrid_command(name='snipe', help="Shows recently deleted messages.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.has_permissions(manage_messages=True)
    async def snipe(self, ctx):
        channel_snipes = self.snipes.get(ctx.channel.id, [])
        
        if not channel_snipes:
            view = ui.LayoutView()
            c = ui.Container()
            c.add_item(ui.TextDisplay("### No Snipes"))
            c.add_item(ui.TextDisplay("No recently deleted messages found in this channel."))
            view.add_item(c)
            return await ctx.send(view=view)

        view = SnipeView(self.bot, channel_snipes, ctx.author.id, ctx.author)
        # Using AllowedMentions.none() ensures the mention in the UI doesn't ping
        message = await ctx.send(
            view=view, 
            allowed_mentions=discord.AllowedMentions.none()
        )
        view.message = message

async def setup(bot):
    await bot.add_cog(Snipe(bot))