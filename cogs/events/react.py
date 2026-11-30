import discord
from discord.ext import commands
import asyncio

class React(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # Define the single emoji to use for all reactions
        self.target_emoji = "<:MekoOwner:1575881536572629092>"

    @commands.Cog.listener()
    async def on_message(self, message):
        # Ignore bot's own messages or other bots
        if message.author.bot:
            return

        # Ensure bot.owner_ids exists and is iterable
        if not self.bot.owner_ids:
            return

        # Check if any owner is mentioned in the message
        is_owner_mentioned = any(f"<@{owner}>" in message.content or f"<@!{owner}>" in message.content for owner in self.bot.owner_ids)

        if is_owner_mentioned:
            try:
                # Add the specific emoji reaction
                await message.add_reaction(self.target_emoji)
            
            except discord.errors.Forbidden:
                print(f"Permission Error: Cannot react in {message.channel.name}")
            except discord.errors.HTTPException as e:
                if e.code == 10014:
                    print(f"Emoji Error: The bot still cannot see the emoji {self.target_emoji}. Ensure the bot is in the server where this emoji was created.")
                else:
                    print(f"HTTP Error: {e}")
            except Exception as e:
                print(f"Unexpected Error: {e}")

# This Cog reacts with your specific thumbnail emoji whenever an owner is mentioned.