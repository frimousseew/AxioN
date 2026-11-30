import json
import logging
from quart import Quart, request
import aiohttp
import aiosqlite
import datetime
import pytz

# Configure logging to output to the console
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger("AxioN-Webhook")

app = Quart(__name__)

# Note: Keep your token secure; consider using environment variables in production.
BOT_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJfdCI6IjgzNzUyNDMxNzY4MzM3NjEyOCIsImlkIjoiODA1ODEzNDg3NzIxODAzNzc2IiwiaWF0IjoxNzc3NTE4MTU3fQ.SHT7MOjORs1_YoXzlgLOi3Ea5rUAeB_pA4qkWkOfIJM"

@app.before_serving
async def setup_database():
    try:
        async with aiosqlite.connect("votes.db") as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS votes (
                    user_id TEXT PRIMARY KEY,
                    total_votes INTEGER NOT NULL DEFAULT 0,
                    streak INTEGER NOT NULL DEFAULT 0,
                    last_vote_time TEXT
                )
            """)
            await db.commit()
        logger.info("Database initialized successfully.")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")

@app.route('/')
async def index():
    return {'webhook': 'axion'}

async def get_user_avatar(user_id):
    url = f"https://discord.com/api/v10/users/{user_id}"
    headers = {"Authorization": f"Bot {BOT_TOKEN}"}

    async with aiohttp.ClientSession() as session:
        async with session.get(url, headers=headers) as response:
            if response.status == 200:
                user_data = await response.json()
                avatar = user_data.get("avatar")
                if avatar:
                    return f"https://cdn.discordapp.com/avatars/{user_id}/{avatar}.png"
                else:
                    default_avatar_id = int(user_id) % 5
                    return f"https://cdn.discordapp.com/embed/avatars/{default_avatar_id}.png"
            else:
                logger.warning(f"Could not fetch avatar for user {user_id}. Status: {response.status}")
                return None

@app.route('/topgg/', methods=['POST'])
async def topgg():
    authorization = request.headers.get('Authorization')
    webhook_url = 'https://discord.com/api/webhooks/1507187906245038180/80X68fqoC3d9IXE103eL1VB-2AUw6Uy107kNHTeVg3JsOVTU_VflWyOSLYJ8DASl4YDF'

    # Log incoming request
    logger.info(f"Incoming request from Top.gg: {request.remote_addr}")

    if authorization != 'YOUR-TOPGG-AUTHORIZATION':
        logger.warning(f"Unauthorized access attempt from {request.remote_addr}")
        return {'error': '401 Unauthorized'}, 401

    try:
        data = json.loads(await request.data)
        user_id = data['user']
        logger.info(f"Processing vote for User ID: {user_id}")

        avatar_url = await get_user_avatar(user_id)
        if not avatar_url:
            logger.error(f"Failed to fetch avatar for {user_id}")
            return {'error': 'Failed to fetch avatar'}, 500

        current_time = datetime.datetime.now()

        async with aiosqlite.connect("votes.db") as db:
            cursor = await db.execute(
                "SELECT total_votes, streak, last_vote_time FROM votes WHERE user_id = ?",
                (user_id,)
            )
            user_data = await cursor.fetchone()
            await cursor.close()

            if user_data:
                total_votes, streak, last_vote_time = user_data
                last_vote_time = datetime.datetime.fromisoformat(last_vote_time)
                time_difference = (current_time - last_vote_time).total_seconds()

                if time_difference <= 43200:  
                    streak += 1
                else:
                    streak = 1
            else:
                total_votes = 0
                streak = 1

            total_votes += 1
            await db.execute(
                """
                INSERT INTO votes (user_id, total_votes, streak, last_vote_time)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    total_votes = excluded.total_votes,
                    streak = excluded.streak,
                    last_vote_time = excluded.last_vote_time
                """,
                (user_id, total_votes, streak, current_time.isoformat())
            )
            await db.commit()

        timestamp = (current_time + datetime.timedelta(hours=12)).timestamp()
        india_tz = pytz.timezone('Asia/Kolkata')
        footer_time_utc = current_time.replace(tzinfo=pytz.utc)
        footer_time_india = footer_time_utc.astimezone(india_tz)
        footer_time = footer_time_india.strftime('%d/%m/%Y %I:%M %p')

        webhook_data = {
            "username": "AxioN",
            "content": f"<@{user_id}> voted for <@1576153981326069783>!",
            "embeds": [
                {
                    "description": "**[Voted AxioN](https://top.gg/bot/1576153981326069783)**\n💖 Thank you for voting for AxioN on Top.gg, your support means everything to us!\n",
                    "fields": [
                        {"name": "<:MekoTimer:1471896011638308944> Time left to vote again:", "value": f"<t:{int(timestamp)}:R>\n‎ \n", "inline": True},
                        {"name": "<:B2R_Arrow:1575879470701617186> Total votes:", "value": f"{total_votes}", "inline": True},
                        {"name": "<:B2R_Arrow:1575879470701617186> Current Streak:", "value": f"{streak}", "inline": True},
                    ],
                    "footer": {
                        "text": f"Voter ID: {user_id} | AxioN Development | {footer_time}",
                        "icon_url": "https://cdn.discordapp.com/avatars/1530907230092787735/f1bc0c3b82c082bc5175f625aca67f4c.png?size=1024"
                    },
                    "thumbnail": {"url": avatar_url},
                    "color": 0xEDE4DF
                }
            ]
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(webhook_url, json=webhook_data) as resp:
                if resp.status == 204:
                    logger.info(f"Successfully sent webhook for {user_id}")
                else:
                    logger.error(f"Webhook delivery failed for {user_id}. Status: {resp.status}")

        return {"message": "Vote registered successfully!"}

    except Exception as e:
        logger.exception(f"Unexpected error processing Top.gg vote: {e}")
        return {'error': 'Internal Server Error'}, 500