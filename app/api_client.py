"""HTTP client for the word-api and hanzi-api endpoints."""
import time
import urllib.parse
from typing import Dict, List, Optional

import requests


class WordApiClient:
    DEFAULT_BASE_URL = "http://localhost:7998"
    PING_TIMEOUT = 2

    def __init__(self, base_url: Optional[str] = None, timeout: float = 5):
        self.base_url = base_url or self.DEFAULT_BASE_URL
        self.timeout = timeout

    def set_base_url(self, base_url: str) -> None:
        """Point at another word-api (the "Servidor" field in the header)."""
        self.base_url = base_url.rstrip("/")

    def ping(self) -> bool:
        """True when the word-api answers its health check."""
        try:
            r = requests.get(f"{self.base_url}/word-api/health",
                             timeout=self.PING_TIMEOUT)
            return r.status_code == 200
        except requests.exceptions.RequestException:
            return False

    def _quote(self, term: str) -> str:
        return urllib.parse.quote(term, safe='')

    def fetch_word_info(self, word: str) -> Optional[Dict]:
        url = f"{self.base_url}/word-api/{self._quote(word)}"
        print(f"Fetching word info for: {word} from {url}")
        try:
            # count=false: visim only displays words, so its reads must not
            # bump the server's `calls` counter.
            r = requests.get(url, params={"count": "false"}, timeout=self.timeout)
            r.raise_for_status()
            return r.json()
        except requests.exceptions.HTTPError as e:
            status = e.response.status_code if e.response is not None else 'unknown'
            body = e.response.text[:200] if e.response is not None else ''
            print(f"HTTPError em word-api para {word} — status {status}; corpo: {body}")
            return None
        except (requests.exceptions.RequestException, ValueError) as e:
            print(f"Error fetching data for word {word}: {e}")
            return None

    def register_correct(self, word: str, amount: int = 1) -> Optional[Dict]:
        """Add correct answers to the word; the updated word, or None on failure.

        The server also raises confidence_level when the new total reaches a
        milestone, so the response carries both.
        """
        url = f"{self.base_url}/word-api/{self._quote(word)}/correct"
        try:
            r = requests.post(url, json={"amount": amount}, timeout=self.timeout)
            r.raise_for_status()
            return r.json()
        except (requests.exceptions.RequestException, ValueError) as e:
            print(f"Error registering {amount} correct answer(s) for word {word}: {e}")
            return None

    def update_word(self, word: str, fields: Dict) -> Optional[Dict]:
        """Change only the given fields; the updated word, or None on failure."""
        url = f"{self.base_url}/word-api/{self._quote(word)}"
        try:
            r = requests.patch(url, json=fields, timeout=self.timeout)
            r.raise_for_status()
            return r.json()
        except (requests.exceptions.RequestException, ValueError) as e:
            print(f"Error updating {sorted(fields)} for word {word}: {e}")
            return None

    def search(self, query: str) -> List[Dict]:
        """Search words by character, pinyin or translation term."""
        url = f"{self.base_url}/word-api/search?q={self._quote(query)}"
        print(f"Searching words for: {query} from {url}")
        try:
            r = requests.get(url, timeout=self.timeout)
            r.raise_for_status()
            return r.json()
        except (requests.exceptions.RequestException, ValueError) as e:
            print(f"Error searching for {query}: {e}")
            return []

    def fetch_character_info(self, character: str) -> Optional[Dict]:
        encoded = self._quote(character)
        url = f"{self.base_url}/hanzi-api/hanzi/{encoded}"
        print(f"Fetching character info for: {character} from {url}")
        try:
            r = requests.get(url, timeout=self.timeout)

            if r.status_code == 404:
                print(f"Character {character} not found — creating via POST")
                data = self._create_character(character)
                # POST already triggers enrichment; return empty data immediately.
                return data

            r.raise_for_status()
            data = r.json()

            if not data.get('meaning') or not data.get('decomposition'):
                print(f"Character {character} needs enrichment - calling enrich endpoint")
                try:
                    enrich_url = f"{self.base_url}/hanzi-api/hanzi/{encoded}/enrich"
                    requests.put(enrich_url, timeout=10).raise_for_status()
                    # Enrich is async on the server; poll until data is ready.
                    for delay in (0.5, 1.0, 2.0, 3.0):
                        time.sleep(delay)
                        r2 = requests.get(url, timeout=self.timeout)
                        r2.raise_for_status()
                        data = r2.json()
                        if data.get('meaning') or data.get('decomposition'):
                            print(f"Enrich ready for {character} after {delay}s")
                            break
                    else:
                        print(f"Enrich still pending for {character} after retries")
                except requests.exceptions.RequestException as e:
                    print(f"Error enriching character {character}: {e}")
            return data
        except (requests.exceptions.RequestException, ValueError) as e:
            print(f"Error fetching data for character {character}: {e}")
            return None

    def _create_character(self, character: str) -> Optional[Dict]:
        url = f"{self.base_url}/hanzi-api/hanzi"
        try:
            r = requests.post(url, json={"character": character, "frequency": 0},
                              timeout=self.timeout)
            r.raise_for_status()
            print(f"Character {character} created (enrichment triggered by server)")
            return r.json()
        except (requests.exceptions.RequestException, ValueError) as e:
            print(f"Error creating character {character}: {e}")
            return None
