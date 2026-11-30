from __future__ import annotations
from core import axion
from colorama import Fore, Style, init

#----------Commands---------#
from .commands.help import Help
from .commands.stickymessage import StickyMessage
from .commands.genimage import ImageGen
from .commands.encryption import encryption
from .commands.actions import Actions
from .commands.Embed import Embed
from .commands.music import Music
from .commands.pfps import ProfilePictures
from .commands.counting import Counting
from .commands.ai import AI
from .commands.leave import Leaver
from .commands.lund import Lund
from .commands.youtube import Youtube
from .commands.urlshortner import URLShortner
from .commands.booster import Booster
from .commands.server import Svinfo
from .commands.serversettings import ServerSettings
from .commands.vanityguard import VanityGuard
from .commands.autopfp import AutoPFP
from .commands.customaxion import CustomAxion
from .commands.verification import Verification
from .commands.economy import Economy
from .commands.general import General
from .commands.recorder import Recorder
from .commands.automod import Automod
from .commands.welcome import Welcomer
from .commands.fun import Fun
from .commands.extra import Extra
from .commands.owner import Owner
from .commands.voice import Voice
from .commands.afk import afk
from .commands.bhai import Brotherhood
from .commands.ignore import Ignore
from .commands.Media import Media
from .commands.Invc import Invcrole
from .commands.giveaway import Giveaway

from .commands.steal import Steal
from .commands.ship import Ship
from .commands.timer import Timer
from .commands.blacklist import Blacklist
from .commands.block import Block
from .commands.nightmode import Nightmode
from .commands.AdminTools import AdminTools
from .commands.j2c import TempVoice
from .commands.owner import Badges
from .commands.map import Map
from .commands.maintenance import Maintenance
from .commands.autoresponder import AutoResponder
from .commands.customrole import Customrole
from .commands.autorole import AutoRole
from .commands.leveling import Level
from .commands.backup import Backup
from .commands.ticket import TicketSystem
from .commands.logging import Logging
from .commands.translate import TranslateCog
from .commands.jail import Jail
from .commands.antinuke import Antinuke
from .commands.extraown import Extraowner
from .commands.anti_wl import Whitelist
from .commands.anti_unwl import Unwhitelist
from .commands.autoreact import AutoReaction
from .commands.tagrole import TagRole
from .commands.stats import Stats
from .commands.emergency import Emergency
from .commands.notify import NotifCommands
from .commands.status import Status
from .commands.np import NoPrefix
from .commands.filters import FilterCog
from .commands.owner2 import Global
from .commands.qr import QR
from .commands.vanityroles import VanityRoles
from .commands.reactionrole import ReactionRoles
from .commands.InviteTracker import Tracking
from .commands.messages import Messages
from .commands.fastgreet import FastGreet

#____________ Events _____________
from .events.autoblacklist import AutoBlacklist
from .events.Errors import Errors
from .events.on_guild import Guild
from .events.autorole import Autorole2
from .events.auto import Autorole
from .events.greet2 import greet
from .events.mention import Mention
from .events.react import React
from .events.leave2 import leave
from .events.autoreact import AutoReactListener

########-------HELP-------########
from .axion.antinuke import _antinuke
from .axion.extra import _extra
from .axion.general import _general
from .axion.owner import _owner
from .axion.automod import _automod
from .axion.moderation import _moderation
from .axion.music import _music
from .axion.customrole import _customrole
from .axion.reactionrole import _reactionn
from .axion.boost import _boost
from .axion.verification import _verification
from .axion.fun import _fun
from .axion.games import _games
from .axion.ignore import _ignore
from .axion.server import _server
from .axion.voice import _voice
from .axion.welcome import _welcome
from .axion.giveaway import _giveaway
from .axion.ticket import _ticket
from .axion.logging import Loggingdrop
from .axion.metrics import _metrics
from .axion.economy import _economy
from .axion.voicemaster import _voicemaster
from .axion.inviteTracker import _inviteTracker

