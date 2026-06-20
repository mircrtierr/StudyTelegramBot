import re
from telegram import Update, MessageEntity, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from models.user import User
from models.note import Note
from models.tag import Tag
from handlers.utils import authenticated_handler

# Regex to check if text looks like a URL
URL_REGEX = re.compile(
    r'^(?:http|ftp)s?://'  # http:// or https://
    r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+(?:[A-Z]{2,6}\.?|[A-Z0-9-]{2,}\.?)|'  # domain...
    r'localhost|'  # localhost...
    r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'  # ...or ip
    r'(?::\d+)?'  # optional port
    r'(?:/?|[/?]\S+)$', re.IGNORECASE
)

def extract_hashtags(message) -> list[str]:
    """Helper to extract hashtags from message text or caption."""
    tags = set()
    
    # Check text entities
    if message.entities:
        for entity in message.entities:
            if entity.type == MessageEntity.HASHTAG:
                tag = message.text[entity.offset:entity.offset + entity.length]
                tags.add(tag.lstrip("#").lower())
                
    # Check caption entities
    if message.caption_entities:
        for entity in message.caption_entities:
            if entity.type == MessageEntity.HASHTAG:
                tag = message.caption[entity.offset:entity.offset + entity.length]
                tags.add(tag.lstrip("#").lower())
                
    # Regex fallback search
    text_to_search = message.text or message.caption or ""
    for match in re.findall(r"#(\w+)", text_to_search):
        tags.add(match.lower())
        
    return list(tags)

def is_link(message) -> bool:
    """Checks if message is primarily a link/URL."""
    if not message.text:
        return False
        
    # Check entities first
    if message.entities:
        for entity in message.entities:
            if entity.type in (MessageEntity.URL, MessageEntity.TEXT_LINK):
                return True
                
    # Regex fallback
    return bool(URL_REGEX.match(message.text.strip()))

@authenticated_handler
async def handle_incoming_message(update: Update, context: ContextTypes.DEFAULT_TYPE, db_user: User, db_session: AsyncSession):
    """Processes any message sent to the bot (not starting with /) and saves it to the database."""
    message = update.message
    if not message:
        return
        
    # Auto-extract hashtags
    hashtags = extract_hashtags(message)
    
    # Initialize fields
    note_type = None
    content = None
    file_id = None
    file_name = None
    caption = message.caption
    
    # Determine type and parse attributes
    if message.text:
        if is_link(message):
            note_type = "link"
        else:
            note_type = "text"
        content = message.text
        
    elif message.photo:
        note_type = "photo"
        # telegram sends a list of photo sizes, pick the highest resolution
        file_id = message.photo[-1].file_id
        
    elif message.video:
        note_type = "video"
        file_id = message.video.file_id
        file_name = message.video.file_name
        
    elif message.document:
        note_type = "document"
        file_id = message.document.file_id
        file_name = message.document.file_name
        
    elif message.audio:
        note_type = "audio"
        file_id = message.audio.file_id
        file_name = message.audio.file_name or getattr(message.audio, "title", "audio.mp3")
        
    elif message.voice:
        note_type = "voice"
        file_id = message.voice.file_id
        
    elif message.sticker:
        note_type = "sticker"
        file_id = message.sticker.file_id
        
    else:
        # Unsupported format
        await message.reply_text("⚠️ Sorry, I don't support saving this message type.")
        return

    # Create new Note entry
    new_note = Note(
        user_id=db_user.id,
        type=note_type,
        content=content,
        file_id=file_id,
        file_name=file_name,
        caption=caption,
        tags=[]
    )
    db_session.add(new_note)
    
    # Link tags if any were found
    added_tags_str = ""
    if hashtags:
        tag_instances = []
        for tag_name in hashtags:
            # Check if tag exists for this user
            tag_stmt = select(Tag).where(Tag.user_id == db_user.id, Tag.name == tag_name)
            tag_res = await db_session.execute(tag_stmt)
            tag = tag_res.scalar_one_or_none()
            if not tag:
                tag = Tag(user_id=db_user.id, name=tag_name)
                db_session.add(tag)
                await db_session.flush()
            tag_instances.append(tag)
        
        # Associate tags
        new_note.tags.extend(tag_instances)
        added_tags_str = " " + " ".join([f"`#{t}`" for t in hashtags])

    await db_session.commit()
    
    # Send confirmation message
    note_type_str = note_type.capitalize()
    confirmation_text = (
        f"✅ *Vault Item Saved!*\n"
        f"• *ID:* `{new_note.id}`\n"
        f"• *Type:* `{note_type_str}`\n"
        f"• *Timestamp:* `{new_note.created_at.strftime('%Y-%m-%d %H:%M')}`\n"
    )
    if hashtags:
        confirmation_text += f"• *Auto Tags:* {added_tags_str}\n"
        
    # Custom control buttons for this note
    keyboard = [
        [
            InlineKeyboardButton("👁️ View", callback_data=f"note:view:{new_note.id}"),
            InlineKeyboardButton("🗑️ Delete", callback_data=f"note:delete:{new_note.id}")
        ],
        [
            InlineKeyboardButton("🔙 Main Menu", callback_data="menu:main")
        ]
    ]
    
    await message.reply_text(
        confirmation_text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )
