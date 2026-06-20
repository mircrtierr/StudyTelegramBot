from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from models.user import User
from models.note import Note
from models.tag import Tag, note_tags
from handlers.utils import authenticated_handler, get_main_menu_keyboard, get_back_to_menu_keyboard
from datetime import datetime

# Notes per page
NOTES_PER_PAGE = 5

@authenticated_handler
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db_user: User, db_session: AsyncSession):
    """Handler for /start command. Welcomes user and shows main menu."""
    welcome_text = (
        f"🔒 *Telegram Personal Vault* 🔒\n\n"
        "Save and organize your text, files, media, and links securely. "
        "Anything you send or forward here is saved to your private database storage.\n\n"
        "✨ *Features:*\n"
        "• Auto-save text, links, photos, videos, voice messages, documents, stickers\n"
        "• Automatic hashtag categorization\n"
        "• Global keyword search\n"
        "• JSON backup exports\n\n"
        "Send any item to save it instantly. Use the control menu below to manage your vault:"
    )
    await update.message.reply_text(
        welcome_text,
        reply_markup=get_main_menu_keyboard(),
        parse_mode="Markdown"
    )

@authenticated_handler
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db_user: User, db_session: AsyncSession):
    """Handler for /help command. Lists all available commands."""
    help_text = (
        "📊 <b>Telegram Vault Help & Commands</b> 🔑\n\n"
        "<b>Core Commands:</b>\n"
        "• /start - Show welcome message and main menu\n"
        "• /menu - Open the interactive dashboard\n"
        "• /settings - Open settings and exports\n"
        "• /help - Show this help information\n"
        "• /notes - List your saved notes (supports pagination)\n"
        "• /search <code>&lt;keyword&gt;</code> - Search inside saved texts and captions\n"
        "• /view <code>&lt;id&gt;</code> - Retrieve/view a specific saved note\n"
        "• /delete <code>&lt;id&gt;</code> - Delete a note from your vault\n"
        "• /stats - View vault usage statistics\n\n"
        "<b>Tagging & Categorization:</b>\n"
        "• /tag <code>&lt;id&gt; &lt;tag_name&gt;</code> - Attach a tag to a note\n"
        "• /untag <code>&lt;id&gt; &lt;tag_name&gt;</code> - Remove a tag from a note\n"
        "• /tags - List all your tags and note counts\n"
        "• /notes <code>&lt;tag_name&gt;</code> - View notes filtered by tag\n\n"
        "💡 <i>Tip: You can click the command links in the notes list (e.g. /view_12) to view notes directly!</i>"
    )
    await update.message.reply_text(help_text, parse_mode="HTML")

from config import ADMIN_USER_ID

@authenticated_handler
async def menu_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db_user: User, db_session: AsyncSession):
    """Handler for /menu command. Shows main menu."""
    welcome_text = (
        "🔒 *Vault Control Panel* 🔒\n\n"
        "Use the dashboard below to navigate your notes, search items, view storage statistics, or export data."
    )
    await update.message.reply_text(
        welcome_text,
        reply_markup=get_main_menu_keyboard(),
        parse_mode="Markdown"
    )

