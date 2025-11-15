import requests
from config import Config

class TMDBClient:
    def __init__(self):
        self.api_key = Config.TMDB_API_KEY
        if not self.api_key:
            raise ValueError("TMDB_API_KEY not found. Please check your config.json")
            
        self.base_url = "https://api.themoviedb.org/3"
        self.session = requests.Session()

    def search_media(self, title, media_type):
        """Search for media on TMDB"""
        try:
            search_type = 'movie' if media_type == 'movie' else 'tv'

            url = f"{self.base_url}/search/{search_type}"
            params = {
                'api_key': self.api_key,
                'query': title,
                'language': 'en-US',
                'page': 1
            }

            response = self.session.get(url, params=params, timeout=10)
            response.raise_for_status()

            return response.json().get('results', [])

        except requests.exceptions.RequestException as e:
            raise Exception(f"TMDB API error: {str(e)}")

    def get_media_details(self, media_id, media_type):
        """Get detailed information for specific media"""
        try:
            url = f"{self.base_url}/{media_type}/{media_id}"
            params = {
                'api_key': self.api_key,
                'language': 'en-US'
            }

            response = self.session.get(url, params=params, timeout=10)
            response.raise_for_status()

            return response.json()

        except requests.exceptions.RequestException as e:
            raise Exception(f"TMDB details error: {str(e)}")