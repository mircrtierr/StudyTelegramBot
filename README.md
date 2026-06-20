# Telegram Vault Bot 🔒

A production-ready Telegram personal notes & vault bot built in Python. The bot functions as a private secure storage assistant where users can send, forward, or record any message, link, photo, video, document, voice message, or sticker to save it safely into a personal vault database.

## Features

1. **Automatic Message Saving System**:
   - Saves text, links, photos, videos, voice messages, audios, documents/files, and stickers.
   - Stores Telegram `file_id` for zero-storage-cost cloud backup.
   - Auto-saves captions and file names where applicable.
   - Detects URLs to classify them under **Links**.

2. **Automated & Manual Tagging (Categorization)**:
   - **Auto Tagging**: If an incoming text or caption contains `#hashtags`, they are automatically parsed and linked to the note as tag categories.
   - **Manual Tagging**: Attach, remove, or view tags using `/tag`, `/untag`, and `/tags` commands.
   - **Tag Filtering**: Filter the notes list by specific tags (e.g. `/notes work`).

3. **User Interface**:
   - Navigation via custom interactive inline keyboard buttons.
   - Clean, modern layout for reading messages, viewing stats, and configuring settings.
   - **Pagination**: Supports viewing note lists and file lists in small pages.
   - Clickable Telegram command links (e.g., `/view_12` and `/delete_12`) for frictionless viewing/deletion.

4. **Security & Robustness**:
   - **Strict Ownership**: Each user can only retrieve, view, search, or delete notes belonging to their own Telegram user ID.
   - **Rate Limiting**: Integrated in-memory Token Bucket rate limiter (default: 30 requests per minute per user) to safeguard the bot from spam.
   - **Admin Log Reporting**: Global exception middleware forwards tracebacks directly to the bot administrator (`ADMIN_USER_ID`) if configured.

5. **Database Portability**:
   - Programmed with **SQLAlchemy 2.0 Async** declarative mapping.
   - Supports **SQLite** out-of-the-box (default, includes SQLite foreign key constraints).
   - Easily migrates to **PostgreSQL** by changing `DATABASE_URL` in the environment variables (using `postgresql+asyncpg://...`).

6. **Settings & Utilities**:
   - **Data Export**: Export your entire vault contents as a structured JSON file at any time.
   - **Admin Database Backup**: Admin can request a direct download of the SQLite database file (`vault.db`) via inline query.

---

## Code Structure

```text
telegram-vault/
├── bot.py                # Bot bootstrap, handlers registry, and error logging
├── config.py             # Environment configuration & logger setup
├── database.py           # SQLAlchemy 2.0 async engine and sessionmaker
├── requirements.txt      # Python package dependencies
├── test_db.py            # Local DB integration & functionality validator
├── README.md             # Documentation & Setup guide
│
├── handlers/             # Bot action handlers
│   ├── __init__.py       # Packaged exports
│   ├── buttons.py        # Callback query router (pagination, settings, export)
│   ├── commands.py       # Commands mapping (/start, /help, /notes, /search, etc.)
│   ├── messages.py       # Message interceptor and note-saver
│   └── utils.py          # Auth decorator, rate limiter, and shared keyboards
│
└── models/               # SQLAlchemy Models
    ├── __init__.py       # Packaged exports
    ├── user.py           # User table mapping
    ├── note.py           # Note table mapping
    └── tag.py            # Tag and note-tags mapping
```

---

## Installation & Setup

### Prerequisites
- Python 3.11+
- A Telegram bot token (obtainable from [@BotFather](https://t.me/BotFather))

### Step 1: Clone/Setup the Project
Navigate to the directory containing the project:
```bash
cd telegram-vault
```

### Step 2: Set up a Virtual Environment
Create and activate a python virtual environment:
```bash
# Windows
python -m venv venv
venv\Scripts\activate

# macOS/Linux
python3 -m venv venv
source venv/bin/activate
```

### Step 3: Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 4: Configure the Environment
Create a `.env` file in the root directory (`telegram-vault/.env`):
```ini
# Bot Token from BotFather (Required)
TELEGRAM_BOT_TOKEN=your_bot_token_here

# Admin Telegram ID for logs & SQLite backups (Optional)
ADMIN_USER_ID=123456789

# Database Connection URL (Defaults to local SQLite)
# SQLite default:
DATABASE_URL=sqlite+aiosqlite:///vault.db
# PostgreSQL migration target example:
# DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/vault_db

# User Rate Limit (requests per user per minute)
RATE_LIMIT_PER_MIN=30
```

---

## Verification & Execution

### Run Database Integration Tests
You can run the built-in validator script to ensure database mappings, relationships, tags, and SQLite are operating correctly:
```bash
python test_db.py
```

### Run the Telegram Bot
Once setup is complete, start the bot using:
```bash
python bot.py
```

---

## Commands Reference

| Command | Arguments | Description |
|---|---|---|
| `/start` | None | Registers user, shows welcome message and main menu. |
| `/menu` | None | Opens the interactive main dashboard. |
| `/settings` | None | Opens data exports & admin database backup settings. |
| `/help` | None | Displays detailed command user manual. |
| `/notes` | None | Lists your saved notes. Supports pagination. |
| `/notes` | `<tag>` | Lists your notes filtered by the specified tag. |
| `/search` | `<keyword>` | Searches text content and captions for matching phrase. |
| `/view` | `<id>` | Displays the contents or files of a specific note ID. |
| `/delete` | `<id>` | Deletes the specified note from your vault. |
| `/tag` | `<id> <tag>` | Attaches a tag name to a note. |
| `/untag` | `<id> <tag>` | Removes a tag name from a note. |
| `/tags` | None | Lists all active tags and their note counts. |
| `/stats` | None | Shows total notes, media files breakdown, and stats. |

---

## Production Deployment Notes

### 1. Migrating to PostgreSQL
1. Ensure the PostgreSQL driver is installed: `pip install asyncpg`.
2. Create an empty database in your PostgreSQL instance.
3. Update the `DATABASE_URL` environment variable:
   `DATABASE_URL=postgresql+asyncpg://vault_user:strong_password@db_host:5432/vault_db`
4. The bot will automatically create the tables on the first startup using `init_db()`.

### 2. Setting up as a System Service (systemd)
On Linux servers, deploy the bot as a systemd service to run persistently and restart on failure.
Create `/etc/systemd/system/telegram-vault.service`:
```ini
[Unit]
Description=Telegram Vault Bot Service
After=network.target

[Service]
Type=simple
User=your_server_user
WorkingDirectory=/home/your_server_user/telegram-vault
ExecStart=/home/your_server_user/telegram-vault/venv/bin/python bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```
Enable and start the service:
```bash
sudo systemctl daemon-reload
sudo systemctl enable telegram-vault.service
sudo systemctl start telegram-vault.service
```
