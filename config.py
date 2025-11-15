import json
import os
from pathlib import Path

def load_app_config():
    """Loads the config.json file."""
    config_path = 'config.json'
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"{config_path} not found. Please create it.")
    
    with open(config_path, 'r') as f:
        return json.load(f)

# Load the config
try:
    _app_config = load_app_config()
except Exception as e:
    print(f"FATAL ERROR loading config.json: {e}")
    exit(1)

class Config:
    """
    Holds all static configuration for the application.
    """
    # API Keys
    TMDB_API_KEY = _app_config.get("TMDB_API_KEY")

    # Database
    DATABASE_NAME = 'my_movie_library.db'
    
    # Paths
    CACHE_DIR = 'poster_cache'
    BACKUP_DIR = 'backups'
    
    # Settings
    MAX_CACHE_SIZE_MB = 500
    POSTER_MAX_SIZE = (500, 750) # W, H

    # Constants
    MEDIA_TYPES = ['movie', 'series', 'anime']
    STATUSES = ['To-Watch', 'Watching', 'Watched']