#########ANTINUKE#########
from .antinuke.anti_member_update import AntiMemberUpdate
from .antinuke.antiban import AntiBan
from .antinuke.antibotadd import AntiBotAdd
from .antinuke.antichcr import AntiChannelCreate
from .antinuke.antichdl import AntiChannelDelete
from .antinuke.antichup import AntiChannelUpdate
from .antinuke.antieveryone import AntiEveryone
from .antinuke.antiguild import AntiGuildUpdate
from .antinuke.antiIntegration import AntiIntegration
from .antinuke.antikick import AntiKick
from .antinuke.antiprune import AntiPrune
from .antinuke.antirlcr import AntiRoleCreate
from .antinuke.antirldl import AntiRoleDelete
from .antinuke.antirlup import AntiRoleUpdate
from .antinuke.antiwebhook import AntiWebhookUpdate
from .antinuke.antiwebhookcr import AntiWebhookCreate
from .antinuke.antiwebhookdl import AntiWebhookDelete

#Extra Optional Events
from .antinuke.extra.antiemocr import AntiEmojiCreate
from .antinuke.extra.antiemodl import AntiEmojiDelete
from .antinuke.extra.antiemoup import AntiEmojiUpdate
from .antinuke.extra.antisticker import AntiSticker
from .antinuke.extra.antiunban import AntiUnban

############ AUTOMOD ############
from .automod.antispam import AntiSpam
from .automod.anticaps import AntiCaps
from .automod.antilink import AntiLink
from .automod.anti_invites import AntiInvite
from .automod.anti_mass_mention import AntiMassMention
from .automod.anti_emoji_spam import AntiEmojiSpam

from .moderation.ban import Ban
from .moderation.unban import Unban
from .moderation.timeout import Mute
from .moderation.unmute import Unmute
from .moderation.lock import Lock
from .moderation.unlock import Unlock
from .moderation.hide import Hide
from .moderation.unhide import Unhide
from .moderation.kick import Kick
from .moderation.warn import Warn
from .moderation.role import Role
from .moderation.message import Message
from .moderation.moderation import Moderation
from .moderation.topcheck import TopCheck
from .moderation.snipe import Snipe



