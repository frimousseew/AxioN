import discord


WHITELIST_PERMISSIONS = {
    "ban",
    "kick",
    "prune",
    "botadd",
    "serverup",
    "memup",
    "chcr",
    "chdl",
    "chup",
    "rlcr",
    "rlup",
    "rldl",
    "meneve",
    "mngweb",
    "mngstemo",
}


async def is_whitelisted(db, guild, executor, permission: str) -> bool:
    if permission not in WHITELIST_PERMISSIONS:
        raise ValueError(f"Unknown antinuke whitelist permission: {permission}")

    async with db.execute(
        f"SELECT {permission} FROM whitelisted_users WHERE guild_id = ? AND user_id = ?",
        (guild.id, executor.id),
    ) as cursor:
        user_whitelist = await cursor.fetchone()
    if user_whitelist and user_whitelist[0]:
        return True

    async with db.execute(
        "SELECT role_id FROM whitelisted_roles WHERE guild_id = ?", (guild.id,)
    ) as cursor:
        role_rows = await cursor.fetchall()
    if not role_rows:
        return False

    member = executor if isinstance(executor, discord.Member) else guild.get_member(executor.id)
    if member is None:
        try:
            member = await guild.fetch_member(executor.id)
        except discord.NotFound:
            return False

    whitelisted_role_ids = {row[0] for row in role_rows}
    return any(role.id in whitelisted_role_ids for role in member.roles)