@authenticated_handler
async def settings_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db_user: User, db_session: AsyncSession):
    """Handler for /settings command. Shows settings menu."""
    settings_text = (
        "⚙️ *Vault Settings & Exports*\n\n"
        "Manage your storage vault parameters, export your notes as JSON, "
        "or manage database backups (Admin only) using the controls below:"
    )
    
    keyboard = [
        [InlineKeyboardButton("📤 Export Notes to JSON", callback_data="settings:export")]
    ]
    
    # Show backup button for admin
    if ADMIN_USER_ID and db_user.telegram_user_id == ADMIN_USER_ID:
        keyboard.append([InlineKeyboardButton("💾 Backup Database (SQLite)", callback_data="settings:backup")])
        
    keyboard.append([InlineKeyboardButton("🔙 Main Menu", callback_data="menu:main")])
    
    await update.message.reply_text(
        settings_text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

@authenticated_handler
async def notes_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db_user: User, db_session: AsyncSession):
    """Handler for /notes command. Shows paginated list of notes (optionally filtered by tag)."""
    tag_filter = context.args[0] if context.args else None
    
    # Construct base query
    stmt = select(Note).where(Note.user_id == db_user.id)
    
    if tag_filter:
        # Filter notes by tag name
        stmt = stmt.join(Note.tags).where(Tag.name == tag_filter.lower())
        title_text = f"📝 *Saved Notes (Tag: #{tag_filter})*:\n\n"
    else:
        title_text = "📝 *Your Saved Notes*:\n\n"
        
    stmt = stmt.order_by(Note.created_at.desc())
    
    # Execute query
    result = await db_session.execute(stmt)
    notes = result.scalars().all()
    
    if not notes:
        filter_msg = f" with tag `#{tag_filter}`" if tag_filter else ""
        await update.message.reply_text(f"Your vault is empty{filter_msg}! Send me some messages to get started.")
        return

    # Calculate pagination
    total_notes = len(notes)
    page = 0
    start_idx = page * NOTES_PER_PAGE
    end_idx = start_idx + NOTES_PER_PAGE
    page_notes = notes[start_idx:end_idx]
    
    response_text = title_text
    for note in page_notes:
        note_type_emoji = {
            "text": "📝 Text",
            "link": "🔗 Link",
            "photo": "🖼 Photo",
            "video": "🎥 Video",
            "document": "📎 File",
            "audio": "🎵 Audio",
            "voice": "🎙 Voice",
            "sticker": "🎨 Sticker"
        }.get(note.type, "📦 Item")
        
        # Format preview content
        preview = ""
        if note.type in ("text", "link") and note.content:
            preview = note.content[:40] + ("..." if len(note.content) > 40 else "")
        elif note.caption:
            preview = note.caption[:40] + ("..." if len(note.caption) > 40 else "")
        elif note.file_name:
            preview = note.file_name
        else:
            preview = f"Saved {note.type}"

        # Clean preview to avoid markdown issues
        preview = preview.replace("*", "").replace("_", "").replace("[", "").replace("]", "")
        
        # Tags line
        tags_str = ""
        # Fetch tags for this note
        tags_list = [t.name for t in note.tags]
        if tags_list:
            tags_str = " " + " ".join([f"`#{t}`" for t in tags_list])

        response_text += f"• *ID {note.id}* | {note_type_emoji}: {preview}{tags_str}\n  └ /view\\_{note.id}  •  /delete\\_{note.id}\n\n"

    # Navigation buttons
    keyboard = []
    nav_row = []
    if total_notes > NOTES_PER_PAGE:
        nav_row.append(InlineKeyboardButton("➡️ Next", callback_data=f"notes:page:1:{tag_filter or ''}"))
    if nav_row:
        keyboard.append(nav_row)
    keyboard.append([InlineKeyboardButton("🔙 Main Menu", callback_data="menu:main")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(response_text, reply_markup=reply_markup, parse_mode="Markdown")

@authenticated_handler
async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db_user: User, db_session: AsyncSession):
    """Handler for /search <keyword> command."""
    if not context.args:
        await update.message.reply_text("Usage: `/search <keyword>` (e.g. `/search grocery`)", parse_mode="Markdown")
        return
        
    keyword = " ".join(context.args)
    # Search content or caption for matching keyword
    stmt = (
        select(Note)
        .where(Note.user_id == db_user.id)
        .where(
            or_(
                Note.content.ilike(f"%{keyword}%"),
                Note.caption.ilike(f"%{keyword}%"),
                Note.file_name.ilike(f"%{keyword}%")
            )
        )
        .order_by(Note.created_at.desc())
    )
    
    result = await db_session.execute(stmt)
    notes = result.scalars().all()
    
    if not notes:
        await update.message.reply_text(f"🔍 No items found matching `{keyword}`.", parse_mode="Markdown")
        return
        
    response = f"🔍 *Search Results for '{keyword}'* ({len(notes)} items):\n\n"
    for note in notes[:10]:  # Limit to top 10 search results to avoid text limit
        note_type_emoji = {
            "text": "📝", "link": "🔗", "photo": "🖼", "video": "🎥",
            "document": "📎", "audio": "🎵", "voice": "🎙", "sticker": "🎨"
        }.get(note.type, "📦")
        
        preview = ""
        if note.type in ("text", "link") and note.content:
            preview = note.content[:30] + ("..." if len(note.content) > 30 else "")
        elif note.caption:
            preview = note.caption[:30] + ("..." if len(note.caption) > 30 else "")
        else:
            preview = note.file_name or f"Saved {note.type}"

        response += f"• *ID {note.id}* {note_type_emoji}: {preview} (/view\\_{note.id})\n"
        
    if len(notes) > 10:
        response += f"\n_Showing top 10 of {len(notes)} results._"
        
    await update.message.reply_text(response, parse_mode="Markdown")

@authenticated_handler
async def view_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db_user: User, db_session: AsyncSession):
    """Handler for /view <id> command. Also handles clicked /view_12 format."""
    note_id = None
    args = context.args
    if args:
        try:
            note_id = int(args[0])
        except ValueError:
            pass
    else:
        text = update.message.text
        if text.startswith("/view_"):
            try:
                note_id = int(text.split("_")[1])
            except (IndexError, ValueError):
                pass
                
    if note_id is None:
        await update.message.reply_text("Usage: `/view <id>` (e.g. `/view 12`)", parse_mode="Markdown")
        return

    # Query note and verify ownership
    stmt = select(Note).where(Note.id == note_id, Note.user_id == db_user.id)
    result = await db_session.execute(stmt)
    note = result.scalar_one_or_none()
    
    if not note:
        await update.message.reply_text("❌ Note not found or you do not have permission to view it.")
        return

    # Retrieve and send note contents
    chat_id = update.effective_chat.id
    
    # Common caption format with tags
    tags_list = [t.name for t in note.tags]
    tags_str = "\n\n" + " ".join([f"#{t}" for t in tags_list]) if tags_list else ""
    caption_text = (note.caption or "") + tags_str
    
    try:
        if note.type in ("text", "link"):
            await context.bot.send_message(
                chat_id=chat_id,
                text=f"📝 *Note ID {note.id}* (Saved: {note.created_at.strftime('%Y-%m-%d %H:%M:%S')}){tags_str}\n\n{note.content}",
                parse_mode="Markdown"
            )
        elif note.type == "photo":
            await context.bot.send_photo(chat_id=chat_id, photo=note.file_id, caption=caption_text or f"Photo ID {note.id}")
        elif note.type == "video":
            await context.bot.send_video(chat_id=chat_id, video=note.file_id, caption=caption_text or f"Video ID {note.id}")
        elif note.type == "document":
            await context.bot.send_document(
                chat_id=chat_id,
                document=note.file_id,
                filename=note.file_name,
                caption=caption_text or f"Document ID {note.id} ({note.file_name})"
            )
        elif note.type == "audio":
            await context.bot.send_audio(
                chat_id=chat_id,
                audio=note.file_id,
                filename=note.file_name,
                caption=caption_text or f"Audio ID {note.id}"
            )
        elif note.type == "voice":
            await context.bot.send_voice(chat_id=chat_id, voice=note.file_id, caption=caption_text or f"Voice ID {note.id}")
        elif note.type == "sticker":
            await context.bot.send_message(chat_id=chat_id, text=f"🎨 Sticker ID {note.id}:")
            await context.bot.send_sticker(chat_id=chat_id, sticker=note.file_id)
        else:
            await update.message.reply_text("❌ Unknown note type.")
    except Exception as e:
        await update.message.reply_text(f"❌ Error retrieving file from Telegram: {str(e)}")

