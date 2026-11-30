import discord
from discord.ext import commands
from discord import ui, ButtonStyle, SelectOption
import requests
import asyncio

class MapView(ui.View):
    def __init__(self, bot, location, ctx):
        super().__init__(timeout=None)
        self.bot = bot
        self.location = location
        self.ctx = ctx
        self.zoom_level = 12  # Adjusted zoom to prevent blank tiles in rural areas
        self.map_style = 'map'
        self.map_size = '800,600'
        self.latitude, self.longitude = self.get_coordinates(location)
        self.update_map()

        self.add_item(MapStyleSelect(self))
        self.add_item(MapSizeSelect(self))

    def get_coordinates(self, location):
        try:
            headers = {'User-Agent': 'AxioN Bot (https://axionbotz.vercel.app/)'}
            response = requests.get(f'https://nominatim.openstreetmap.org/search?q={location}&format=json', headers=headers)
            response.raise_for_status()
            data = response.json()
            if not data:
                return None, None
            return float(data[0]['lat']), float(data[0]['lon'])
        except Exception:
            return None, None

    def update_map(self):
        if self.latitude is None or self.longitude is None:
            return
        # Added 'locations' parameter to place a marker at the search result
        self.map_url = (
            f"https://www.mapquestapi.com/staticmap/v5/map?"
            f"key=E2SaL3qiTpXQ43nxZFBp0wzEnBI6pqbG&"
            f"center={self.latitude},{self.longitude}&"
            f"zoom={self.zoom_level}&"
            f"size={self.map_size}&"
            f"type={self.map_style}&"
            f"locations={self.latitude},{self.longitude}|marker-sm-blue"
        )

    async def update_embed(self, interaction: discord.Interaction, content: str = None):
        self.update_map()
        embed = discord.Embed(title=f"Map of {self.location}", color=0x2b2d31)
        embed.description = "Below is the map for your requested location:"
        
        # UI matched to your Userinfo/Roles style
        embed.add_field(name="🌐 Open in Webpage", value=f"➜ **[Click Here](https://www.openstreetmap.org/?mlat={self.latitude}&mlon={self.longitude}&zoom={self.zoom_level})**", inline=False)
        embed.add_field(name="🔍 Details", value=f"> **Zoom:** {self.zoom_level}\n> **Style:** {self.map_style}", inline=True)
        embed.add_field(name="📍 Coordinates", value=f"> **Lat:** {round(self.latitude, 4)}\n> **Lon:** {round(self.longitude, 4)}", inline=True)
        
        embed.set_image(url=self.map_url)
        embed.set_footer(text=f"Requested By {self.ctx.author}", icon_url=self.ctx.author.display_avatar.url)

        if not interaction.response.is_done():
            await interaction.response.edit_message(embed=embed, view=self)
        else:
            await interaction.message.edit(embed=embed, view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user != self.ctx.author:
            await interaction.response.send_message("Only the person who requested the map can use these buttons.", ephemeral=True)
            return False
        return True

    @ui.button(emoji="⬅️", style=ButtonStyle.secondary)
    async def move_left(self, interaction: discord.Interaction, button: ui.Button):
        self.longitude -= 0.01
        await self.update_embed(interaction)

    @ui.button(emoji="⬆️", style=ButtonStyle.secondary)
    async def move_up(self, interaction: discord.Interaction, button: ui.Button):
        self.latitude += 0.01
        await self.update_embed(interaction)

    @ui.button(emoji="⬇️", style=ButtonStyle.secondary)
    async def move_down(self, interaction: discord.Interaction, button: ui.Button):
        self.latitude -= 0.01
        await self.update_embed(interaction)

    @ui.button(emoji="<:transfer:1475671432724746301>", style=ButtonStyle.secondary)
    async def move_right(self, interaction: discord.Interaction, button: ui.Button):
        self.longitude += 0.01
        await self.update_embed(interaction)

    @ui.button(emoji="<:delete:1475508497675190282>", style=ButtonStyle.danger)
    async def delete_embed(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.message.delete()

# --- Select Menus ---

class MapStyleSelect(ui.Select):
    def __init__(self, map_view):
        self.map_view = map_view
        options = [
            SelectOption(label='Standard', value='map'),
            SelectOption(label='Satellite', value='sat'),
            SelectOption(label='Hybrid', value='hyb'),
            SelectOption(label='Dark', value='dark'),
        ]
        super().__init__(placeholder='Select Map Style', options=options)

    async def callback(self, interaction: discord.Interaction):
        self.map_view.map_style = self.values[0]
        await self.map_view.update_embed(interaction)

class MapSizeSelect(ui.Select):
    def __init__(self, map_view):
        self.map_view = map_view
        options = [
            SelectOption(label='Small', value='400,300'),
            SelectOption(label='Medium', value='800,600'),
            SelectOption(label='Large', value='1000,800')
        ]
        super().__init__(placeholder='Select Map Size', options=options)

    async def callback(self, interaction: discord.Interaction):
        self.map_view.map_size = self.values[0]
        await self.map_view.update_embed(interaction)

# --- Cog ---

class Map(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="map", help="Shows a map of a location")
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def map_cmd(self, ctx, *, location: str):
        async with ctx.typing():
            view = MapView(self.bot, location, ctx)
            if view.latitude is None:
                return await ctx.send("Could not find that location. Please be more specific.")

            embed = discord.Embed(title=f"Map of {location}", color=0x2b2d31)
            embed.description = "Below is the map for your requested location:"
            embed.add_field(name="🌐 Open in Webpage", value=f"➜ **[Click Here](https://www.openstreetmap.org/?mlat={view.latitude}&mlon={view.longitude}&zoom={view.zoom_level})**", inline=False)
            embed.add_field(name="🔍 Details", value=f"> **Zoom:** {view.zoom_level}\n> **Style:** {view.map_style}", inline=True)
            embed.add_field(name="📍 Coordinates", value=f"> **Lat:** {round(view.latitude, 4)}\n> **Lon:** {round(view.longitude, 4)}", inline=True)
            
            embed.set_image(url=view.map_url)
            embed.set_footer(text=f"Requested By {ctx.author}", icon_url=ctx.author.display_avatar.url)
            
            await ctx.send(embed=embed, view=view)

