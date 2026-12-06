import sqlite3
from datetime import datetime

import click
from flask import current_app, g


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(
            current_app.config['DATABASE'],
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")

    return g.db


def close_db(e=None):
    db = g.pop('db', None)

    if db is not None:
        db.close()

def init_db():
    db = get_db()

    with current_app.open_resource('schema.sql') as f:
        db.executescript(f.read().decode('utf8'))


@click.command('init-db')
def init_db_command():
    """Clear the existing data and create new tables."""
    init_db()
    click.echo('Initialized the database.')


sqlite3.register_converter(
    "timestamp", lambda v: datetime.fromisoformat(v.decode())
)

def migrate_db():
    """Add the new lesson fields without deleting existing data."""
    db = get_db()
    columns = {row['name'] for row in db.execute('PRAGMA table_info(post)')}
    if not columns:
        init_db()
        return

    had_post_tags = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'post_tags'"
    ).fetchone()
    db.execute('''
        CREATE TABLE IF NOT EXISTS tags (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS post_tags (
            post_id INTEGER NOT NULL,
            tag_id INTEGER NOT NULL,
            PRIMARY KEY (post_id, tag_id),
            FOREIGN KEY (post_id) REFERENCES post (id) ON DELETE CASCADE,
            FOREIGN KEY (tag_id) REFERENCES tags (id) ON DELETE CASCADE
        )
    ''')
    db.executemany('INSERT OR IGNORE INTO tags (name) VALUES (?)',
                   [(name,) for name in ('Python', 'Flask', 'SQLite', 'HTML', 'CSS', 'Programming')])

    # Transfer tags from older versions once, keeping existing posts.
    if not had_post_tags and 'tags' in columns:
        for post in db.execute('SELECT id, tags FROM post').fetchall():
            for name in (post['tags'] or '').split(','):
                name = name.strip()
                if name:
                    db.execute('INSERT OR IGNORE INTO tags (name) VALUES (?)', (name,))
                    db.execute('INSERT OR IGNORE INTO post_tags (post_id, tag_id) '
                               'SELECT ?, id FROM tags WHERE name = ?', (post['id'], name))

    db.execute('''
        CREATE TABLE IF NOT EXISTS likes (
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            PRIMARY KEY (post_id, user_id),
            FOREIGN KEY (post_id) REFERENCES post (id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES user (id) ON DELETE CASCADE
        )
    ''')
    db.commit()


@click.command('migrate-db')
def migrate_db_command():
    """Add the new lesson fields without deleting existing data."""
    migrate_db()
    click.echo('Database migrated.')


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    app.cli.add_command(migrate_db_command)

