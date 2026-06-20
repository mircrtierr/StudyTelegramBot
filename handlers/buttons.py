import json
import io
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from models.user import User
from models.note import Note
from models.tag import Tag
from handlers.utils import authenticated_handler, get_main_menu_keyboard, get_back_to_menu_keyboard
from config import DATABASE_URL, ADMIN_USER_ID, logger

# Page size config
NOTES_PER_PAGE = 5

async def render_notes_page(db_session: AsyncSession, db_user: User, page: int, tag_filter: str = None):
    """Helper to query and format a page of notes with navigation buttons."""
    stmt = select(Note).where(Note.user_id == db_user.id)
    if tag_filter:
        stmt = stmt.join(Note.tags).where(Tag.name == tag_filter.lower())
        title_text = f"📝 *Saved Notes (Tag: #{tag_filter})* - Page {page + 1}:\n\n"
    else:
        title_text = f"📝 *Your Saved Notes* - Page {page + 1}:\n\n"
        
    stmt = stmt.order_by(Note.created_at.desc())
    result = await db_session.execute(stmt)
    notes = result.scalars().all()
    
    if not notes:
        filter_msg = f" with tag `#{tag_filter}`" if tag_filter else ""
        return (
            f"Your vault is empty{filter_msg}! Send me some messages to save notes.",
            InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Main Menu", callback_data="menu:main")]])
        )
        
    total_notes = len(notes)
    total_pages = (total_notes + NOTES_PER_PAGE - 1) // NOTES_PER_PAGE
    
    if page < 0:
        page = 0
    elif page >= total_pages:
        page = total_pages - 1
        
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
        
        preview = ""
        if note.type in ("text", "link") and note.content:
            preview = note.content[:40] + ("..." if len(note.content) > 40 else "")
        elif note.caption:
            preview = note.caption[:40] + ("..." if len(note.caption) > 40 else "")
        elif note.file_name:
            preview = note.file_name
        else:
            preview = f"Saved {note.type}"
            
        # Clean preview for markdown formatting safety
        preview = preview.replace("*", "").replace("_", "").replace("[", "").replace("]", "")
        
        # Tags formatting
        tags_list = [t.name for t in note.tags]
        tags_str = " " + " ".join([f"`#{t}`" for t in tags_list]) if tags_list else ""
        
        response_text += f"• *ID {note.id}* | {note_type_emoji}: {preview}{tags_str}\n  └ /view\\_{note.id}  •  /delete\\_{note.id}\n\n"
        
    keyboard = []
    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"notes:page:{page-1}:{tag_filter or ''}"))
    if page < total_pages - 1:
        nav_row.append(InlineKeyboardButton("➡️ Next", callback_data=f"notes:page:{page+1}:{tag_filter or ''}"))
    if nav_row:
        keyboard.append(nav_row)
        
    keyboard.append([InlineKeyboardButton("🔙 Main Menu", callback_data="menu:main")])
    return response_text, InlineKeyboardMarkup(keyboard)

