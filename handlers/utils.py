import time
from functools import wraps
from collections import defaultdict
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from database import get_session
from models.user import User
from sqlalchemy import select
from config import RATE_LIMIT_PER_MIN, logger

class TokenBucketLimiter:
    """In-memory rate limiter using the Token Bucket algorithm."""
    def __init__(self, rate_per_min: int):
        self.rate_per_min = rate_per_min
        self.capacity = rate_per_min
        # Maps user_id -> (tokens, last_refill_time)
        self.buckets = defaultdict(lambda: (float(rate_per_min), time.time()))

    def is_allowed(self, user_id: int) -> bool:
        now = time.time()
        tokens, last_refill = self.buckets[user_id]
        
        # Calculate refill
        elapsed = now - last_refill
        refill_rate = self.rate_per_min / 60.0  # tokens per second
        new_tokens = tokens + elapsed * refill_rate
        if new_tokens > self.capacity:
            new_tokens = self.capacity
            
        if new_tokens >= 1.0:
            self.buckets[user_id] = (new_tokens - 1.0, now)
            return True
        else:
            self.buckets[user_id] = (new_tokens, now)
            return False

# Initialize the global rate limiter
limiter = TokenBucketLimiter(RATE_LIMIT_PER_MIN)

def authenticated_handler(func):
    """
    Decorator for handlers to check rate limits, register/retrieve the User object from the DB,
    and manage DB sessions automatically. Passes db_user and db_session to the handler.
    """
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
        if not update.effective_user:
            return
            
        user_id = update.effective_user.id
        username = update.effective_user.username

        # 1. Rate Limiting Check
        if not limiter.is_allowed(user_id):
            logger.warning(f"Rate limit hit for user {user_id}")
            if update.message:
                await update.message.reply_text("⚠️ Rate limit exceeded. Please wait a moment before sending more requests.")
            elif update.callback_query:
                await update.callback_query.answer("⚠️ Rate limit exceeded. Please wait.", show_alert=True)
            return

        # 2. Db Session & Registration
        async with get_session() as db_session:
            stmt = select(User).where(User.telegram_user_id == user_id)
            result = await db_session.execute(stmt)
            db_user = result.scalar_one_or_none()

            if not db_user:
                db_user = User(telegram_user_id=user_id, username=username)
                db_session.add(db_user)
                await db_session.commit()
                # Refresh user to load its DB state
                result = await db_session.execute(stmt)
                db_user = result.scalar_one_or_none()
                logger.info(f"Registered new user: {username} (ID: {user_id})")

            return await func(update, context, db_user, db_session, *args, **kwargs)
    return wrapper

def get_main_menu_keyboard():
    """Generates the standard main menu keyboard."""
    keyboard = [
        [
            InlineKeyboardButton("📝 Notes", callback_data="menu:notes:0"),
            InlineKeyboardButton("🔎 Search", callback_data="menu:search")
        ],
        [
            InlineKeyboardButton("📂 Files", callback_data="menu:files:0"),
            InlineKeyboardButton("📊 Stats", callback_data="menu:stats")
        ],
        [
            InlineKeyboardButton("⚙ Settings", callback_data="menu:settings")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

def get_back_to_menu_keyboard():
    """Keyboard containing just the Back to Menu button."""
    keyboard = [[InlineKeyboardButton("🔙 Back to Menu", callback_data="menu:main")]]
    return InlineKeyboardMarkup(keyboard)
