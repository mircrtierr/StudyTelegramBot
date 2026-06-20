import sys
import traceback
from telegram import Update, BotCommand
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters
)
from config import TELEGRAM_BOT_TOKEN, ADMIN_USER_ID, logger
from database import init_db
from handlers import (
    start_command,
    help_command,
    notes_command,
    search_command,
    view_command,
    delete_command,
    stats_command,
    tag_command,
    untag_command,
    tags_command,
    menu_command,
    settings_command,
    handle_incoming_message,
    handle_callback_query
)

# 1. Verification checks on start
if not TELEGRAM_BOT_TOKEN:
    logger.critical("TELEGRAM_BOT_TOKEN is not configured in the environment variables.")
    print("Error: TELEGRAM_BOT_TOKEN is missing! Please configure it in your .env file.")
    sys.exit(1)

# 2. Async database table creation callback
async def post_init(application: Application) -> None:
    """Invoked asynchronously by python-telegram-bot during application startup."""
    logger.info("Initializing database...")
    await init_db()
    logger.info("Database tables verified/created successfully.")
    
    # Set public commands dropdown helper menu in Telegram client
    commands = [
        BotCommand("start", "Welcome message & main menu"),
        BotCommand("menu", "Open the interactive dashboard"),
        BotCommand("notes", "View paginated list of saved notes"),
        BotCommand("tags", "List your tags & categories"),
        BotCommand("search", "Search text notes & captions"),
        BotCommand("stats", "Show storage and notes statistics"),
        BotCommand("settings", "Manage settings & export data"),
        BotCommand("help", "Help guide & command list")
    ]
    try:
        await application.bot.set_my_commands(commands)
        logger.info("Bot commands dropdown menu registered with Telegram API.")
    except Exception as e:
        logger.error(f"Failed to set Telegram commands dropdown: {e}")
        
    # Notify admin on startup if configured
    if ADMIN_USER_ID:
        try:
            await application.bot.send_message(
                chat_id=ADMIN_USER_ID,
                text="🔒 *Telegram Vault Bot* has started successfully and database is initialized.",
                parse_mode="Markdown"
            )
        except Exception as e:
            logger.warning(f"Startup notification could not be sent to admin (ID: {ADMIN_USER_ID}): {e}")

# 3. Custom Error Handler for Admin Logging
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Log the exception and notify the admin of any system failures."""
    logger.error("Exception occurred while handling an update:", exc_info=context.error)
    
    tb_list = traceback.format_exception(None, context.error, context.error.__traceback__)
    tb_string = "".join(tb_list)
    
    # Send traceback report to admin if configured
    if ADMIN_USER_ID:
        try:
            error_message = (
                f"⚠️ *An error occurred inside Telegram Vault Bot*\n\n"
                f"*Error Type:* `{type(context.error).__name__}`\n"
                f"*Error Message:* `{context.error}`\n\n"
                f"*Traceback:*\n```python\n{tb_string[:3000]}\n```"
            )
            await context.bot.send_message(
                chat_id=ADMIN_USER_ID,
                text=error_message,
                parse_mode="Markdown"
            )
        except Exception as e:
            logger.error(f"Failed to forward exception summary to admin ID {ADMIN_USER_ID}: {e}")

# 4. Bootstrap and build application
def main() -> None:
    """Starts the Telegram Vault Bot polling process."""
    logger.info("Starting Telegram Vault Bot...")
    
    application = (
        ApplicationBuilder()
        .token(TELEGRAM_BOT_TOKEN)
        .post_init(post_init)
        .build()
    )
    
    # Register command handlers
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("menu", menu_command))
    application.add_handler(CommandHandler("settings", settings_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("notes", notes_command))
    application.add_handler(CommandHandler("search", search_command))
    application.add_handler(CommandHandler("view", view_command))
    application.add_handler(CommandHandler("delete", delete_command))
    application.add_handler(CommandHandler("stats", stats_command))
    application.add_handler(CommandHandler("tag", tag_command))
    application.add_handler(CommandHandler("untag", untag_command))
    application.add_handler(CommandHandler("tags", tags_command))
    
    # Register regex message triggers for clickable commands in list view (e.g. /view_12, /delete_45)
    application.add_handler(MessageHandler(filters.Regex(r"^/view_(\d+)$"), view_command))
    application.add_handler(MessageHandler(filters.Regex(r"^/delete_(\d+)$"), delete_command))
    
    # Register inline button callback dispatcher
    application.add_handler(CallbackQueryHandler(handle_callback_query))
    
    # Register general message listener to catch text/files to save as vault notes
    # Exclude command strings and inline callbacks
    application.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, handle_incoming_message))
    
    # Register error handler middleware
    application.add_error_handler(error_handler)
    
    # Start bot polling
    logger.info("Bot configuration ready. Starting polling...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