async def render_files_page(db_session: AsyncSession, db_user: User, page: int):
    """Helper to query and format a page of media files with navigation buttons."""
    stmt = (
        select(Note)
        .where(Note.user_id == db_user.id)
        .where(Note.type.notin_(["text", "link"]))
        .order_by(Note.created_at.desc())
    )
    result = await db_session.execute(stmt)
    notes = result.scalars().all()
    
    title_text = f"📂 *Saved Files & Media* - Page {page + 1}:\n\n"
    
    if not notes:
        return (
            "You have no saved media or files in your vault!",
            InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Main Menu", callback_data="menu:main")]])
        )
        
    total_notes = len(notes)
    total_pages = (total_notes + NOTES_PER_PAGE - 1) // NOTES_PER_PAGE
    
    if page < 0:
        page = 0
    elif page >= total_pages:
        page = total_pages - 1
        
    start_idx = page * NOTES_PER_PAGE
    end_idx = start_idx + NOTES_PER_PAGE
    page_notes = notes[start_idx:end_idx]
    
    response_text = title_text
    for note in page_notes:
        note_type_emoji = {
            "photo": "🖼 Photo",
            "video": "🎥 Video",
            "document": "📎 File",
            "audio": "🎵 Audio",
            "voice": "🎙 Voice",
            "sticker": "🎨 Sticker"
        }.get(note.type, "📦 Item")
        
        preview = note.file_name or note.caption or f"Saved {note.type}"
        preview = preview[:40] + ("..." if len(preview) > 40 else "")
        preview = preview.replace("*", "").replace("_", "").replace("[", "").replace("]", "")
        
        tags_list = [t.name for t in note.tags]
        tags_str = " " + " ".join([f"`#{t}`" for t in tags_list]) if tags_list else ""
        
        response_text += f"• *ID {note.id}* | {note_type_emoji}: {preview}{tags_str}\n  └ /view\\_{note.id}  •  /delete\\_{note.id}\n\n"
        
    keyboard = []
    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"files:page:{page-1}"))
    if page < total_pages - 1:
        nav_row.append(InlineKeyboardButton("➡️ Next", callback_data=f"files:page:{page+1}"))
    if nav_row:
        keyboard.append(nav_row)
        
    keyboard.append([InlineKeyboardButton("🔙 Main Menu", callback_data="menu:main")])
    return response_text, InlineKeyboardMarkup(keyboard)

