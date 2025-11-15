import os
import requests
import traceback
from PyQt6.QtCore import QThread, pyqtSignal, QMutex
from PyQt6.QtGui import QPixmap

from config import Config
from database import DatabaseManager
from api import TMDBClient
from utils import ImageHandler

# ==================== THREAD WORKERS ====================
class BaseWorker(QThread):
    error = pyqtSignal(str)
    finished = pyqtSignal()

    def __init__(self):
        super().__init__()
        # Workers get the singleton instance of the DB manager
        self.db_manager = DatabaseManager()
        self.tmdb_client = TMDBClient()

class FetchDataThread(BaseWorker):
    progress = pyqtSignal(int)
    results_ready = pyqtSignal(list)

    def __init__(self, title, media_type):
        super().__init__()
        self.title = title
        self.media_type = media_type

    def run(self):
        try:
            self.progress.emit(10)
            results = self.fetch_tmdb_data()
            self.progress.emit(90)

            if results:
                self.results_ready.emit(results)
            else:
                self.error.emit("No suitable results found with poster and synopsis")

        except Exception as e:
            self.error.emit(str(e))
        finally:
            self.finished.emit()

    def fetch_tmdb_data(self):
        """Fetch data from TMDB with enhanced genre handling"""
        search_results = self.tmdb_client.search_media(self.title, self.media_type)
        if not search_results:
            return []

        results = []
        search_type = 'movie' if self.media_type == 'movie' else 'tv'

        for result in search_results[:5]: # Limit to 5 results
            try:
                if result.get('poster_path') and result.get('overview'):
                    details = self.tmdb_client.get_media_details(result['id'], search_type)

                    if search_type == 'movie':
                        api_title = result.get('title', 'Unknown Title')
                        year = details.get('release_date', '').split('-')[0] if details.get('release_date') else ''
                    else:
                        api_title = result.get('name', 'Unknown Title')
                        year = details.get('first_air_date', '').split('-')[0] if details.get('first_air_date') else ''

                    genres_list = details.get('genres', [])
                    genres = ', '.join([g.get('name', '') for g in genres_list if g.get('name')])

                    result_data = {
                        'title': api_title,
                        'synopsis': details.get('overview', 'No synopsis available'),
                        'poster_url': f"https://image.tmdb.org/t/p/w500{result['poster_path']}",
                        'year': year,
                        'genre': genres,
                        'api_id': result['id'],
                        'source': 'tmdb',
                        'media_type': search_type
                    }
                    results.append(result_data)
            except Exception as e:
                print(f"Error processing result: {e}")
                continue
        return results

class BulkFetchThread(BaseWorker):
    progress = pyqtSignal(int, str)
    item_completed = pyqtSignal(str, bool, str)

    def __init__(self, media_items):
        super().__init__()
        self.media_items = media_items
        self.is_running = True

    def run(self):
        total = len(self.media_items)
        success_count = 0
        error_count = 0

        for index, (media_id, title, media_type) in enumerate(self.media_items):
            if not self.is_running:
                break
            
            self.progress.emit(int((index / total) * 100), f"Fetching: {title}")

            try:
                success, message = self.fetch_single_item(media_id, title, media_type)
                self.item_completed.emit(title, success, message)
                if success:
                    success_count += 1
                else:
                    error_count += 1
            except Exception as e:
                error_msg = f"Unexpected error: {str(e)}"
                self.item_completed.emit(title, False, error_msg)
                error_count += 1
            
            self.msleep(500) # API rate limiting

        final_message = f"Bulk fetch completed: {success_count} succeeded, {error_count} failed"
        self.progress.emit(100, final_message)
        self.finished.emit()

    def fetch_single_item(self, media_id, title, media_type):
        """Fetch data for a single media item with proper genre handling"""
        try:
            search_type = 'movie' if media_type == 'movie' else 'tv'
            search_results = self.tmdb_client.search_media(title, media_type)

            if not search_results:
                return False, "No results found on TMDB"

            result = next((r for r in search_results if r.get('poster_path') and r.get('overview')), None)
            if not result:
                return False, "No suitable results found with poster and synopsis"

            details = self.tmdb_client.get_media_details(result['id'], search_type)

            year = (details.get('release_date', '') or details.get('first_air_date', '')).split('-')[0]
            genres_list = details.get('genres', [])
            genres = ', '.join([g.get('name', '') for g in genres_list if g.get('name')])

            poster_url = f"https://image.tmdb.org/t/p/w500{result['poster_path']}"
            poster_response = self.tmdb_client.session.get(poster_url, timeout=10)

            if poster_response.status_code != 200:
                return False, f"Failed to download poster: {poster_response.status_code}"

            os.makedirs(Config.CACHE_DIR, exist_ok=True)
            poster_filename = f"media_{media_id}.jpg"
            poster_path = os.path.join(Config.CACHE_DIR, poster_filename)

            if not ImageHandler.resize_and_save_image(poster_response.content, poster_path):
                return False, "Failed to process poster image"

            conn = self.db_manager.get_connection()
            cursor = conn.cursor()

            cursor.execute("SELECT synopsis FROM media WHERE id=?", (media_id,))
            current_synopsis = (cursor.fetchone() or [''])[0] or ""
            fetched_synopsis = details.get('overview', '')
            final_synopsis = fetched_synopsis if fetched_synopsis else current_synopsis

            # Update the media table, including the denormalized genre string for list display
            cursor.execute('''
                UPDATE media 
                SET year=?, poster_path=?, synopsis=?, genre=?, updated_at=CURRENT_TIMESTAMP
                WHERE id=?
            ''', (year, poster_path, final_synopsis, genres, media_id))
            
            conn.commit()
            conn.close()

            # Now, update the normalized genre tables
            if genres:
                self.db_manager.update_media_genres(media_id, genres)
            
            return True, f"Successfully fetched data. Genres: {genres or 'None'}"

        except Exception as e:
            error_details = traceback.format_exc()
            print(f"ERROR in fetch_single_item: {error_details}")
            return False, f"Error: {str(e)}"

    def stop(self):
        """Stop the bulk fetch operation"""
        self.is_running = False

class PosterPreviewThread(QThread):
    finished = pyqtSignal(QPixmap)
    
    def __init__(self, poster_url):
        super().__init__()
        self.poster_url = poster_url
    
    def run(self):
        try:
            response = requests.get(self.poster_url, timeout=10)
            if response.status_code == 200:
                pixmap = QPixmap()
                pixmap.loadFromData(response.content)
                self.finished.emit(pixmap)
                return
        except Exception:
            pass
        self.finished.emit(QPixmap()) # Emit empty pixmap on failure