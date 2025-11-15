import sqlite3
from PyQt6.QtCore import QMutex
from config import Config

class DatabaseManager:
    """
    Handles all database connections and setup.
    It is instantiated once and passed to where it's needed.
    """
    def __init__(self):
        self.db_path = Config.DATABASE_NAME
        self._mutex = QMutex()  # To make get_connection thread-safe
        self.setup_database()

    def setup_database(self):
        """Initialize database with proper schema including genres"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS media (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    year TEXT,
                    type TEXT NOT NULL,
                    genre TEXT,
                    status TEXT NOT NULL,
                    location TEXT,
                    notes TEXT,
                    poster_path TEXT,
                    synopsis TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS genres (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    media_type TEXT
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS media_genres (
                    media_id INTEGER,
                    genre_id INTEGER,
                    PRIMARY KEY (media_id, genre_id),
                    FOREIGN KEY (media_id) REFERENCES media (id) ON DELETE CASCADE,
                    FOREIGN KEY (genre_id) REFERENCES genres (id) ON DELETE CASCADE
                )
            ''')

            conn.commit()
            conn.close()

        except Exception as e:
            raise Exception(f"Database setup failed: {str(e)}")

    def get_connection(self):
        """Get a new database connection (thread-safe)"""
        self._mutex.lock()
        try:
            conn = sqlite3.connect(self.db_path)
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        finally:
            self._mutex.unlock()

    def get_all_genres(self):
        """Get all unique genres from the database"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()

            # Query the new 'genres' table
            cursor.execute('SELECT DISTINCT name FROM genres ORDER BY name')
            
            genres = [row[0] for row in cursor.fetchall()]
            conn.close()
            
            return sorted(genres)

        except Exception as e:
            print(f"Error getting genres: {e}")
            return []

    def update_media_genres(self, media_id, genre_string):
        """Update genres for a media item using the new genre system"""
        try:
            if not genre_string or not genre_string.strip():
                return

            conn = self.get_connection()
            cursor = conn.cursor()

            # First, clear existing genre relationships for this media
            cursor.execute('DELETE FROM media_genres WHERE media_id = ?', (media_id,))

            # Split genre string and process each genre
            genres = [genre.strip() for genre in genre_string.split(',') if genre.strip()]

            for genre_name in genres:
                if not genre_name:
                    continue

                # Insert genre if it doesn't exist
                cursor.execute('INSERT OR IGNORE INTO genres (name) VALUES (?)', (genre_name,))

                # Get genre ID
                cursor.execute('SELECT id FROM genres WHERE name = ?', (genre_name,))
                result = cursor.fetchone()
                if result:
                    genre_id = result[0]
                    # Link media to genre
                    cursor.execute('INSERT OR IGNORE INTO media_genres (media_id, genre_id) VALUES (?, ?)', (media_id, genre_id))

            conn.commit()
            conn.close()

        except Exception as e:
            print(f"Error updating media genres for media_id {media_id}: {e}")