@authenticated_handler
async def handle_callback_query(update: Update, context: ContextTypes.DEFAULT_TYPE, db_user: User, db_session: AsyncSession):
    """Processes callback queries from inline buttons."""
    query = update.callback_query
    await query.answer()
    
    data = query.data
    parts = data.split(":")
    prefix = parts[0]
    
    chat_id = update.effective_chat.id
    
    # 1. Main Menu Navigation Routing
    if prefix == "menu":
        action = parts[1]
        
        if action == "main":
            # Return to main menu welcome screen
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
            await query.edit_message_text(welcome_text, reply_markup=get_main_menu_keyboard(), parse_mode="Markdown")
            
        elif action == "notes":
            page = int(parts[2]) if len(parts) > 2 else 0
            text, keyboard = await render_notes_page(db_session, db_user, page)
            await query.edit_message_text(text, reply_markup=keyboard, parse_mode="Markdown")
            
        elif action == "search":
            search_info = (
                "🔎 *Search Vault*\n\n"
                "To search your saved items, type `/search <keyword>` in the chat.\n"
                "Example: `/search shopping` or `/search passport`\n\n"
                "I will scan all saved texts, captions, and file names to find matches."
            )
            await query.edit_message_text(search_info, reply_markup=get_back_to_menu_keyboard(), parse_mode="Markdown")
            
        elif action == "files":
            page = int(parts[2]) if len(parts) > 2 else 0
            text, keyboard = await render_files_page(db_session, db_user, page)
            await query.edit_message_text(text, reply_markup=keyboard, parse_mode="Markdown")
            
        elif action == "stats":
            # Query note types counts
            stmt = select(Note.type, func.count(Note.id)).where(Note.user_id == db_user.id).group_by(Note.type)
            result = await db_session.execute(stmt)
            type_counts = dict(result.all())
            
            total_notes = sum(type_counts.values())
            photos_count = type_counts.get("photo", 0)
            files_count = type_counts.get("document", 0)
            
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
                
            await query.edit_message_text(stats_text, reply_markup=get_back_to_menu_keyboard(), parse_mode="Markdown")
            
        elif action == "settings":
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
            await query.edit_message_text(settings_text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

    # 2. Notes List Pagination
    elif prefix == "notes":
        page = int(parts[2])
        tag_filter = parts[3] if len(parts) > 3 and parts[3] != "" else None
        text, keyboard = await render_notes_page(db_session, db_user, page, tag_filter)
        await query.edit_message_text(text, reply_markup=keyboard, parse_mode="Markdown")

    # 3. Files List Pagination
    elif prefix == "files":
        page = int(parts[2])
        text, keyboard = await render_files_page(db_session, db_user, page)
        await query.edit_message_text(text, reply_markup=keyboard, parse_mode="Markdown")

    # 4. Instant Action (View/Delete note from confirmation buttons)
    elif prefix == "note":
        action = parts[1]
        note_id = int(parts[2])
        
        # Verify ownership
        stmt = select(Note).where(Note.id == note_id, Note.user_id == db_user.id)
        result = await db_session.execute(stmt)
        note = result.scalar_one_or_none()
        
        if not note:
            await query.edit_message_text("❌ Note not found or access denied.", reply_markup=get_back_to_menu_keyboard())
            return
            
        if action == "view":
            # Send file/note to chat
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
            except Exception as e:
                await context.bot.send_message(chat_id=chat_id, text=f"❌ Error displaying file: {str(e)}")
                
        elif action == "delete":
            await db_session.delete(note)
            await db_session.commit()
            await query.edit_message_text(f"🗑️ Note ID `{note_id}` has been deleted.", reply_markup=get_back_to_menu_keyboard(), parse_mode="Markdown")

    # 5. Settings Exports & Backups
    elif prefix == "settings":
        action = parts[1]
        
        if action == "export":
            # Query all notes for this user
            stmt = select(Note).where(Note.user_id == db_user.id).order_by(Note.created_at.desc())
            result = await db_session.execute(stmt)
            notes = result.scalars().all()
            
            if not notes:
                await context.bot.send_message(chat_id=chat_id, text="⚠️ You have no notes to export.")
                return
                
            export_data = []
            for n in notes:
                tags_list = [t.name for t in n.tags]
                export_data.append({
                    "id": n.id,
                    "type": n.type,
                    "content": n.content,
                    "file_id": n.file_id,
                    "file_name": n.file_name,
                    "caption": n.caption,
                    "created_at": n.created_at.isoformat(),
                    "tags": tags_list
                })
                
            # Serialize to JSON formatted string
            json_str = json.dumps(export_data, indent=2, ensure_ascii=False)
            
            # Send as BytesIO file
            bio = io.BytesIO(json_str.encode("utf-8"))
            bio.name = f"vault_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            
            await context.bot.send_document(
                chat_id=chat_id,
                document=bio,
                filename=bio.name,
                caption="📤 Here is your vault data export in JSON format."
            )
            logger.info(f"Exported data for user {db_user.username} (ID: {db_user.telegram_user_id})")
            
        elif action == "backup":
            # Backup Database (Admin only)
            if not ADMIN_USER_ID or db_user.telegram_user_id != ADMIN_USER_ID:
                await context.bot.send_message(chat_id=chat_id, text="❌ Access denied. Admin only.")
                return
                
            if DATABASE_URL.startswith("sqlite+aiosqlite:///"):
                # SQLite backup - send the raw DB file
                db_path = DATABASE_URL.replace("sqlite+aiosqlite:///", "")
                try:
                    with open(db_path, "rb") as db_file:
                        db_bytes = db_file.read()
                        
                    bio = io.BytesIO(db_bytes)
                    bio.name = f"vault_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
                    
                    await context.bot.send_document(
                        chat_id=chat_id,
                        document=bio,
                        filename=bio.name,
                        caption="💾 SQLite Database Backup File."
                    )
                    logger.info("Database backup completed and sent to admin.")
                except Exception as e:
                    await context.bot.send_message(chat_id=chat_id, text=f"❌ Backup failed: {str(e)}")
            else:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text="ℹ️ Database backup is only available for local SQLite engine configurations. For PostgreSQL, configure automated pg_dump routines."
                )
