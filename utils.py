import os
import sqlite3
import json
import csv
import shutil
from datetime import datetime
from pathlib import Path
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage
from config import Config
from database import DatabaseManager

# ==================== IMAGE HANDLER (No PIL version) ====================
class ImageHandler:
    @staticmethod
    def save_image(image_data, output_path):
        """Save image without compression (simple version)"""
        try:
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            with open(output_path, 'wb') as f:
                f.write(image_data)
            return True
        except Exception as e:
            print(f"Image save error: {e}")
            return False

    @staticmethod
    def resize_and_save_image(image_data, output_path, max_size=Config.POSTER_MAX_SIZE):
        """Resize and save image using Qt (no PIL required)"""
        try:
            image = QImage()
            image.loadFromData(image_data)

            if image.isNull():
                return ImageHandler.save_image(image_data, output_path)

            scaled_image = image.scaled(
                max_size[0], max_size[1],
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
            return scaled_image.save(output_path, "JPEG", 85)
        except Exception as e:
            print(f"Image resize error: {e}")
            return ImageHandler.save_image(image_data, output_path)

    @staticmethod
    def cleanup_cache(max_size_mb=Config.MAX_CACHE_SIZE_MB):
        """Clean up cache directory if it exceeds size limit"""
        try:
            cache_dir = Path(Config.CACHE_DIR)
            if not cache_dir.exists():
                return

            files = [(f, f.stat().st_mtime) for f in cache_dir.iterdir() if f.is_file()]
            total_size = sum(f.stat().st_size for f, _ in files) / (1024 * 1024)

            if total_size > max_size_mb:
                files.sort(key=lambda x: x[1])
                for file_path, _ in files:
                    file_size = file_path.stat().st_size / (1024 * 1024)
                    try:
                        file_path.unlink()
                        total_size -= file_size
                    except Exception:
                        continue
                    if total_size <= max_size_mb * 0.8:
                        break
        except Exception as e:
            print(f"Cache cleanup error: {e}")

# ==================== VALIDATION AND SANITIZATION ====================
class Validator:
    # ... (Validator class copied from original, no changes needed) ...
    @staticmethod
    def validate_title(title):
        if not title or not title.strip():
            return False, "Title cannot be empty"
        sanitized = ' '.join(title.strip().split())
        if len(sanitized) > 500:
            return False, "Title is too long"
        return True, sanitized

    @staticmethod
    def validate_year(year):
        if not year:
            return True, ""
        year = year.strip()
        if not year.isdigit():
            return False, "Year must contain only numbers"
        year_int = int(year)
        if year_int < 1800 or year_int > 2030:
            return False, "Year must be between 1800 and 2030"
        return True, year

    @staticmethod
    def validate_media_type(media_type):
        valid_types = Config.MEDIA_TYPES
        return media_type in valid_types, media_type

# ==================== BACKUP MANAGER ====================
class BackupManager:
    @staticmethod
    def create_backup():
        """Create a backup of the database"""
        try:
            backup_dir = Path(Config.BACKUP_DIR)
            backup_dir.mkdir(exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_file = backup_dir / f"media_library_backup_{timestamp}.db"
            shutil.copy2(Config.DATABASE_NAME, backup_file)
            return True, f"Backup created: {backup_file.name}"
        except Exception as e:
            return False, f"Backup failed: {str(e)}"

    @staticmethod
    def export_to_json():
        """Export database to JSON file"""
        try:
            # Note: This creates a new temporary instance.
            # A better way would be to pass the main db_manager instance.
            db_mgr = DatabaseManager() 
            conn = db_mgr.get_connection()
            cursor = conn.cursor()

            cursor.execute("SELECT * FROM media")
            columns = [description[0] for description in cursor.description]
            media_items = [dict(zip(columns, row)) for row in cursor.fetchall()]
            conn.close()

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            export_file = Path(Config.BACKUP_DIR) / f"media_export_{timestamp}.json"
            export_file.parent.mkdir(exist_ok=True)

            with open(export_file, 'w', encoding='utf-8') as f:
                json.dump(media_items, f, indent=2, ensure_ascii=False)
            return True, f"Exported to JSON: {export_file.name}"
        except Exception as e:
            return False, f"JSON export failed: {str(e)}"

# ==================== ENHANCED FILTER SYSTEM ====================
class FilterManager:
    def __init__(self, db_manager):
        self.db_manager = db_manager
        self.active_filters = {
            'search_text': '',
            'media_types': [],
            'statuses': [],
            'genres': [],
            'year_range': None
        }

    def set_search_filter(self, search_text):
        self.active_filters['search_text'] = search_text.strip()

    def set_media_type_filter(self, media_types):
        self.active_filters['media_types'] = media_types

    def set_status_filter(self, statuses):
        self.active_filters['statuses'] = statuses

    def set_genre_filter(self, genres):
        self.active_filters['genres'] = genres

    def set_year_range(self, start_year, end_year):
        if start_year and end_year:
            self.active_filters['year_range'] = (start_year, end_year)
        else:
            self.active_filters['year_range'] = None

    def build_query(self):
        """
        Build SQL query based on active filters.
        *** THIS IS THE CORRECT, FIXED VERSION ***
        """
        # Select the 'genre' column for list display cache
        base_query = 'SELECT DISTINCT m.id, m.title, m.year, m.type, m.status, m.genre FROM media m'
        joins = ''
        conditions = []
        params = []

        # Genre filter (uses normalized tables for filtering)
        if self.active_filters.get('genres'):
            joins = ' LEFT JOIN media_genres mg ON m.id = mg.media_id LEFT JOIN genres g ON mg.genre_id = g.id '
            placeholders = ','.join(['?'] * len(self.active_filters['genres']))
            conditions.append(f"g.name IN ({placeholders})")
            params.extend(self.active_filters['genres'])

        # Search text
        if self.active_filters.get('search_text'):
            search_param = f"%{self.active_filters['search_text']}%"
            conditions.append("(m.title LIKE ? OR m.synopsis LIKE ?)")
            params.extend([search_param, search_param])

        # Media types
        if self.active_filters.get('media_types'):
            placeholders = ','.join(['?'] * len(self.active_filters['media_types']))
            conditions.append(f"m.type IN ({placeholders})")
            params.extend(self.active_filters['media_types'])

        # Statuses
        if self.active_filters.get('statuses'):
            placeholders = ','.join(['?'] * len(self.active_filters['statuses']))
            conditions.append(f"m.status IN ({placeholders})")
            params.extend(self.active_filters['statuses'])

        # Year range
        if self.active_filters.get('year_range'):
            start_year, end_year = self.active_filters['year_range']
            conditions.append("m.year BETWEEN ? AND ?")
            params.extend([start_year, end_year])

        final_query = base_query + joins
        if conditions:
            final_query += " WHERE " + " AND ".join(conditions)

        final_query += " ORDER BY m.title"
        
        # print(f"DEBUG Query: {final_query}")
        # print(f"DEBUG Params: {params}")
        
        return final_query, params

    def clear_filters(self):
        """Clear all active filters"""
        self.active_filters = {
            'search_text': '',
            'media_types': [],
            'statuses': [],
            'genres': [],
            'year_range': None
        }