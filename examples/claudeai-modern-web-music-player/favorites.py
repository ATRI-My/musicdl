'''
Function:
    Persistent favorites for the web player.

    Search results hold a short-lived token and a resolved download URL, both of
    which die on restart / LRU eviction. So a favorite stores metadata plus the
    per-source identifiers, and is re-resolved by searching the same source when
    the user presses play. Multiple sources for the same song are merged under a
    single favorite so playback can fall back between them.

Author:
    Built on top of CharlesPikachu/musicdl.
'''
import copy
import difflib
import json
import os
import re
import sys
import threading
import time
import unicodedata
import uuid


def normalize_text(value):
    '''Lowercase, NFKC-normalize and strip whitespace/punctuation for matching.'''
    text = unicodedata.normalize('NFKC', str(value or '')).lower()
    return re.sub(r'[\W_]+', '', text, flags=re.UNICODE)


def first_singer(value):
    text = str(value or '')
    for sep in ('&', '/', ',', ';', '、', '|'):
        text = text.split(sep)[0]
    return text.strip()


def favorite_key(song_name, singers):
    return f'{normalize_text(song_name)}|{normalize_text(first_singer(singers))}'


def duration_seconds(value):
    if value is None or value == '':
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    try:
        parts = text.split(':')
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        return float(text)
    except Exception:
        return None


def score_candidate(song_info, song_name, singers, duration=None, identifier=None):
    '''How likely `song_info` is the favorited track. >= 70 is accepted.'''
    name = normalize_text(getattr(song_info, 'song_name', ''))
    singer = normalize_text(first_singer(getattr(song_info, 'singers', '')))
    target_name = normalize_text(song_name)
    target_singer = normalize_text(first_singer(singers))
    score = 0

    current_identifier = str(getattr(song_info, 'identifier', '') or '')
    if identifier and current_identifier and current_identifier == str(identifier):
        score += 100

    if target_name and name:
        if name == target_name:
            score += 50
        elif target_name in name or name in target_name:
            score += 25
        else:
            ratio = difflib.SequenceMatcher(None, name, target_name).ratio()
            if ratio >= 0.85:
                score += 20
            elif ratio >= 0.7:
                score += 10

    if target_singer and singer:
        if singer == target_singer:
            score += 35
        elif target_singer in singer or singer in target_singer:
            score += 20
        else:
            target_tokens = set(re.findall(r'[a-z0-9]+', target_singer))
            singer_tokens = set(re.findall(r'[a-z0-9]+', singer))
            if target_tokens & singer_tokens:
                score += 10
    elif not target_singer and target_name and name == target_name:
        score += 20

    current_duration = duration_seconds(getattr(song_info, 'duration', None))
    target_duration = duration_seconds(duration)
    if current_duration and target_duration:
        diff = abs(current_duration - target_duration)
        if diff <= 3:
            score += 10
        elif diff <= 10:
            score += 5

    return score


class FavoriteStore:
    '''Thread-safe, atomically-written favorites persisted to JSON.'''

    def __init__(self, path, max_items=2000):
        self.path = path
        self.max_items = max(1, int(max_items))
        self._lock = threading.RLock()
        self._items = {}
        self._load()

    def _load(self):
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, 'r', encoding='utf-8') as fp:
                data = json.load(fp)
            items = data.get('items', []) if isinstance(data, dict) else data
            if not isinstance(items, list):
                return
            for item in items:
                if isinstance(item, dict) and item.get('id') and item.get('key'):
                    self._items[item['id']] = item
        except Exception as err:
            print(f'[favorites] failed to read {self.path}: {err}', file=sys.stderr, flush=True)

    def _save_locked(self):
        tmp = f'{self.path}.tmp'
        payload = {
            'version': 1,
            'items': sorted(self._items.values(),
                            key=lambda x: x.get('created_at', 0), reverse=True),
        }
        with open(tmp, 'w', encoding='utf-8') as fp:
            json.dump(payload, fp, ensure_ascii=False, indent=2)
            fp.write('\n')
        os.replace(tmp, self.path)

    def list(self):
        with self._lock:
            return copy.deepcopy(sorted(
                self._items.values(), key=lambda x: x.get('created_at', 0), reverse=True))

    def get(self, favorite_id):
        with self._lock:
            item = self._items.get(favorite_id)
            return copy.deepcopy(item) if item is not None else None

    def add(self, key, song_name, singers, album, duration, source, source_meta):
        with self._lock:
            existing = next((it for it in self._items.values() if it.get('key') == key), None)
            now = time.time()
            if existing is not None:
                existing.setdefault('sources', {})[source] = source_meta
                existing['last_source'] = source
                existing['updated_at'] = now
                if not existing.get('album') and album:
                    existing['album'] = album
                if not existing.get('duration') and duration:
                    existing['duration'] = duration
                item, created = existing, False
            else:
                item = {
                    'id': f'fav_{uuid.uuid4().hex[:12]}',
                    'key': key,
                    'song_name': song_name,
                    'singers': singers,
                    'album': album,
                    'duration': duration,
                    'created_at': now,
                    'updated_at': now,
                    'last_source': source,
                    'sources': {source: source_meta},
                }
                self._items[item['id']] = item
                created = True
                if len(self._items) > self.max_items:
                    oldest = min(self._items.values(), key=lambda x: x.get('created_at', 0))
                    self._items.pop(oldest['id'], None)
            self._save_locked()
            return copy.deepcopy(item), created

    def remove(self, favorite_id):
        with self._lock:
            item = self._items.pop(favorite_id, None)
            if item is None:
                return False
            self._save_locked()
            return True

    def update_source(self, favorite_id, source, source_meta):
        with self._lock:
            item = self._items.get(favorite_id)
            if item is None:
                return None
            item.setdefault('sources', {})[source] = source_meta
            item['last_source'] = source
            item['updated_at'] = time.time()
            if source_meta.get('album') and not item.get('album'):
                item['album'] = source_meta['album']
            if source_meta.get('duration') and not item.get('duration'):
                item['duration'] = source_meta['duration']
            self._save_locked()
            return copy.deepcopy(item)

    def set_resolve_keyword(self, favorite_id, keyword):
        with self._lock:
            item = self._items.get(favorite_id)
            if item is None:
                return None
            keyword = str(keyword or '').strip()
            if keyword:
                item['resolve_keyword'] = keyword
            else:
                item.pop('resolve_keyword', None)
            item['updated_at'] = time.time()
            self._save_locked()
            return copy.deepcopy(item)
