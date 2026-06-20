import asyncio
import os
import sys
from sqlalchemy import select, func
from database import init_db, get_session
from models.user import User
from models.note import Note
from models.tag import Tag

async def run_db_tests():
    print("Running Database integration tests...")
    
    # 1. Initialize DB
    await init_db()
    print("Database tables created successfully.")
    
    async with get_session() as session:
        # Clear existing test user if present
        stmt = select(User).where(User.telegram_user_id == 123456789)
        result = await session.execute(stmt)
        test_user = result.scalar_one_or_none()
        if test_user:
            await session.delete(test_user)
            await session.commit()
            print("Cleaned old test data.")
            
    # Open fresh session
    async with get_session() as session:
        # 2. Add User
        user = User(telegram_user_id=123456789, username="vault_tester")
        session.add(user)
        await session.flush()
        print("User created successfully.")
        
        # 3. Create Tags first
        tag_g = Tag(user_id=user.id, name="grocery")
        tag_e = Tag(user_id=user.id, name="errands")
        tag_p = Tag(user_id=user.id, name="personal")
        tag_i = Tag(user_id=user.id, name="important")
        session.add_all([tag_g, tag_e, tag_p, tag_i])
        await session.flush()

        # 4. Create Notes and attach tags
        note_text = Note(
            user_id=user.id,
            type="text",
            content="Pick up milk and bread on my way home #grocery #errands",
            caption=None,
            tags=[tag_g, tag_e]
        )
        note_file = Note(
            user_id=user.id,
            type="document",
            file_id="tg_file_id_abc123",
            file_name="passport_scan.pdf",
            caption="Scanned document #personal #important",
            tags=[tag_p, tag_i]
        )
        session.add_all([note_text, note_file])
        # The get_session context manager will automatically commit when exiting this block
        print("Notes and tags configured successfully.")

    # 5. Verify Retrieval and stats queries
    async with get_session() as session:
        # Retrieve User with notes
        stmt = select(User).where(User.telegram_user_id == 123456789)
        result = await session.execute(stmt)
        user_retrieved = result.scalar_one()
        
        # Count notes
        stmt_count = select(func.count(Note.id)).where(Note.user_id == user_retrieved.id)
        count_res = await session.execute(stmt_count)
        notes_count = count_res.scalar()
        print(f"Total notes for user: {notes_count} (Expected: 2)")
        assert notes_count == 2
        
        # Verify tag association works
        stmt_tags = select(Note).where(Note.user_id == user_retrieved.id)
        notes_res = await session.execute(stmt_tags)
        all_notes = notes_res.scalars().all()
        for note in all_notes:
            tag_names = [t.name for t in note.tags]
            print(f"Note ID {note.id} ({note.type}) tags: {tag_names}")
            if note.type == "text":
                assert "grocery" in tag_names
            elif note.type == "document":
                assert "important" in tag_names
                
        # Test keyword search
        keyword = "passport"
        stmt_search = select(Note).where(
            Note.user_id == user_retrieved.id,
            Note.file_name.ilike(f"%{keyword}%")
        )
        search_res = await session.execute(stmt_search)
        searched_notes = search_res.scalars().all()
        print(f"Search results for '{keyword}': Found {len(searched_notes)} notes.")
        assert len(searched_notes) == 1
        assert searched_notes[0].file_name == "passport_scan.pdf"
        
    print("\nAll integration tests passed successfully!")

if __name__ == "__main__":
    # If on Windows, set appropriate loop policy to avoid EventLoop closure warnings
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(run_db_tests())
