import sys
import os
import sqlite3
import qdarkstyle
import requests
from pathlib import Path

from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QGroupBox, QLabel, QLineEdit, QComboBox,
                             QListWidget, QPushButton, QTextEdit, QDialog,
                             QMessageBox, QSplitter, QProgressBar,
                             QListWidgetItem, QFrame)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QPixmap, QIntValidator, QAction

# Local Imports
from config import Config
from database import DatabaseManager
from utils import BackupManager, ImageHandler, FilterManager
from workers import FetchDataThread, BulkFetchThread
from ui_dialogs import AdvancedFilterDialog, ResultSelectionDialog, BulkAddDialog

# ==================== MAIN APPLICATION ====================
class MediaManager(QMainWindow):
    def __init__(self):
        super().__init__()
        self.current_id = None
        self.workers = []
        self.current_poster_path = ""
        self.bulk_worker = None
        
        self.setup_application()
        self.setup_ui()
        self.load_media()

    def setup_application(self):
        """Initialize application components"""
        try:
            Path(Config.CACHE_DIR).mkdir(exist_ok=True)
            Path(Config.BACKUP_DIR).mkdir(exist_ok=True)

            # Instantiate the DB Manager. This one instance is passed around.
            self.db_manager = DatabaseManager()
            self.filter_manager = FilterManager(self.db_manager)

            self.auto_capitalize_timer = QTimer()
            self.auto_capitalize_timer.setSingleShot(True)
            self.auto_capitalize_timer.timeout.connect(self.perform_auto_capitalize)

        except Exception as e:
            QMessageBox.critical(None, "Initialization Error",
                                 f"Failed to initialize application: {str(e)}")
            sys.exit(1)

    def setup_ui(self):
        """Setup the user interface with enhanced filtering"""
        self.setWindowTitle("Personal Media Manager v3.2 - Enhanced Filtering")
        self.setGeometry(100, 100, 1200, 700)

        self.setStyleSheet(qdarkstyle.load_stylesheet_pyqt6())

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)

        left_panel = self.create_left_panel()
        right_panel = self.create_right_panel()

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setSizes([600, 400])
        main_layout.addWidget(splitter)

        self.setup_menu_bar()

    def create_left_panel(self):
        """Create left panel with enhanced filtering"""
        panel = QWidget()
        layout = QVBoxLayout(panel)

        form_group = QGroupBox("Add/Edit Media")
        self.setup_form(form_group)
        layout.addWidget(form_group)

        library_group = QGroupBox("Media Library")
        self.setup_enhanced_library(library_group)
        layout.addWidget(library_group)

        return panel

    def setup_enhanced_library(self, group):
        """Setup enhanced library with better filtering"""
        layout = QVBoxLayout()
        search_filter_layout = QHBoxLayout()

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search titles, synopses...")
        self.search_edit.textChanged.connect(self.on_search_changed)
        search_filter_layout.addWidget(QLabel("Search:"))
        search_filter_layout.addWidget(self.search_edit)

        self.advanced_filter_btn = QPushButton("Advanced Filters")
        self.advanced_filter_btn.clicked.connect(self.open_advanced_filters)
        search_filter_layout.addWidget(self.advanced_filter_btn)

        self.clear_filters_btn = QPushButton("Clear All Filters")
        self.clear_filters_btn.clicked.connect(self.clear_all_filters)
        search_filter_layout.addWidget(self.clear_filters_btn)

        layout.addLayout(search_filter_layout)

        self.active_filters_frame = QFrame()
        self.active_filters_frame.setFrameStyle(QFrame.Shape.StyledPanel)
        self.active_filters_layout = QHBoxLayout(self.active_filters_frame)
        self.active_filters_layout.addWidget(QLabel("Active filters:"))
        self.active_filters_label = QLabel("None")
        self.active_filters_layout.addWidget(self.active_filters_label)
        self.active_filters_layout.addStretch()
        self.active_filters_frame.setVisible(False)
        layout.addWidget(self.active_filters_frame)

        quick_filter_layout = QHBoxLayout()
        quick_filter_layout.addWidget(QLabel("Quick:"))
        self.quick_movies_btn = QPushButton("Movies")
        self.quick_movies_btn.setCheckable(True)
        self.quick_movies_btn.clicked.connect(lambda: self.toggle_quick_filter('movie', self.quick_movies_btn))
        quick_filter_layout.addWidget(self.quick_movies_btn)
        self.quick_series_btn = QPushButton("TV Series")
        self.quick_series_btn.setCheckable(True)
        self.quick_series_btn.clicked.connect(lambda: self.toggle_quick_filter('series', self.quick_series_btn))
        quick_filter_layout.addWidget(self.quick_series_btn)
        self.quick_anime_btn = QPushButton("Anime")
        self.quick_anime_btn.setCheckable(True)
        self.quick_anime_btn.clicked.connect(lambda: self.toggle_quick_filter('anime', self.quick_anime_btn))
        quick_filter_layout.addWidget(self.quick_anime_btn)
        self.quick_towatch_btn = QPushButton("To-Watch")
        self.quick_towatch_btn.setCheckable(True)
        self.quick_towatch_btn.clicked.connect(lambda: self.toggle_quick_filter('To-Watch', self.quick_towatch_btn))
        quick_filter_layout.addWidget(self.quick_towatch_btn)
        quick_filter_layout.addStretch()
        layout.addLayout(quick_filter_layout)

        self.media_list = QListWidget()
        self.media_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.media_list.itemSelectionChanged.connect(self.load_selected_media)
        layout.addWidget(self.media_list)

        list_buttons_layout = QHBoxLayout()
        self.bulk_add_button = QPushButton("Bulk Add")
        self.bulk_add_button.clicked.connect(self.open_bulk_add)
        self.bulk_fetch_button = QPushButton("Bulk Fetch Data")
        self.bulk_fetch_button.clicked.connect(self.bulk_fetch_data)
        self.delete_button = QPushButton("Delete Selected")
        self.delete_button.clicked.connect(self.delete_media)
        list_buttons_layout.addWidget(self.bulk_add_button)
        list_buttons_layout.addWidget(self.bulk_fetch_button)
        list_buttons_layout.addWidget(self.delete_button)
        list_buttons_layout.addStretch()
        layout.addLayout(list_buttons_layout)

        group.setLayout(layout)

    def toggle_quick_filter(self, filter_value, button):
        """Toggle quick filters for media type or status"""
        if button.isChecked():
            if filter_value in Config.MEDIA_TYPES:
                current_types = self.filter_manager.active_filters['media_types']
                if filter_value not in current_types:
                    current_types.append(filter_value)
            elif filter_value in Config.STATUSES:
                current_statuses = self.filter_manager.active_filters['statuses']
                if filter_value not in current_statuses:
                    current_statuses.append(filter_value)
        else:
            if filter_value in Config.MEDIA_TYPES:
                current_types = self.filter_manager.active_filters['media_types']
                if filter_value in current_types:
                    current_types.remove(filter_value)
            elif filter_value in Config.STATUSES:
                current_statuses = self.filter_manager.active_filters['statuses']
                if filter_value in current_statuses:
                    current_statuses.remove(filter_value)

        self.load_media()
        self.update_active_filters_display()

    def on_search_changed(self, text):
        """Handle search text changes"""
        self.filter_manager.set_search_filter(text)
        self.load_media()
        self.update_active_filters_display()

    def open_advanced_filters(self):
        """Open advanced filters dialog"""
        dialog = AdvancedFilterDialog(
            self.db_manager,
            self.filter_manager.active_filters,
            self
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            filters = dialog.selected_filters
            self.filter_manager.active_filters.update(filters)
            self.load_media()
            self.update_active_filters_display()
            self.update_quick_filter_buttons()

    def update_quick_filter_buttons(self):
        """Update quick filter button states based on active filters"""
        filters = self.filter_manager.active_filters
        self.quick_movies_btn.setChecked('movie' in filters['media_types'])
        self.quick_series_btn.setChecked('series' in filters['media_types'])
        self.quick_anime_btn.setChecked('anime' in filters['media_types'])
        self.quick_towatch_btn.setChecked('To-Watch' in filters['statuses'])

    def update_active_filters_display(self):
        """Update the active filters display"""
        filters = self.filter_manager.active_filters
        active_filters = []
        if filters['search_text']:
            active_filters.append(f"Search: '{filters['search_text']}'")
        if filters['media_types']:
            active_filters.append(f"Types: {', '.join(filters['media_types'])}")
        if filters['statuses']:
            active_filters.append(f"Status: {', '.join(filters['statuses'])}")
        if filters['genres']:
            active_filters.append(f"Genres: {', '.join(filters['genres'])}")
        if filters['year_range']:
            start, end = filters['year_range']
            active_filters.append(f"Years: {start}-{end}")

        if active_filters:
            self.active_filters_label.setText(' | '.join(active_filters))
            self.active_filters_frame.setVisible(True)
        else:
            self.active_filters_frame.setVisible(False)

    def clear_all_filters(self):
        """Clear all active filters"""
        self.filter_manager.clear_filters()
        self.search_edit.clear()
        self.update_quick_filter_buttons()
        self.load_media()
        self.update_active_filters_display()

    def load_media(self):
        """Load media items using current filters"""
        try:
            self.media_list.clear()
            query, params = self.filter_manager.build_query()
            
            conn = self.db_manager.get_connection()
            cursor = conn.cursor()
            cursor.execute(query, params)
            media_items = cursor.fetchall()
            conn.close()

            for media_id, title, year, media_type, status, genre in media_items:
                display_parts = [title]
                if year: display_parts.append(f"({year})")
                display_parts.append(f"[{media_type}]")
                if status:
                    status_icon = "○" if status == "To-Watch" else "▶" if status == "Watching" else "✓"
                    display_parts.append(status_icon)
                
                display_text = " ".join(display_parts)
                item = QListWidgetItem(display_text)
                if genre:
                    item.setToolTip(f"Genres: {genre}")
                
                item.setData(Qt.ItemDataRole.UserRole, media_id)
                self.media_list.addItem(item)
        except Exception as e:
            QMessageBox.critical(self, "Database Error", f"Failed to load media: {str(e)}")

    def setup_form(self, group):
        """Setup the form for adding/editing media"""
        layout = QVBoxLayout()
        title_layout = QHBoxLayout()
        title_layout.addWidget(QLabel("Title:"))
        self.title_edit = QLineEdit()
        self.title_edit.textChanged.connect(self.schedule_auto_capitalize)
        title_layout.addWidget(self.title_edit)
        layout.addLayout(title_layout)

        year_type_layout = QHBoxLayout()
        year_type_layout.addWidget(QLabel("Year:"))
        self.year_edit = QLineEdit()
        self.year_edit.setValidator(QIntValidator(1800, 2030))
        year_type_layout.addWidget(self.year_edit)
        year_type_layout.addWidget(QLabel("Type:"))
        self.type_combo = QComboBox()
        self.type_combo.addItems(Config.MEDIA_TYPES)
        year_type_layout.addWidget(self.type_combo)
        layout.addLayout(year_type_layout)

        status_location_layout = QHBoxLayout()
        status_location_layout.addWidget(QLabel("Status:"))
        self.status_combo = QComboBox()
        self.status_combo.addItems(Config.STATUSES)
        status_location_layout.addWidget(self.status_combo)
        status_location_layout.addWidget(QLabel("Location:"))
        self.location_edit = QLineEdit()
        status_location_layout.addWidget(self.location_edit)
        layout.addLayout(status_location_layout)

        layout.addWidget(QLabel("Notes:"))
        self.notes_edit = QTextEdit()
        self.notes_edit.setMaximumHeight(100)
        layout.addWidget(self.notes_edit)

        form_buttons_layout = QHBoxLayout()
        self.add_button = QPushButton("Add Entry")
        self.add_button.clicked.connect(self.add_media)
        self.update_button = QPushButton("Update")
        self.update_button.clicked.connect(self.update_media)
        self.update_button.setEnabled(False)
        self.fetch_button = QPushButton("Fetch Data")
        self.fetch_button.clicked.connect(self.fetch_media_data)
        self.clear_selection_button = QPushButton("Clear Selection")
        self.clear_selection_button.clicked.connect(self.clear_selection)
        form_buttons_layout.addWidget(self.add_button)
        form_buttons_layout.addWidget(self.update_button)
        form_buttons_layout.addWidget(self.fetch_button)
        form_buttons_layout.addWidget(self.clear_selection_button)
        layout.addLayout(form_buttons_layout)
        
        group.setLayout(layout)

    def setup_information(self, group):
        """Setup the information display area"""
        layout = QVBoxLayout()
        self.poster_label = QLabel()
        self.poster_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.poster_label.setMinimumHeight(300)
        self.poster_label.setStyleSheet("border: 1px solid gray;")
        self.poster_label.setText("No poster available")
        layout.addWidget(self.poster_label)

        layout.addWidget(QLabel("Synopsis:"))
        self.synopsis_edit = QTextEdit()
        self.synopsis_edit.setReadOnly(True)
        layout.addWidget(self.synopsis_edit)

        genre_layout = QHBoxLayout()
        genre_layout.addWidget(QLabel("Genres:"))
        self.genre_display = QLabel("No genres available")
        self.genre_display.setWordWrap(True)
        genre_layout.addWidget(self.genre_display)
        layout.addLayout(genre_layout)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)
        self.status_label = QLabel("")
        layout.addWidget(self.status_label)
        
        group.setLayout(layout)

    def create_right_panel(self):
        """Create right panel with information display"""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        info_group = QGroupBox("Information")
        self.setup_information(info_group)
        layout.addWidget(info_group)
        return panel

    def setup_menu_bar(self):
        """Setup application menu bar"""
        menubar = self.menuBar()
        file_menu = menubar.addMenu('File')
        
        backup_action = QAction('Create Backup', self)
        backup_action.triggered.connect(self.create_backup)
        file_menu.addAction(backup_action)
        
        export_json_action = QAction('Export to JSON', self)
        export_json_action.triggered.connect(self.export_to_json)
        file_menu.addAction(export_json_action)
        
        file_menu.addSeparator()
        exit_action = QAction('Exit', self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        
        tools_menu = menubar.addMenu('Tools')
        cleanup_cache_action = QAction('Cleanup Cache', self)
        cleanup_cache_action.triggered.connect(self.cleanup_cache)
        tools_menu.addAction(cleanup_cache_action)

    def schedule_auto_capitalize(self):
        self.auto_capitalize_timer.start(500)

    def perform_auto_capitalize(self):
        text = self.title_edit.text()
        if text:
            cursor_position = self.title_edit.cursorPosition()
            capitalized_text = self.capitalize_title(text)
            if capitalized_text != text:
                self.title_edit.blockSignals(True)
                self.title_edit.setText(capitalized_text)
                self.title_edit.blockSignals(False)
                self.title_edit.setCursorPosition(cursor_position)

    def capitalize_title(self, title):
        if not title.strip():
            return title
        small_words = ['a', 'an', 'the', 'and', 'but', 'or', 'for', 'nor', 'on', 'at', 'to', 'from', 'by', 'in', 'of']
        words = title.split()
        capitalized_words = []
        for i, word in enumerate(words):
            if i == 0 or i == len(words) - 1 or word.lower() not in small_words:
                if word:
                    capitalized_words.append(word[0].upper() + word[1:].lower())
                else:
                    capitalized_words.append(word)
            else:
                capitalized_words.append(word.lower())
        return ' '.join(capitalized_words)

    def add_media(self):
        """Add new media with validation"""
        title = self.title_edit.text().strip()
        if not title:
            QMessageBox.warning(self, "Validation Error", "Title is required!")
            return
        
        year = self.year_edit.text().strip()
        if year and not year.isdigit():
            QMessageBox.warning(self, "Validation Error", "Year must be a number!")
            return

        try:
            conn = self.db_manager.get_connection()
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO media (title, year, type, status, location, notes)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                title, year, self.type_combo.currentText(),
                self.status_combo.currentText(), self.location_edit.text(),
                self.notes_edit.toPlainText()
            ))
            conn.commit()
            conn.close()
            self.clear_form()
            self.load_media()
            QMessageBox.information(self, "Success", "Media added successfully!")
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "Error", "A media item with this title already exists!")
        except Exception as e:
            QMessageBox.critical(self, "Database Error", f"Failed to add media: {str(e)}")

    def fetch_media_data(self):
        """Fetch media data with enhanced genre support"""
        title = self.title_edit.text().strip()
        if not title:
            QMessageBox.warning(self, "Warning", "Please enter a title first!")
            return
        
        media_type = self.type_combo.currentText()

        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.fetch_button.setEnabled(False)

        worker = FetchDataThread(title, media_type)
        worker.progress.connect(self.progress_bar.setValue)
        worker.results_ready.connect(self.on_fetch_results)
        worker.error.connect(self.on_fetch_error)
        worker.finished.connect(lambda: self.fetch_button.setEnabled(True))
        
        self.workers.append(worker)
        worker.start()

    def on_fetch_results(self, results):
        """Handle fetched results with genre data"""
        self.progress_bar.setVisible(False)
        if not results:
            QMessageBox.information(self, "No Results", "No results found with posters and synopses.")
            return

        if len(results) == 1:
            self.process_selected_result(results[0])
        else:
            dialog = ResultSelectionDialog(results, self)
            if dialog.exec() == QDialog.DialogCode.Accepted and dialog.selected_result:
                self.process_selected_result(dialog.selected_result)

    def process_selected_result(self, result):
        """Process the selected result with genre support"""
        if result.get('year'):
            self.year_edit.setText(str(result['year']))
        if result.get('synopsis'):
            self.synopsis_edit.setPlainText(str(result['synopsis']))
        if result.get('genre'):
            self.genre_display.setText(result['genre'])

        poster_url = result.get('poster_url')
        if poster_url:
            self.download_and_save_poster(poster_url, result.get('api_id'), result.get('source'))

    def download_and_save_poster(self, poster_url, api_id, source):
        """Download poster from URL and save to cache"""
        try:
            response = requests.get(poster_url, timeout=10)
            if response.status_code == 200:
                os.makedirs(Config.CACHE_DIR, exist_ok=True)
                
                poster_filename = f"media_{self.current_id}.jpg" if self.current_id else f"{source}_{api_id}.jpg"
                poster_path = os.path.join(Config.CACHE_DIR, poster_filename)

                if ImageHandler.resize_and_save_image(response.content, poster_path):
                    self.current_poster_path = poster_path
                    self.load_poster(poster_path)

                    if self.current_id:
                        try:
                            conn = self.db_manager.get_connection()
                            conn.execute("UPDATE media SET poster_path=? WHERE id=?", (poster_path, self.current_id))
                            conn.commit()
                            conn.close()
                        except Exception as e:
                            print(f"Error updating database with poster path: {e}")
                    QMessageBox.information(self, "Success", "Media data fetched successfully!")
                else:
                    QMessageBox.warning(self, "Download Error", "Failed to process poster image.")
            else:
                QMessageBox.warning(self, "Download Error", "Failed to download poster image.")
        except Exception as e:
            QMessageBox.warning(self, "Download Error", f"Error downloading poster: {str(e)}")

    def load_poster(self, poster_path):
        """Load poster from cached path with fallback handling"""
        if poster_path and os.path.exists(poster_path):
            try:
                pixmap = QPixmap(poster_path)
                if not pixmap.isNull():
                    self.poster_label.setPixmap(
                        pixmap.scaled(300, 400, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                    )
                    return
            except Exception as e:
                print(f"Error loading poster: {e}")
        
        self.poster_label.clear()
        self.poster_label.setText("No poster available")

    def on_fetch_error(self, error_message):
        self.progress_bar.setVisible(False)
        self.fetch_button.setEnabled(True)
        QMessageBox.warning(self, "Fetch Error", error_message)

    def load_selected_media(self):
        """
        Load selected media data into the form.
        *** THIS IS THE CORRECT, FIXED VERSION ***
        """
        selected_items = self.media_list.selectedItems()
        if len(selected_items) != 1:
            if len(selected_items) == 0: self.clear_form()
            else:
                self.add_button.setEnabled(True)
                self.update_button.setEnabled(False)
            return

        item = selected_items[0]
        media_id = item.data(Qt.ItemDataRole.UserRole)

        conn = self.db_manager.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, title, year, type, status, location, notes, poster_path, synopsis, genre
            FROM media WHERE id=?
        ''', (media_id,))
        media = cursor.fetchone()

        if media:
            self.current_id = media[0]
            self.title_edit.setText(str(media[1]) if media[1] else '')
            self.year_edit.setText(str(media[2]) if media[2] else '')
            self.type_combo.setCurrentText(str(media[3]) if media[3] else 'movie')
            self.status_combo.setCurrentText(str(media[4]) if media[4] else 'To-Watch')
            self.location_edit.setText(str(media[5]) if media[5] else '')
            self.notes_edit.setPlainText(str(media[6]) if media[6] else '')
            
            self.current_poster_path = media[7]
            self.load_poster(media[7])
            
            self.synopsis_edit.setPlainText(str(media[8]) if media[8] else '')

            # --- FIXED GENRE LOGIC ---
            # Fetch genres from the correct normalized tables
            cursor.execute('''
                SELECT g.name FROM genres g
                JOIN media_genres mg ON g.id = mg.genre_id
                WHERE mg.media_id = ?
            ''', (self.current_id,))
            
            genres_list = [row[0] for row in cursor.fetchall()]
            
            if genres_list:
                self.genre_display.setText(', '.join(genres_list))
            else:
                # Fallback to the old denormalized column if no genres are linked
                genre_value = media[9]
                self.genre_display.setText(str(genre_value) if (genre_value and genre_value.strip()) else "No genres available")
            # --- END FIXED GENRE LOGIC ---

            self.add_button.setEnabled(False)
            self.update_button.setEnabled(True)
        
        conn.close()

    def clear_form(self):
        self.current_id = None
        self.title_edit.clear()
        self.year_edit.clear()
        self.type_combo.setCurrentIndex(0)
        self.status_combo.setCurrentIndex(0)
        self.location_edit.clear()
        self.notes_edit.clear()
        self.synopsis_edit.clear()
        self.genre_display.setText("No genres available")
        self.poster_label.clear()
        self.poster_label.setText("No poster available")
        self.add_button.setEnabled(True)
        self.update_button.setEnabled(False)

    def clear_selection(self):
        self.media_list.clearSelection()
        self.clear_form()

    def update_media(self):
        if not self.current_id:
            return

        title = self.title_edit.text().strip()
        if not title:
            QMessageBox.warning(self, "Warning", "Title is required!")
            return

        year = self.year_edit.text().strip()
        if year and not year.isdigit():
            QMessageBox.warning(self, "Warning", "Year must be a number!")
            return

        try:
            conn = self.db_manager.get_connection()
            cursor = conn.cursor()
            
            # Note: We do NOT update the 'genre' column here.
            # It only gets updated during a 'Fetch Data' operation.
            # Manual genre editing would require a different UI.
            cursor.execute('''
                UPDATE media SET title=?, year=?, type=?, status=?, location=?, notes=?, poster_path=?, synopsis=?
                WHERE id=?
            ''', (
                title, year, self.type_combo.currentText(),
                self.status_combo.currentText(), self.location_edit.text(),
                self.notes_edit.toPlainText(), self.current_poster_path,
                self.synopsis_edit.toPlainText(), self.current_id
            ))
            conn.commit()
            conn.close()
            
            self.load_media()
            QMessageBox.information(self, "Success", "Media updated successfully!")
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "Error", "A media item with this title already exists!")
        except Exception as e:
            QMessageBox.critical(self, "Database Error", f"Failed to update media: {str(e)}")

    def delete_media(self):
        selected_items = self.media_list.selectedItems()
        if not selected_items:
            QMessageBox.warning(self, "Warning", "Please select items to delete!")
            return

        reply = QMessageBox.question(self, "Confirm Delete",
                                     f"Are you sure you want to delete {len(selected_items)} item(s)?",
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes:
            return

        conn = self.db_manager.get_connection()
        cursor = conn.cursor()
        
        ids_to_delete = [item.data(Qt.ItemDataRole.UserRole) for item in selected_items]
        
        for media_id in ids_to_delete:
            cursor.execute("SELECT poster_path FROM media WHERE id=?", (media_id,))
            result = cursor.fetchone()
            if result and result[0] and os.path.exists(result[0]):
                try:
                    os.remove(result[0])
                except Exception as e:
                    print(f"Error deleting poster file: {e}")
            
            cursor.execute("DELETE FROM media WHERE id=?", (media_id,))

        conn.commit()
        conn.close()
        
        self.clear_form()
        self.load_media()

    def bulk_fetch_data(self):
        """Bulk fetch data for multiple selected items"""
        selected_items = self.media_list.selectedItems()
        if not selected_items:
            QMessageBox.warning(self, "Warning", "Please select items to fetch data for!")
            return

        media_items = []
        conn = self.db_manager.get_connection()
        cursor = conn.cursor()
        for item in selected_items:
            media_id = item.data(Qt.ItemDataRole.UserRole)
            cursor.execute("SELECT title, type FROM media WHERE id=?", (media_id,))
            result = cursor.fetchone()
            if result:
                media_items.append((media_id, result[0], result[1]))
        conn.close()

        if not media_items:
            QMessageBox.warning(self, "Warning", "No valid media items selected!")
            return

        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_label.setText("Starting bulk fetch...")
        self.bulk_fetch_button.setEnabled(False)

        self.bulk_worker = BulkFetchThread(media_items)
        self.bulk_worker.progress.connect(self.on_bulk_fetch_progress)
        self.bulk_worker.item_completed.connect(self.on_bulk_fetch_item_completed)
        self.bulk_worker.finished.connect(self.on_bulk_fetch_finished)
        self.workers.append(self.bulk_worker)
        self.bulk_worker.start()

    def on_bulk_fetch_progress(self, progress, status):
        self.progress_bar.setValue(progress)
        self.status_label.setText(status)

    def on_bulk_fetch_item_completed(self, title, success, message):
        status = "✓" if success else "✗"
        display_message = f"{status} {title}: {message}"
        
        current_text = self.status_label.text()
        if "Starting bulk fetch" in current_text or "Fetching:" in current_text:
            self.status_label.setText(display_message)
        else:
            self.status_label.setText(f"{current_text}\n{display_message}")

    def on_bulk_fetch_finished(self):
        self.progress_bar.setVisible(False)
        self.bulk_fetch_button.setEnabled(True)
        self.load_media()
        
        if self.current_id:
            self.refresh_current_media_display()

        QMessageBox.information(self, "Bulk Fetch Complete", "Bulk fetch operation finished!")

    def refresh_current_media_display(self):
        """Refresh the currently selected media item in the form"""
        if not self.current_id:
            return
        
        try:
            conn = self.db_manager.get_connection()
            cursor = conn.cursor()
            cursor.execute('''
                SELECT poster_path, synopsis, genre
                FROM media WHERE id=?
            ''', (self.current_id,))
            media = cursor.fetchone()
            
            if media:
                poster_path, synopsis_value, genre_value = media
                
                # Fetch real genres
                cursor.execute('''
                    SELECT g.name FROM genres g
                    JOIN media_genres mg ON g.id = mg.genre_id
                    WHERE mg.media_id = ?
                ''', (self.current_id,))
                genres_list = [row[0] for row in cursor.fetchall()]

                if genres_list:
                    self.genre_display.setText(', '.join(genres_list))
                else:
                    self.genre_display.setText(str(genre_value) if (genre_value and genre_value.strip()) else "No genres available")

                if synopsis_value and synopsis_value != self.synopsis_edit.toPlainText():
                    self.synopsis_edit.setPlainText(str(synopsis_value))
                if poster_path and poster_path != self.current_poster_path:
                    self.current_poster_path = poster_path
                    self.load_poster(poster_path)
            
            conn.close()
        except Exception as e:
            print(f"Error refreshing current media display: {e}")

    def open_bulk_add(self):
        # Pass the db_manager instance to the dialog
        dialog = BulkAddDialog(self.db_manager, self)
        dialog.exec()
        self.load_media()

    def create_backup(self):
        success, message = BackupManager.create_backup()
        QMessageBox.information(self, "Backup", message)

    def export_to_json(self):
        success, message = BackupManager.export_to_json()
        QMessageBox.information(self, "Export", message)

    def cleanup_cache(self):
        try:
            ImageHandler.cleanup_cache()
            QMessageBox.information(self, "Cache Cleanup", "Cache cleanup completed!")
        except Exception as e:
            QMessageBox.warning(self, "Cache Cleanup Error", f"Error cleaning cache: {str(e)}")

    def closeEvent(self, event):
        """Handle application shutdown"""
        for worker in self.workers:
            if worker.isRunning():
                worker.quit()
                worker.wait(5000)
        event.accept()