async def setup(bot: axion):
    cogs_to_load = [
        Help, General, Moderation, Automod, Welcomer, Fun, Extra,
        Voice, Owner, Customrole, afk, Media, Ignore, TicketSystem, Logging,
        Invcrole, Steal, Ship, Timer, Blacklist, Block, Nightmode, Badges, Antinuke,
        Whitelist, Unwhitelist, Extraowner, Map, AutoBlacklist,
        Guild, Errors, Autorole2, Autorole, greet, AutoResponder, Mention, AutoRole,
        React, AntiMemberUpdate, AntiBan, AntiBotAdd, AntiChannelCreate, AntiChannelDelete,
        AntiChannelUpdate, AntiEveryone, AntiGuildUpdate, AntiIntegration, AntiKick,
        AntiPrune, AntiRoleCreate, AntiRoleDelete, AntiRoleUpdate, AntiWebhookUpdate,
        AntiWebhookCreate, AntiWebhookDelete, AntiSpam, AntiCaps, AntiLink, AntiInvite,
        AntiMassMention, Verification, Stats, Emergency, Status, NoPrefix, FilterCog,
        AutoReaction, AutoReactListener, Ban, Unban, Mute, Unmute, Lock, Unlock, Hide,
        Unhide, Kick, Warn, Role, Message, Moderation, TopCheck, Snipe, Global, QR,
        VanityRoles, ReactionRoles, Messages, TranslateCog, FastGreet, Jail, Tracking,
    ]

    # 1. Main Commands
    await bot.add_cog(Help(bot))
    await bot.add_cog(ImageGen(bot))
    await bot.add_cog(ReactionRoles(bot))
    await bot.add_cog(Music(bot))
    await bot.add_cog(StickyMessage(bot))
    await bot.add_cog(TagRole(bot))
    await bot.add_cog(Booster(bot))
    await bot.add_cog(General(bot))
    await bot.add_cog(Svinfo(bot))
    await bot.add_cog(CustomAxion(bot))
    await bot.add_cog(VanityGuard(bot))
    await bot.add_cog(Automod(bot))
    await bot.add_cog(Counting(bot))
    await bot.add_cog(AutoPFP(bot))
    await bot.add_cog(Verification(bot))
    await bot.add_cog(Leaver(bot))
    await bot.add_cog(Brotherhood(bot))
    await bot.add_cog(Welcomer(bot))
    await bot.add_cog(Fun(bot))
    await bot.add_cog(Extra(bot))
    await bot.add_cog(Actions(bot))
    await bot.add_cog(ServerSettings(bot))
    await bot.add_cog(Voice(bot))
    await bot.add_cog(Owner(bot))
    await bot.add_cog(AdminTools(bot))
    await bot.add_cog(Level(bot))
    await bot.add_cog(TempVoice(bot))
    await bot.add_cog(Customrole(bot))
    await bot.add_cog(afk(bot))
    await bot.add_cog(Economy(bot))
    await bot.add_cog(Media(bot))
    await bot.add_cog(Ignore(bot))
    await bot.add_cog(Invcrole(bot))
    await bot.add_cog(Giveaway(bot))
    await bot.add_cog(Steal(bot))

    await bot.add_cog(Ship(bot))
    await bot.add_cog(Timer(bot))
    await bot.add_cog(Blacklist(bot))
    await bot.add_cog(Block(bot))
    await bot.add_cog(Nightmode(bot))
    await bot.add_cog(Badges(bot))
    await bot.add_cog(Lund(bot))
    await bot.add_cog(Antinuke(bot))
    await bot.add_cog(Maintenance(bot))
    await bot.add_cog(Whitelist(bot))
    await bot.add_cog(Unwhitelist(bot))
    await bot.add_cog(Extraowner(bot))
    await bot.add_cog(Stats(bot))
    await bot.add_cog(Emergency(bot))
    await bot.add_cog(URLShortner(bot))
    await bot.add_cog(Status(bot))
    await bot.add_cog(NoPrefix(bot))
    await bot.add_cog(FilterCog(bot))
    await bot.add_cog(Global(bot))
    await bot.add_cog(Map(bot))
    await bot.add_cog(TicketSystem(bot))
    await bot.add_cog(Logging(bot))
    await bot.add_cog(QR(bot))
    await bot.add_cog(leave(bot))
    await bot.add_cog(VanityRoles(bot))
    await bot.add_cog(Embed(bot))
    await bot.add_cog(Messages(bot))
    await bot.add_cog(TranslateCog(bot))
    await bot.add_cog(FastGreet(bot))
    await bot.add_cog(Jail(bot))
    await bot.add_cog(Tracking(bot))
    await bot.add_cog(ProfilePictures(bot))
    await bot.add_cog(Backup(bot))
    await bot.add_cog(AI(bot))
    await bot.add_cog(Recorder(bot))

    # 2. axion Helper Cogs
    await bot.add_cog(_owner(bot))
    await bot.add_cog(_antinuke(bot))
    await bot.add_cog(_extra(bot))
    await bot.add_cog(_general(bot))
    await bot.add_cog(_automod(bot))
    await bot.add_cog(_voicemaster(bot))
    await bot.add_cog(_moderation(bot))
    await bot.add_cog(_music(bot))
    await bot.add_cog(_customrole(bot))
    await bot.add_cog(_reactionn(bot))
    await bot.add_cog(_boost(bot))
    await bot.add_cog(_verification(bot))
    await bot.add_cog(_fun(bot))
    await bot.add_cog(_games(bot))
    await bot.add_cog(_ignore(bot))
    await bot.add_cog(_server(bot))
    await bot.add_cog(_voice(bot))
    await bot.add_cog(_welcome(bot))
    await bot.add_cog(_giveaway(bot))
    await bot.add_cog(_ticket(bot))
    await bot.add_cog(Loggingdrop(bot))
    await bot.add_cog(_economy(bot))
    await bot.add_cog(_metrics(bot))
    await bot.add_cog(_inviteTracker(bot))

    # 3. Events
    await bot.add_cog(AutoBlacklist(bot))
    await bot.add_cog(Guild(bot))
    await bot.add_cog(Errors(bot))
    await bot.add_cog(Autorole2(bot))
    await bot.add_cog(Autorole(bot))
    await bot.add_cog(greet(bot))
    await bot.add_cog(AutoResponder(bot))
    await bot.add_cog(Mention(bot))
    await bot.add_cog(AutoRole(bot))
    await bot.add_cog(React(bot))
    await bot.add_cog(AutoReaction(bot))
    await bot.add_cog(AutoReactListener(bot))
    await bot.add_cog(NotifCommands(bot))

    # 4. Antinuke Sub-Events
    await bot.add_cog(AntiUnban(bot))
    await bot.add_cog(AntiSticker(bot))
    await bot.add_cog(AntiEmojiUpdate(bot))
    await bot.add_cog(AntiEmojiDelete(bot))
    await bot.add_cog(AntiEmojiCreate(bot))
    await bot.add_cog(AntiWebhookDelete(bot))
    await bot.add_cog(AntiWebhookCreate(bot))
    await bot.add_cog(AntiWebhookUpdate(bot))
    await bot.add_cog(AntiRoleUpdate(bot))
    await bot.add_cog(AntiRoleDelete(bot))
    await bot.add_cog(AntiRoleCreate(bot))
    await bot.add_cog(AntiPrune(bot))
    await bot.add_cog(AntiKick(bot))
    await bot.add_cog(AntiIntegration(bot))
    await bot.add_cog(AntiGuildUpdate(bot))
    await bot.add_cog(AntiEveryone(bot))
    await bot.add_cog(AntiChannelUpdate(bot))
    await bot.add_cog(AntiChannelDelete(bot))
    await bot.add_cog(AntiChannelCreate(bot))
    await bot.add_cog(AntiBotAdd(bot))
    await bot.add_cog(AntiBan(bot))
    await bot.add_cog(AntiMemberUpdate(bot))

    # 5. Automod Sub-Events
    await bot.add_cog(AntiSpam(bot))
    await bot.add_cog(AntiCaps(bot))
    await bot.add_cog(AntiInvite(bot))
    await bot.add_cog(AntiLink(bot))
    await bot.add_cog(AntiMassMention(bot))
    await bot.add_cog(AntiEmojiSpam(bot))

    # 6. Moderation Sub-Commands
    await bot.add_cog(Ban(bot))
    await bot.add_cog(Unban(bot))
    await bot.add_cog(Mute(bot))
    await bot.add_cog(Unmute(bot))
    await bot.add_cog(Lock(bot))
    await bot.add_cog(Unlock(bot))
    await bot.add_cog(Hide(bot))
    await bot.add_cog(Unhide(bot))
    await bot.add_cog(Kick(bot))
    await bot.add_cog(Warn(bot))
    await bot.add_cog(Role(bot))
    await bot.add_cog(Message(bot))
    await bot.add_cog(Moderation(bot))
    await bot.add_cog(TopCheck(bot))
    await bot.add_cog(Snipe(bot))

    for cog in cogs_to_load:
        print(Fore.YELLOW + Style.BRIGHT + f"Loaded cog: {cog.__name__}")
    print(Fore.YELLOW + Style.BRIGHT + "All AxioN Cogs loaded successfully.")