import requests
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QGroupBox, QLineEdit, QComboBox,
                             QListWidget, QPushButton, QTextEdit, QMessageBox,
                             QHBoxLayout, QLabel, QDialogButtonBox, QListWidgetItem, 
                             QCheckBox)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIntValidator, QPixmap
from database import DatabaseManager
from workers import PosterPreviewThread

# ==================== ADVANCED FILTER DIALOG ====================
class AdvancedFilterDialog(QDialog):
    def __init__(self, db_manager: DatabaseManager, current_filters: dict, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.current_filters = current_filters
        self.setup_ui()
        self.load_filter_options()

    def setup_ui(self):
        self.setWindowTitle("Advanced Filters")
        self.setModal(True)
        self.resize(400, 500)

        layout = QVBoxLayout()

        type_group = QGroupBox("Media Types")
        type_layout = QVBoxLayout()
        self.movie_check = QCheckBox("Movies")
        self.series_check = QCheckBox("TV Series")
        self.anime_check = QCheckBox("Anime")
        type_layout.addWidget(self.movie_check)
        type_layout.addWidget(self.series_check)
        type_layout.addWidget(self.anime_check)
        type_group.setLayout(type_layout)
        layout.addWidget(type_group)

        status_group = QGroupBox("Status")
        status_layout = QVBoxLayout()
        self.towatch_check = QCheckBox("To-Watch")
        self.watching_check = QCheckBox("Watching")
        self.watched_check = QCheckBox("Watched")
        status_layout.addWidget(self.towatch_check)
        status_layout.addWidget(self.watching_check)
        status_layout.addWidget(self.watched_check)
        status_group.setLayout(status_layout)
        layout.addWidget(status_group)

        genre_group = QGroupBox("Genres")
        genre_layout = QVBoxLayout()
        self.genre_list = QListWidget()
        self.genre_list.setSelectionMode(QListWidget.SelectionMode.MultiSelection)
        genre_layout.addWidget(self.genre_list)
        genre_group.setLayout(genre_layout)
        layout.addWidget(genre_group)

        year_group = QGroupBox("Year Range")
        year_layout = QHBoxLayout()
        year_layout.addWidget(QLabel("From:"))
        self.start_year_edit = QLineEdit()
        self.start_year_edit.setPlaceholderText("1990")
        self.start_year_edit.setValidator(QIntValidator(1800, 2030))
        year_layout.addWidget(self.start_year_edit)
        year_layout.addWidget(QLabel("To:"))
        self.end_year_edit = QLineEdit()
        self.end_year_edit.setPlaceholderText("2024")
        self.end_year_edit.setValidator(QIntValidator(1800, 2030))
        year_layout.addWidget(self.end_year_edit)
        year_group.setLayout(year_layout)
        layout.addWidget(year_group)

        button_layout = QHBoxLayout()
        self.apply_button = QPushButton("Apply Filters")
        self.apply_button.clicked.connect(self.apply_filters)
        self.clear_button = QPushButton("Clear All")
        self.clear_button.clicked.connect(self.clear_filters)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        button_layout.addWidget(self.apply_button)
        button_layout.addWidget(self.clear_button)
        button_layout.addWidget(self.cancel_button)
        layout.addLayout(button_layout)

        self.setLayout(layout)

    def load_filter_options(self):
        """Load available filter options"""
        genres = self.db_manager.get_all_genres()
        self.genre_list.clear()
        self.genre_list.addItems(genres)
        self.apply_current_filters()

    def apply_current_filters(self):
        """Apply current filter states to UI"""
        filters = self.current_filters
        self.movie_check.setChecked('movie' in filters.get('media_types', []))
        self.series_check.setChecked('series' in filters.get('media_types', []))
        self.anime_check.setChecked('anime' in filters.get('media_types', []))
        self.towatch_check.setChecked('To-Watch' in filters.get('statuses', []))
        self.watching_check.setChecked('Watching' in filters.get('statuses', []))
        self.watched_check.setChecked('Watched' in filters.get('statuses', []))

        selected_genres = filters.get('genres', [])
        for i in range(self.genre_list.count()):
            item = self.genre_list.item(i)
            if item.text() in selected_genres:
                item.setSelected(True)

        if filters.get('year_range'):
            start_year, end_year = filters['year_range']
            self.start_year_edit.setText(str(start_year))
            self.end_year_edit.setText(str(end_year))

    def get_selected_filters(self):
        """Get selected filters from UI"""
        filters = {'media_types': [], 'statuses': [], 'genres': [], 'year_range': None}
        if self.movie_check.isChecked(): filters['media_types'].append('movie')
        if self.series_check.isChecked(): filters['media_types'].append('series')
        if self.anime_check.isChecked(): filters['media_types'].append('anime')
        if self.towatch_check.isChecked(): filters['statuses'].append('To-Watch')
        if self.watching_check.isChecked(): filters['statuses'].append('Watching')
        if self.watched_check.isChecked(): filters['statuses'].append('Watched')
        filters['genres'] = [item.text() for item in self.genre_list.selectedItems()]
        start_year = self.start_year_edit.text().strip()
        end_year = self.end_year_edit.text().strip()
        if start_year and end_year:
            filters['year_range'] = (start_year, end_year)
        return filters

    def apply_filters(self):
        self.selected_filters = self.get_selected_filters()
        self.accept()

    def clear_filters(self):
        self.movie_check.setChecked(False)
        self.series_check.setChecked(False)
        self.anime_check.setChecked(False)
        self.towatch_check.setChecked(False)
        self.watching_check.setChecked(False)
        self.watched_check.setChecked(False)
        self.genre_list.clearSelection()
        self.start_year_edit.clear()
        self.end_year_edit.clear()

# ==================== BULK ADD DIALOG ====================
class BulkAddDialog(QDialog):
    def __init__(self, db_manager: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.setup_ui()

    def setup_ui(self):
        self.setWindowTitle("Bulk Add Media")
        self.setModal(True)
        self.resize(500, 400)
        layout = QVBoxLayout()
        instructions = QLabel("Enter titles (one per line):")
        layout.addWidget(instructions)
        self.text_edit = QTextEdit()
        self.text_edit.setPlaceholderText("Enter one title per line...\nExample:\nThe Matrix\nInception\nAttack on Titan")
        layout.addWidget(self.text_edit)
        type_layout = QHBoxLayout()
        type_layout.addWidget(QLabel("Type:"))
        self.type_combo = QComboBox()
        self.type_combo.addItems(['movie', 'series', 'anime'])
        type_layout.addWidget(self.type_combo)
        type_layout.addStretch()
        layout.addLayout(type_layout)
        button_layout = QHBoxLayout()
        self.add_button = QPushButton("Add All")
        self.add_button.clicked.connect(self.add_all)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        button_layout.addWidget(self.add_button)
        button_layout.addWidget(self.cancel_button)
        layout.addLayout(button_layout)
        self.setLayout(layout)

    def add_all(self):
        text = self.text_edit.toPlainText().strip()
        if not text:
            QMessageBox.warning(self, "Warning", "Please enter some titles.")
            return

        titles = [title.strip() for title in text.split('\n') if title.strip()]
        media_type = self.type_combo.currentText()
        
        conn = self.db_manager.get_connection()
        cursor = conn.cursor()
        added_count = 0
        for title in titles:
            try:
                cursor.execute(
                    'INSERT OR IGNORE INTO media (title, type, status) VALUES (?, ?, ?)',
                    (title, media_type, 'To-Watch')
                )
                if cursor.rowcount > 0:
                    added_count += 1
            except Exception as e:
                print(f"Error adding {title}: {e}")
        
        conn.commit()
        conn.close()
        
        self.accept()
        QMessageBox.information(self, "Success", f"Added {added_count} new media items!")

# ==================== RESULT SELECTION DIALOG ====================
class ResultSelectionDialog(QDialog):
    def __init__(self, results, parent=None):
        super().__init__(parent)
        self.results = results
        self.selected_result = None
        self.poster_thread = None
        self.setup_ui()

    def setup_ui(self):
        self.setWindowTitle("Select Media Result")
        self.setModal(True)
        self.resize(700, 500)
        layout = QVBoxLayout()
        instructions = QLabel("Multiple results found. Please select one:")
        layout.addWidget(instructions)
        content_layout = QHBoxLayout()
        self.results_list = QListWidget()
        self.results_list.currentItemChanged.connect(self.on_selection_changed)
        content_layout.addWidget(self.results_list)
        preview_layout = QVBoxLayout()
        self.poster_preview = QLabel()
        self.poster_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.poster_preview.setMinimumSize(200, 300)
        self.poster_preview.setStyleSheet("border: 1px solid gray;")
        self.poster_preview.setText("Select an item to preview")
        preview_layout.addWidget(self.poster_preview)
        preview_layout.addWidget(QLabel("Synopsis:"))
        self.synopsis_preview = QTextEdit()
        self.synopsis_preview.setReadOnly(True)
        self.synopsis_preview.setMaximumHeight(150)
        preview_layout.addWidget(self.synopsis_preview)
        self.year_label = QLabel("Year: ")
        preview_layout.addWidget(self.year_label)
        self.media_type_label = QLabel("Type: ")
        preview_layout.addWidget(self.media_type_label)
        self.genre_label = QLabel("Genres: ")
        preview_layout.addWidget(self.genre_label)
        content_layout.addLayout(preview_layout)
        layout.addLayout(content_layout)
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(self.accept_selection)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
        self.setLayout(layout)
        self.populate_results()

    def populate_results(self):
        for i, result in enumerate(self.results):
            title = result.get('title', 'Unknown Title')
            year = result.get('year', 'Unknown Year')
            media_type = result.get('media_type', 'Unknown')
            genre = result.get('genre', 'No genres')
            item_text = f"{title} ({year}) - {media_type} - [{genre}]"
            item = QListWidgetItem(item_text)
            item.setData(Qt.ItemDataRole.UserRole, i)
            self.results_list.addItem(item)
        if self.results_list.count() > 0:
            self.results_list.setCurrentRow(0)

    def on_selection_changed(self, current, previous):
        if not current:
            return
        
        result_index = current.data(Qt.ItemDataRole.UserRole)
        result = self.results[result_index]

        self.synopsis_preview.setPlainText(result.get('synopsis', 'No synopsis available'))
        self.year_label.setText(f"Year: {result.get('year', 'Unknown')}")
        self.media_type_label.setText(f"Type: {result.get('media_type', 'Unknown')}")
        self.genre_label.setText(f"Genres: {result.get('genre', 'No genres available')}")

        poster_url = result.get('poster_url')
        if poster_url:
            self.poster_preview.setText("Loading poster...")
            if self.poster_thread:
                self.poster_thread.quit()
                self.poster_thread.wait()
            
            self.poster_thread = PosterPreviewThread(poster_url)
            self.poster_thread.finished.connect(self.on_poster_loaded)
            self.poster_thread.start()
        else:
            self.poster_preview.clear()
            self.poster_preview.setText("No poster available")
    
    def on_poster_loaded(self, pixmap):
        if not pixmap.isNull():
            self.poster_preview.setPixmap(
                pixmap.scaled(200, 300, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        else:
            self.poster_preview.setText("No poster available")
    
    def accept_selection(self):
        current_item = self.results_list.currentItem()
        if not current_item:
            QMessageBox.warning(self, "Selection Required", "Please select a result.")
            return
        
        result_index = current_item.data(Qt.ItemDataRole.UserRole)
        self.selected_result = self.results[result_index]
        self.accept()