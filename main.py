# ── Install requirements FIRST (stdlib only - nothing else is imported before this) ──
import importlib
import importlib.metadata
import importlib.util
import os
import shutil
import subprocess
import sys


def _auto_install_enabled() -> bool:
    """AUTO_INSTALL=0 (environment variable or .env file) turns this off."""
    value = os.getenv("AUTO_INSTALL")
    if value is None:
        try:
            with open(".env", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("AUTO_INSTALL"):
                        value = line.partition("=")[2].strip().strip("\"'")
        except OSError:
            pass
    return value != "0"


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def _dist_version(name: str):
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _discord_py_too_old() -> bool:
    ver = _dist_version("discord.py")
    if ver is None:
        return True
    try:
        major, minor = (int(x) for x in ver.split(".")[:2])
        return (major, minor) < (2, 7)
    except ValueError:
        return False


def _pip_install(*specs: str) -> bool:
    print(f"[setup] Installing: {' '.join(specs)}", flush=True)
    result = subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", *specs])
    if result.returncode != 0:
        print(f"[setup] WARNING: could not install {' '.join(specs)}", flush=True)
    return result.returncode == 0


def ensure_requirements() -> None:
    if not _auto_install_enabled():
        return

    pending: list[str] = []

    if not _has_module("dotenv"):
        pending.append("python-dotenv")
    # DAVE (end-to-end encrypted voice) needs discord.py 2.7+
    if _discord_py_too_old():
        pending.append("discord.py[voice]>=2.7")
    if _dist_version("discord-ext-voice-recv") is None:
        pending.append("discord-ext-voice-recv>=0.5.2a179")
    if not _has_module("davey"):
        pending.append("davey>=0.2.0")
    if not _has_module("lameenc"):
        pending.append("lameenc")
    if not _has_module("numpy"):
        pending.append("numpy")

    if pending:
        _pip_install(*pending)

    # Installed from GitHub's zip download, so Git is not needed.
    # Third-party code: review it before use.
    if not _has_module("voice_recv_dave"):
        _pip_install("https://github.com/omarthailand2231/voice-recv-dave/archive/refs/heads/main.zip")

    importlib.invalidate_caches()


ensure_requirements()
# ───────────────────────────────────────────────────────────────────────────────

from dotenv import load_dotenv

load_dotenv()

import asyncio
import traceback
from datetime import datetime

import discord
from discord.ext import commands

from core import Context
from core.Cog import Cog
from core.axion import axion
from utils.Tools import *
from utils.config import *
from cogs.commands.owner import add_badge_async

import jishaku
import cogs

os.environ["JISHAKU_NO_DM_TRACEBACK"] = "False"
os.environ["JISHAKU_HIDE"] = "True"
os.environ["JISHAKU_NO_UNDERSCORE"] = "True"
os.environ["JISHAKU_FORCE_PAGINATOR"] = "True"

TOKEN = os.getenv("TOKEN")

client = axion()
tree = client.tree

@client.event
async def on_ready():
    await client.wait_until_ready()
    
    print("""
           \033[1;31m



           \033[0m
           """)
    print("Loaded & Online!")
    print(f"Logged in as: {client.user}")
    print(f"Connected to: {len(client.guilds)} guilds")
    print(f"Connected to: {len(client.users)} users")
    print(f"Loaded {len(list(client.commands))} prefix commands; use the owner-only .sync command to update slash commands.")

@client.event
async def on_command_completion(context: commands.Context) -> None:
    if context.author.id == 1297729779105009725:
        return

    # Award Member badge to the user
    try:
        await add_badge_async(context.author.id, "member")
    except Exception as e:
        print(f"Failed to award member badge: {e}")

    full_command_name = context.command.qualified_name
    split = full_command_name.split("\n")
    executed_command = str(split[0])
    webhook_url = "https://discord.com/api/webhooks/1507187906245038180/80X68fqoC3d9IXE103eL1VB-2AUw6Uy107kNHTeVg3JsOVTU_VflWyOSLYJ8DASl4YDF"
    if client.session is None:
        print("Command logging skipped: the bot HTTP session is not available.")
        return
    webhook = client.command_log_webhook
    if webhook is None:
        webhook = discord.Webhook.from_url(webhook_url, session=client.session)
        client.command_log_webhook = webhook

    if context.guild is not None:
        try:
            embed = discord.Embed(color=0x1A1818)
            avatar_url = context.author.avatar.url if context.author.avatar else context.author.default_avatar.url
            embed.set_author(
                name=f"Executed {executed_command} Command By : {context.author}",
                icon_url=avatar_url
            )
            embed.set_thumbnail(url=avatar_url)
            embed.add_field(name=" Command Name :",
                            value=f"{executed_command}",
                            inline=False)
            embed.add_field(
                name=" Command used by :",
                value=f"{context.author} | ID: [{context.author.id}](https://discord.com/users/{context.author.id})",
                inline=False)
            embed.add_field(
                name=" Command Executed In :",
                value=f"{context.guild.name} | ID: [{context.guild.id}](https://discord.com/guilds/{context.guild.id})",
                inline=False)
            embed.add_field(
                name=" Command Executed In Channel :",
                value=f"{context.channel.name} | ID: [{context.channel.id}](https://discord.com/channels/{context.guild.id}/{context.channel.id})",
                inline=False)

            embed.timestamp = discord.utils.utcnow()
            embed.set_footer(text="AxioN Development ❤️",
                             icon_url=client.user.display_avatar.url)
            await webhook.send(embed=embed)
        except discord.HTTPException as e:
            print(f"Command log webhook failed (HTTP {e.status}, code {e.code}): {e}")
        except Exception as e:
            print(f'Command failed: {e}')
            traceback.print_exc()
    else:
        try:
            embed1 = discord.Embed(color=0x1A1818)
            avatar_url = context.author.avatar.url if context.author.avatar else context.author.default_avatar.url
            embed1.set_author(
                name=f"Executed {executed_command} Command By : {context.author}",
                icon_url=avatar_url
            )
            embed1.set_thumbnail(url=avatar_url)
            embed1.add_field(name=" Command Name :",
                             value=f"{executed_command}",
                             inline=False)
            embed1.add_field(
                name=" Command used by :",
                value=f"{context.author} | ID: [{context.author.id}](https://discord.com/users/{context.author.id})",
                inline=False)
            embed1.set_footer(text=f"Powered by AxioN Development",
                              icon_url=client.user.display_avatar.url)
            await webhook.send(embed=embed1)
        except discord.HTTPException as e:
            print(f"Command log webhook failed (HTTP {e.status}, code {e.code}): {e}")
        except Exception as e:
            print(f'Command failed: {e}')
            traceback.print_exc()

async def main():
    async with client:
        os.system("cls" if os.name == "nt" else "clear")
        await client.load_extension("jishaku")
        retry_delay = 60
        while True:
            try:
                await client.start(TOKEN)
                return
            except discord.HTTPException as exc:
                if exc.status != 429:
                    raise

                headers = getattr(getattr(exc, "response", None), "headers", {})
                try:
                    retry_after = float(headers.get("Retry-After", 0))
                except (TypeError, ValueError):
                    retry_after = 0

                delay = max(retry_delay, retry_after)
                print(f"Discord login was rate limited; retrying in {delay:.0f} seconds.")
                await asyncio.sleep(delay)
                retry_delay = min(retry_delay * 2, 900)

if __name__ == "__main__":
    asyncio.run(main())