@authenticated_handler
async def delete_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db_user: User, db_session: AsyncSession):
    """Handler for /delete <id> command. Also handles clicked /delete_12 format."""
    note_id = None
    args = context.args
    if args:
        try:
            note_id = int(args[0])
        except ValueError:
            pass
    else:
        text = update.message.text
        if text.startswith("/delete_"):
            try:
                note_id = int(text.split("_")[1])
            except (IndexError, ValueError):
                pass
                
    if note_id is None:
        await update.message.reply_text("Usage: `/delete <id>` (e.g. `/delete 12`)", parse_mode="Markdown")
        return

    # Find note and verify ownership
    stmt = select(Note).where(Note.id == note_id, Note.user_id == db_user.id)
    result = await db_session.execute(stmt)
    note = result.scalar_one_or_none()
    
    if not note:
        await update.message.reply_text("❌ Note not found or you do not have permission to delete it.")
        return
        
    await db_session.delete(note)
    await db_session.commit()
    await update.message.reply_text(f"🗑️ Note ID `{note_id}` has been permanently deleted from your vault.", parse_mode="Markdown")

@authenticated_handler
async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db_user: User, db_session: AsyncSession):
    """Handler for /stats command. Shows vault analytics."""
    # Count notes by type for this user
    stmt = select(Note.type, func.count(Note.id)).where(Note.user_id == db_user.id).group_by(Note.type)
    result = await db_session.execute(stmt)
    type_counts = dict(result.all())
    
    # Calculate totals
    total_notes = sum(type_counts.values())
    photos_count = type_counts.get("photo", 0)
    files_count = type_counts.get("document", 0)
    
    # Storage count is number of notes that store file_id
    stmt_storage = select(func.count(Note.id)).where(Note.user_id == db_user.id, Note.file_id.isnot(None))
    result_storage = await db_session.execute(stmt_storage)
    storage_count = result_storage.scalar() or 0
    
    stats_text = (
        "📊 *Your Vault Statistics* 📈\n\n"
        f"• *Total Saved Items:* {total_notes}\n"
        f"• *Photos:* {photos_count}\n"
        f"• *Files & Documents:* {files_count}\n"
        f"• *Cloud Storage Count (Telegram file_ids):* {storage_count}\n\n"
        "*Breakdown by Type:*\n"
    )
    
    for type_name, count in type_counts.items():
        emoji = {"text": "📝", "link": "🔗", "photo": "🖼", "video": "🎥", "document": "📎", "audio": "🎵", "voice": "🎙", "sticker": "🎨"}.get(type_name, "📦")
        stats_text += f"- {emoji} {type_name.capitalize()}: {count}\n"
        
    await update.message.reply_text(stats_text, reply_markup=get_back_to_menu_keyboard(), parse_mode="Markdown")

