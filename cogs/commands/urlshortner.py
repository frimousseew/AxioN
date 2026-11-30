import discord
from discord.ext import commands
import aiohttp
import re
import asyncio


class URLShortner(commands.Cog):
    """URL Shortner cog for shortening long URLs"""
    
    def __init__(self, bot):
        self.bot = bot
        self.aiohttp_session = aiohttp.ClientSession()
        # Regex to validate URLs
        self._URL_REGEX = r'^https?://[^\s]+$'
    
    def is_valid_url(self, url: str) -> bool:
        """Check if the provided string is a valid URL"""
        return re.match(self._URL_REGEX, url) is not None
    
    async def shorten_url(self, long_url: str) -> dict:
        """
        Shorten a URL using is.gd API
        Returns a dict with 'success' and 'short_url' or 'error'
        """
        try:
            # Use is.gd API for URL shortening (no authentication required)
            async with self.aiohttp_session.get(
                'https://is.gd/create.php',
                params={'format': 'json', 'url': long_url},
                timeout=aiohttp.ClientTimeout(total=10)
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    if 'shorturl' in data:
                        return {
                            'success': True,
                            'short_url': data['shorturl']
                        }
                    else:
                        return {
                            'success': False,
                            'error': data.get('error', 'Failed to shorten URL')
                        }
                else:
                    return {
                        'success': False,
                        'error': f'API returned status {response.status}'
                    }
        except asyncio.TimeoutError:
            return {
                'success': False,
                'error': 'Request timeout while shortening URL'
            }
        except Exception as e:
            return {
                'success': False,
                'error': f'Error: {str(e)}'
            }
    
    @commands.command(
        name='urlshortener',
        aliases=['urlshorten', 'shortenurl'],
        description='Shortens a long URL into a compact form',
        usage='urlshortener <url>'
    )
    @commands.cooldown(1, 2, commands.BucketType.user)
    async def urlshortener(self, ctx, *, url: str):
        """
        Shortens a long, complex URL into a short form
        
        Usage: urlshortener <url>
        Example: urlshortener https://www.example.com/very/long/url/path
        """
        url = url.strip('<>')
        
        if not self.is_valid_url(url):
            embed = discord.Embed(
                title="<:crossout:1575858163004088370> Invalid URL",
                description="Please provide a valid URL starting with `http://` or `https://`",
                color=discord.Color.red()
            )
            await ctx.reply(embed=embed, mention_author=False)
            return
        
        # Check if URL is already short
        if len(url) <= 30:
            embed = discord.Embed(
                title="<:Info:1474400038208929853> URL Already Short",
                description=f"Your URL is already short enough:\n`{url}`",
                color=discord.Color.blue()
            )
            await ctx.reply(embed=embed, mention_author=False)
            return
        
        # Show loading status
        async with ctx.typing():
            result = await self.shorten_url(url)
        
        if result['success']:
            embed = discord.Embed(
                title="<:Lovebite_Tick:1575858735887159316> URL Shortened",
                color=discord.Color.green()
            )
            embed.add_field(
                name="<:Commands:1474404309839118531> Original URL",
                value=f"```{url}```",
                inline=False
            )
            embed.add_field(
                name="<:link:1575871980199092244> Shortened URL",
                value=f"```{result['short_url']}```",
                inline=False
            )
            embed.add_field(
                name="<:SC_Rankings:1463340738409533472> Compression",
                value=f"Reduced from **{len(url)}** to **{len(result['short_url'])}** characters",
                inline=False
            )
            await ctx.reply(embed=embed, mention_author=False)
        else:
            embed = discord.Embed(
                title="<:crossout:1575858163004088370> Failed to Shorten URL",
                description=f"Error: {result['error']}",
                color=discord.Color.red()
            )
            await ctx.reply(embed=embed, mention_author=False)
    
    async def cog_unload(self):
        """Clean up aiohttp session when cog is unloaded"""
        await self.aiohttp_session.close()


async def setup(bot):
    """Load the URLShortner cog"""
    await bot.add_cog(URLShortner(bot))