@authenticated_handler
async def tag_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db_user: User, db_session: AsyncSession):
    """Handler for /tag <id> <tag_name>."""
    if len(context.args) < 2:
        await update.message.reply_text("Usage: `/tag <note_id> <tag_name>` (e.g. `/tag 12 work`)", parse_mode="Markdown")
        return
        
    try:
        note_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ Note ID must be an integer.")
        return
        
    tag_name = context.args[1].strip().lower().replace("#", "")
    
    # Verify note ownership
    stmt = select(Note).where(Note.id == note_id, Note.user_id == db_user.id)
    result = await db_session.execute(stmt)
    note = result.scalar_one_or_none()
    
    if not note:
        await update.message.reply_text("❌ Note not found or you do not have permission to modify it.")
        return
        
    # Get or create the Tag
    tag_stmt = select(Tag).where(Tag.user_id == db_user.id, Tag.name == tag_name)
    tag_result = await db_session.execute(tag_stmt)
    tag = tag_result.scalar_one_or_none()
    
    if not tag:
        tag = Tag(user_id=db_user.id, name=tag_name)
        db_session.add(tag)
        await db_session.flush() # ensure ID is set

    # Add tag to note if not already tagged
    if tag not in note.tags:
        note.tags.append(tag)
        await db_session.commit()
        await update.message.reply_text(f"✅ Tagged note ID `{note_id}` with `#{tag_name}`.", parse_mode="Markdown")
    else:
        await update.message.reply_text(f"ℹ️ Note ID `{note_id}` is already tagged with `#{tag_name}`.", parse_mode="Markdown")

@authenticated_handler
async def untag_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db_user: User, db_session: AsyncSession):
    """Handler for /untag <id> <tag_name>."""
    if len(context.args) < 2:
        await update.message.reply_text("Usage: `/untag <note_id> <tag_name>` (e.g. `/untag 12 work`)", parse_mode="Markdown")
        return
        
    try:
        note_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ Note ID must be an integer.")
        return
        
    tag_name = context.args[1].strip().lower().replace("#", "")
    
    # Verify note ownership
    stmt = select(Note).where(Note.id == note_id, Note.user_id == db_user.id)
    result = await db_session.execute(stmt)
    note = result.scalar_one_or_none()
    
    if not note:
        await update.message.reply_text("❌ Note not found or you do not have permission to modify it.")
        return
        
    # Find tag in note's tags
    tag_to_remove = None
    for tag in note.tags:
        if tag.name == tag_name:
            tag_to_remove = tag
            break
            
    if tag_to_remove:
        note.tags.remove(tag_to_remove)
        await db_session.commit()
        
        # Clean up tag if no longer associated with any notes
        notes_with_tag_stmt = select(func.count(note_tags.c.note_id)).where(note_tags.c.tag_id == tag_to_remove.id)
        result_notes = await db_session.execute(notes_with_tag_stmt)
        count = result_notes.scalar() or 0
        if count == 0:
            await db_session.delete(tag_to_remove)
            await db_session.commit()
            
        await update.message.reply_text(f"✅ Removed tag `#{tag_name}` from note ID `{note_id}`.", parse_mode="Markdown")
    else:
        await update.message.reply_text(f"❌ Tag `#{tag_name}` not found on note ID `{note_id}`.", parse_mode="Markdown")

@authenticated_handler
async def tags_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db_user: User, db_session: AsyncSession):
    """Handler for /tags command. Lists all user's tags and note counts."""
    # Select tag and count of linked notes
    stmt = (
        select(Tag.name, func.count(note_tags.c.note_id))
        .join(note_tags, Tag.id == note_tags.c.tag_id)
        .where(Tag.user_id == db_user.id)
        .group_by(Tag.name)
        .order_by(Tag.name)
    )
    result = await db_session.execute(stmt)
    tags_info = result.all()
    
    if not tags_info:
        await update.message.reply_text("🏷️ You haven't added any tags yet! Use `/tag <note_id> <tag_name>` to tag items.")
        return
        
    response = "🏷️ <b>Your Saved Tags</b>:\n\n"
    for name, count in tags_info:
        response += f"• <code>#{name}</code> - {count} notes (view: /notes {name})\n"
        
    await update.message.reply_text(response, parse_mode="HTML")
