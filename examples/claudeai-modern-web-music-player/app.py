'''
Function:
    A modern web-based music search / download / player powered by musicdl.

    The hard, slow part of musicdl is search: for every track it resolves the real
    audio URL (network round-trips), which is why a naive blocking call feels frozen.
    This server never blocks on that. It drives musicdl's per-result `_search` itself,
    watches the shared result list grow, and streams every track to the browser the
    instant it is resolved (Server-Sent Events). A per-source watchdog abandons any
    source that hangs, so one stuck platform can never freeze the whole UI.

Author:
    Built on top of CharlesPikachu/musicdl.
'''
import os
import re
import sys
import time
import uuid
import json
import queue
import inspect
import threading
import collections
from urllib.parse import urlparse
import requests
from flask import Flask, request, Response, jsonify, send_from_directory, stream_with_context

# A local system proxy (e.g. Clash/V2Ray) often performs TLS interception whose
# certificate is not trusted, which makes every musicdl request fail with
# CERTIFICATE_VERIFY_FAILED. The music platforms are reachable directly from
# mainland China, so bypass the system proxy by default. Set MUSICDL_USE_PROXY=1
# to keep using the OS proxy instead.
if os.environ.get('MUSICDL_USE_PROXY') not in ('1', 'true', 'True', 'yes', 'on'):
    os.environ['NO_PROXY'] = '*'
    os.environ['no_proxy'] = '*'

try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass

# musicdl's internal requests never pass verify=False, so behind a TLS-
# intercepting proxy (Clash / corporate MITM) even NO_PROXY does not help and
# every search dies with CERTIFICATE_VERIFY_FAILED. This local tool already
# uses verify=False for its own audio/cover proxies, so match that behaviour
# process-wide. Set MUSICDL_VERIFY_SSL=1 to keep strict certificate checks.
if os.environ.get('MUSICDL_VERIFY_SSL', '0') not in ('1', 'true', 'True', 'yes', 'on'):
    _orig_session_request = requests.Session.request

    def _session_request_no_verify(self, *args, **kwargs):
        kwargs.setdefault('verify', False)
        return _orig_session_request(self, *args, **kwargs)

    requests.Session.request = _session_request_no_verify

from musicdl import musicdl
try:
    from musicdl import __version__ as MUSICDL_VERSION
except Exception:
    MUSICDL_VERSION = 'unknown'

from sources import (
    SOURCE_CATALOG, GROUP_ORDER, GROUP_META, ALL_SOURCE_IDS, DEFAULT_SOURCES,
    CREDENTIAL_HINTS, is_selectable, public_sources, public_credentials,
)
from favorites import (
    FavoriteStore, favorite_key, first_singer, score_candidate,
)


# ---------------------------------------------------------------------------
# configuration
# ---------------------------------------------------------------------------
HERE = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(HERE, 'static')
# Runtime data (cookies, favorites, downloads, musicdl work dirs) can be moved
# outside the app folder with MUSICDL_DATA_DIR; the portable build uses this so
# updating app/ never touches user data.
DATA_DIR = os.path.abspath(os.environ.get('MUSICDL_DATA_DIR') or HERE)
os.makedirs(DATA_DIR, exist_ok=True)
DOWNLOAD_DIR = os.path.join(DATA_DIR, 'downloads')
os.makedirs(DOWNLOAD_DIR, exist_ok=True)
FAVORITES_FILE = os.path.join(DATA_DIR, 'favorites.json')
COOKIES_FILE = os.path.join(DATA_DIR, 'cookies.json')
MAX_FAVORITES = int(os.environ.get('MUSICDL_MAX_FAVORITES', '2000'))

# The full catalog of clients and which of them this web player can actually
# search + play + download lives in sources.py. Only DEFAULT_SOURCES are on
# when the app starts; everything else is one click away in the source panel.
SOURCE_ORDER = ALL_SOURCE_IDS


# Configurable via environment so power users can tune without editing code.
SEARCH_SIZE_PER_SOURCE = int(os.environ.get('MUSICDL_SEARCH_SIZE', '8'))       # tracks to resolve per source
PER_SOURCE_TIMEOUT = int(os.environ.get('MUSICDL_SEARCH_TIMEOUT', '35'))      # seconds before a hanging source is abandoned
MAX_TRACKS = int(os.environ.get('MUSICDL_MAX_TRACKS', '1000'))                # in-memory resolved-track cap
MAX_DOWNLOADS = int(os.environ.get('MUSICDL_MAX_DOWNLOADS', '300'))           # in-memory download-record cap
RESULT_EXT_TO_MIME = {
    'mp3': 'audio/mpeg', 'flac': 'audio/flac', 'wav': 'audio/wav',
    'm4a': 'audio/mp4', 'aac': 'audio/aac', 'ape': 'audio/x-ape', 'ogg': 'audio/ogg',
}

# Optional per-source cookies for logged-in / VIP quality. Format (cookies.json):
#   { "QQMusicClient": "a=b; c=d", "MiguMusicClient": {"k": "v"} }
# A string (or a plain key/value dict) is applied to both search and download.
KNOWN_CFG_KEYS = {
    'default_search_cookies', 'default_download_cookies', 'default_parse_cookies',
    'search_size_per_source', 'work_dir', 'auto_set_proxies', 'max_retries',
    'quark_parser_config',
}


def load_cookies_cfg():
    '''Read cookies.json and return {source: musicdl_cfg_fragment}. Empty on absence.'''
    if not os.path.exists(COOKIES_FILE):
        return {}
    try:
        with open(COOKIES_FILE, 'r', encoding='utf-8') as fp:
            data = json.load(fp) or {}
    except Exception as err:
        print(f'[cookies] failed to read {COOKIES_FILE}: {err}', file=sys.stderr, flush=True)
        return {}
    result = {}
    for source, value in data.items():
        if source not in SOURCE_CATALOG or not value:
            continue
        if isinstance(value, str):
            result[source] = {'default_search_cookies': value, 'default_download_cookies': value}
        elif isinstance(value, dict):
            if any(k in KNOWN_CFG_KEYS for k in value):
                result[source] = dict(value)
            else:
                result[source] = {'default_search_cookies': value, 'default_download_cookies': value}
    return result


# ---------------------------------------------------------------------------
# musicdl client manager: one client per source, built lazily and isolated.
# A source that fails to initialise (e.g. TIDAL without cookies) only breaks
# itself; the rest of the search keeps working.
# ---------------------------------------------------------------------------
class SourceUnavailable(Exception):
    pass


class ClientManager:
    def __init__(self):
        self._lock = threading.Lock()
        self._clients = {}
        self._errors = {}

    def _build(self, source):
        cookie_cfg = load_cookies_cfg()
        entry = {'search_size_per_source': SEARCH_SIZE_PER_SOURCE, 'disable_print': True}
        entry.update(cookie_cfg.get(source, {}))
        # Keep musicdl runtime work dirs inside the app's data directory too.
        entry['work_dir'] = os.path.join(DATA_DIR, 'musicdl_outputs')
        os.makedirs(entry['work_dir'], exist_ok=True)
        mc = musicdl.MusicClient(music_sources=[source],
                                 init_music_clients_cfg={source: entry})
        return mc.music_clients[source]

    def reload(self):
        '''Drop cached clients so the next search rebuilds with fresh cookies.'''
        with self._lock:
            self._clients.clear()
            self._errors.clear()

    def client(self, source):
        with self._lock:
            if source in self._clients:
                return self._clients[source]
            if source in self._errors:
                raise SourceUnavailable(self._errors[source])
        try:
            client = self._build(source)
        except Exception as err:
            message = f'{source} 初始化失败: {err}'
            with self._lock:
                self._errors[source] = message
            raise SourceUnavailable(message)
        with self._lock:
            self._clients[source] = client
            self._errors.pop(source, None)
        return client


MANAGER = ClientManager()


# ---------------------------------------------------------------------------
# in-memory registry: token -> resolved track (so play/download need no re-search)
# ---------------------------------------------------------------------------
class TrackRegistry:
    '''Bounded LRU-ish registry so resolved tracks cannot grow memory forever.'''
    def __init__(self, max_tracks=MAX_TRACKS):
        self._lock = threading.Lock()
        self._tracks = collections.OrderedDict()
        self.max_tracks = max(1, int(max_tracks))

    def add(self, song_info, source, search_keyword=''):
        token = uuid.uuid4().hex[:16]
        client = MANAGER.client(source)
        headers = dict(getattr(client, 'default_download_headers', {}) or {})
        headers.update(dict(getattr(song_info, 'default_download_headers', {}) or {}))
        cookies = dict(getattr(client, 'default_download_cookies', {}) or {})
        cookies.update(dict(getattr(song_info, 'default_download_cookies', {}) or {}))
        with self._lock:
            self._tracks[token] = {
                'song_info': song_info,
                'source': source,
                'search_keyword': search_keyword or '',
                'headers': headers,
                'cookies': cookies,
            }
            self._tracks.move_to_end(token)
            while len(self._tracks) > self.max_tracks:
                self._tracks.popitem(last=False)
        return token

    def get(self, token):
        with self._lock:
            entry = self._tracks.get(token)
            if entry is not None:
                self._tracks.move_to_end(token)
            return entry


REGISTRY = TrackRegistry()
FAVORITES = FavoriteStore(FAVORITES_FILE, MAX_FAVORITES)


class _NullProgress:
    '''A no-op stand-in for rich.Progress so we can call musicdl's `_search`
    without rendering anything to a terminal.'''
    def add_task(self, *a, **k): return 0
    def update(self, *a, **k): pass
    def advance(self, *a, **k): pass
    def __getattr__(self, _): return lambda *a, **k: None


def _track_payload(song_info, token):
    '''Serialize a SongInfo into the minimal JSON the frontend needs.'''
    def s(v):
        return '' if v is None else str(v)
    ext = s(song_info.ext).lower().lstrip('.')
    return {
        'token': token,
        'favorite_key': favorite_key(song_info.song_name, song_info.singers),
        'source_id': s(song_info.source),
        'source': SOURCE_CATALOG.get(s(song_info.source), {}).get('short', s(song_info.source)),
        'source_label': SOURCE_CATALOG.get(s(song_info.source), {}).get('label', s(song_info.source)),
        'song_name': s(song_info.song_name) or '未知曲目',
        'singers': s(song_info.singers) or '未知艺人',
        'album': s(song_info.album),
        'ext': ext,
        'file_size': s(song_info.file_size),
        'duration': s(song_info.duration),
        'cover_url': s(song_info.cover_url),
        'has_lyric': bool(getattr(song_info, 'lyric', None)),
        'lossless': ext in {'flac', 'wav', 'ape', 'alac'},
    }


# ---------------------------------------------------------------------------
# search sessions: a new search cancels the previous one so old work stops
# ---------------------------------------------------------------------------
ACTIVE_LOCK = threading.Lock()
ACTIVE: dict = {'cancel': None}


def start_search_session():
    '''Cancel any in-flight search and return a fresh cancel Event.'''
    event = threading.Event()
    with ACTIVE_LOCK:
        previous = ACTIVE.get('cancel')
        ACTIVE['cancel'] = event
    if previous is not None:
        previous.set()
    return event


def _sse(event, data):
    return f'event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n'


# ---------------------------------------------------------------------------
# streaming search: drive musicdl per result, emit each track as it resolves
# ---------------------------------------------------------------------------
def search_stream(keyword, sources, cancel_event):
    '''Generator yielding SSE messages. Every source runs concurrently; each
    resolved track is pushed the moment musicdl appends it to its result list.'''
    out = queue.Queue()
    seen_identifiers = set()
    seen_lock = threading.Lock()
    active = {'n': 0}
    active_lock = threading.Lock()
    reports = {}
    reports_lock = threading.Lock()

    def emit(event, data):
        out.put((event, data))

    def finish_source(source, report):
        with reports_lock:
            reports[source] = report
        if not cancel_event.is_set():
            if report.get('error'):
                emit('source_error', {'source': source, 'message': report['error']})
            else:
                emit('source_done', {'source': source,
                                     'count': report.get('count', 0),
                                     'timed_out': bool(report.get('timed_out'))})
        with active_lock:
            active['n'] -= 1
            if active['n'] == 0:
                out.put(None)

    def run_source(source):
        # The watchdog must cover the *whole* source, not just the per-URL
        # search threads: some clients do slow network work while building or
        # constructing search URLs, and would otherwise hang the session.
        state = {'finished': False, 'count': 0}
        state_lock = threading.Lock()

        def emit_result(event, data):
            if event != 'result':
                return
            with state_lock:
                if state['finished']:
                    return
                emit('result', data)
                state['count'] += 1

        def finish(report):
            with state_lock:
                if state['finished']:
                    return
                state['finished'] = True
                report['count'] = state['count']
            finish_source(source, report)

        timer = threading.Timer(PER_SOURCE_TIMEOUT,
                                lambda: finish({'timed_out': True}))
        timer.daemon = True
        timer.start()
        try:
            if cancel_event.is_set():
                return
            client = MANAGER.client(source)
            progress = _NullProgress()
            search_urls = client._constructsearchurls(
                keyword=keyword, rule={}, request_overrides={})
            buckets = [[] for _ in search_urls]
            threads = []
            for i, url in enumerate(search_urls):
                t = threading.Thread(
                    target=_safe_search,
                    args=(client, keyword, url, buckets[i], progress),
                    daemon=True,
                )
                t.start()
                threads.append(t)

            cursors = [0] * len(buckets)
            while True:
                if cancel_event.is_set():
                    return
                _drain(buckets, cursors, source, seen_identifiers,
                       seen_lock, emit_result, cancel_event, keyword)
                if not any(t.is_alive() for t in threads):
                    break
                time.sleep(0.12)
            _drain(buckets, cursors, source, seen_identifiers,
                   seen_lock, emit_result, cancel_event, keyword)
            finish({'timed_out': any(t.is_alive() for t in threads)})
        except Exception as err:
            finish({'error': str(err)})
        finally:
            timer.cancel()

    valid = [s for s in SOURCE_ORDER if s in sources]
    if not valid:
        yield _sse('done', {'count': 0, 'cancelled': False, 'sources': {}})
        return

    active['n'] = len(valid)
    for source in valid:
        emit('source_start', {'source': source,
                              'label': SOURCE_CATALOG[source]['label']})
        threading.Thread(target=run_source, args=(source,), daemon=True).start()

    total = 0
    while True:
        if cancel_event.is_set():
            return
        try:
            item = out.get(timeout=0.5)
        except queue.Empty:
            continue
        if item is None:
            break
        event, data = item
        if event == 'result':
            total += 1
        yield _sse(event, data)

    if cancel_event.is_set():
        return
    with reports_lock:
        summary = dict(reports)
    yield _sse('done', {'count': total, 'cancelled': False, 'sources': summary})


def _search_once(client, keyword, url, bucket, progress):
    # musicdl's `_search` signature varies between versions: some accept a
    # `progress_id`, some don't. Pass only the keywords the method actually
    # supports so the search never dies on an unexpected-argument TypeError.
    kwargs = {'keyword': keyword, 'search_url': url,
              'request_overrides': {}, 'song_infos': bucket}
    try:
        params = inspect.signature(client._search).parameters
    except (TypeError, ValueError):
        params = {}
    if 'progress' in params:
        kwargs['progress'] = progress
    if 'progress_id' in params:
        kwargs['progress_id'] = 0
    client._search(**kwargs)


def _safe_search(client, keyword, url, bucket, progress):
    try:
        _search_once(client, keyword, url, bucket, progress)
    except Exception as err:
        print(f'[search] {type(client).__name__} failed: {err}', file=sys.stderr, flush=True)


# ---------------------------------------------------------------------------
# favorites: persisted metadata + on-demand re-resolution
# ---------------------------------------------------------------------------
def _favorite_source_meta(song_info):
    return {
        'identifier': str(getattr(song_info, 'identifier', '') or ''),
        'ext': str(getattr(song_info, 'ext', '') or '').lstrip('.'),
        'file_size': str(getattr(song_info, 'file_size', '') or ''),
        'duration': str(getattr(song_info, 'duration', '') or ''),
        'album': str(getattr(song_info, 'album', '') or ''),
        'cover_url': str(getattr(song_info, 'cover_url', '') or ''),
        'added_at': time.time(),
    }


def _favorite_payload(item):
    sources = []
    for sid in item.get('sources', {}):
        meta = SOURCE_CATALOG.get(sid, {})
        sources.append({'id': sid,
                        'short': meta.get('short', sid),
                        'label': meta.get('label', sid)})
    sources_meta = item.get('sources', {}) or {}
    last_meta = sources_meta.get(item.get('last_source'), {}) or {}
    effective_keyword = item.get('resolve_keyword') or last_meta.get('search_keyword') or ''
    return {
        'id': item['id'],
        'key': item['key'],
        'song_name': item.get('song_name', ''),
        'singers': item.get('singers', ''),
        'album': item.get('album', ''),
        'duration': item.get('duration', ''),
        'created_at': item.get('created_at', 0),
        'last_source': item.get('last_source', ''),
        'sources': sources,
        'resolve_keyword': item.get('resolve_keyword', ''),
        'effective_keyword': effective_keyword,
    }


def _search_favorite_source(source, keyword, timeout):
    outcome = {}

    def run():
        try:
            client = MANAGER.client(source)
            urls = client._constructsearchurls(keyword=keyword, rule={}, request_overrides={})
            bucket = []
            for url in urls[:1]:
                _search_once(client, keyword, url, bucket, _NullProgress())
            outcome['bucket'] = bucket
        except Exception as err:
            outcome['error'] = str(err)

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(timeout=max(1.0, timeout))
    if worker.is_alive():
        return [], 'timeout'
    return outcome.get('bucket', []), outcome.get('error')


def _title_cores(title):
    '''Extract searchable pieces from long, decorated titles.'''
    text = str(title or '')
    cores = []
    for m in re.finditer(r'[【《\[（(]([^】》\]）)]{2,60})[】》\]）)]', text):
        inner = m.group(1)
        for part in re.split(r'[｜|/、,，;；]', inner):
            part = part.strip()
            if len(part) >= 2 and part not in cores:
                cores.append(part)
    head = re.split(r'[【《\[（(｜|/]', text)[0].strip()
    if len(head) >= 2 and head not in cores:
        cores.append(head)
    return cores[:3]


def _resolve_keywords(fav, meta):
    '''Candidate search keywords, best first.

    New favorites remember the keyword that originally found the track. Older
    favorites fall back to a BV/ID (Bilibili stores it in album) and to pieces
    extracted from decorated titles.'''
    out = []

    def add(value):
        value = re.sub(r'\s+', ' ', str(value or '')).strip()
        if value and value not in out:
            out.append(value)

    add(fav.get('resolve_keyword'))
    add(meta.get('search_keyword'))
    album = str(meta.get('album') or fav.get('album') or '')
    if re.fullmatch(r'BV[0-9A-Za-z]+', album) or re.fullmatch(r'\d{5,}', album):
        add(album)
    singer = first_singer(fav.get('singers', ''))
    for core in _title_cores(fav.get('song_name', '')):
        add(core)
        add(f'{core} {singer}')
    add(f"{fav.get('song_name', '')} {singer}")
    return out[:5]


def _resolve_favorite(fav):
    '''Re-search the recorded sources and return (token, song_info, source).'''
    configured = load_cookies_cfg()
    sources = fav.get('sources', {}) or {}

    def order(sid):
        meta = sources.get(sid, {}) or {}
        return (0 if sid == fav.get('last_source') else 1,
                -float(meta.get('added_at', 0) or 0))

    deadline = time.time() + 40
    for sid in sorted(sources.keys(), key=order):
        if not is_selectable(sid, configured):
            continue
        meta = sources.get(sid, {}) or {}
        best, best_score, best_keyword = None, -1, ''
        for keyword in _resolve_keywords(fav, meta):
            remaining = deadline - time.time()
            if remaining <= 0:
                break
            bucket, _ = _search_favorite_source(sid, keyword, min(8, remaining))
            for candidate in bucket:
                score = score_candidate(candidate,
                                        fav.get('song_name', ''),
                                        fav.get('singers', ''),
                                        meta.get('duration', ''),
                                        meta.get('identifier', ''))
                if score > best_score:
                    best, best_score, best_keyword = candidate, score, keyword
            if best_score >= 100:
                break
        if best is not None and best_score >= 70:
            effective_keyword = meta.get('search_keyword') or best_keyword
            token = REGISTRY.add(best, sid, effective_keyword)
            refreshed = _favorite_source_meta(best)
            refreshed['added_at'] = meta.get('added_at', time.time())
            refreshed['search_keyword'] = effective_keyword
            FAVORITES.update_source(fav['id'], sid, refreshed)
            return token, best, sid
    return None


def _drain(buckets, cursors, source, seen, lock, emit, cancel_event, search_keyword=''):
    '''Emit every newly-appeared track across all page buckets.

    Dedup is scoped per source: identifiers from different platforms are
    unrelated and must never suppress each other's results.'''
    emitted = 0
    for i, bucket in enumerate(buckets):
        while cursors[i] < len(bucket):
            if cancel_event.is_set():
                return emitted
            song_info = bucket[cursors[i]]
            cursors[i] += 1
            try:
                ident = f'{source}|{getattr(song_info, "identifier", None)}'
                with lock:
                    if ident in seen:
                        continue
                    seen.add(ident)
                token = REGISTRY.add(song_info, source, search_keyword)
                emit('result', _track_payload(song_info, token))
                emitted += 1
            except Exception:
                continue
    return emitted


# ---------------------------------------------------------------------------
# downloads: chunked, with live progress, using the musicdl-resolved URL
# ---------------------------------------------------------------------------
DOWNLOADS = {}
DL_LOCK = threading.Lock()


def _safe_name(name):
    name = re.sub(r'[\\/:*?"<>|]', '_', name or 'track').strip()
    return name[:120] or 'track'


def _prune_downloads():
    if len(DOWNLOADS) <= MAX_DOWNLOADS:
        return
    finished = [(k, v.get('updated', 0)) for k, v in DOWNLOADS.items()
                if v.get('status') in ('done', 'error')]
    finished.sort(key=lambda kv: kv[1])
    for k, _ in finished[:len(DOWNLOADS) - MAX_DOWNLOADS]:
        DOWNLOADS.pop(k, None)


def _response_total(resp, song):
    try:
        total = int(float(resp.headers.get('Content-Length', 0) or 0))
    except Exception:
        total = 0
    if total <= 0:
        try:
            total = int(getattr(song, 'file_size_bytes', 0) or 0)
        except Exception:
            total = 0
    return max(0, total)


def run_download(download_id, token):
    entry = REGISTRY.get(token)
    if not entry:
        _set_dl(download_id, status='error', message='曲目已过期，请重新搜索')
        return
    song = entry['song_info']
    source = entry['source']
    if not SOURCE_CATALOG.get(source, {}).get('playable', True):
        _set_dl(download_id, status='error', message='该音源暂不支持在线下载')
        return
    if str(getattr(song, 'protocol', '')).upper() == 'HLS':
        _set_dl(download_id, status='error', message='暂不支持 HLS 流下载')
        return
    url = getattr(song, 'download_url', None)
    parsed = urlparse(url) if isinstance(url, str) else None
    if not isinstance(url, str) or parsed is None or parsed.scheme not in ('http', 'https'):
        _set_dl(download_id, status='error', message='该曲目没有可用的下载地址')
        return

    sub = os.path.join(DOWNLOAD_DIR, SOURCE_CATALOG.get(source, {}).get('short', source))
    os.makedirs(sub, exist_ok=True)
    ext = (str(song.ext) or 'mp3').lstrip('.')
    fname = f"{_safe_name(str(song.song_name))} - {_safe_name(str(song.singers))}.{ext}"
    path = os.path.join(sub, fname)
    if os.path.exists(path):
        stem, dot, tail = fname.rpartition('.')
        fname = f'{stem} ({download_id[:6]}).{tail}' if dot else f'{fname} ({download_id[:6]})'
        path = os.path.join(sub, fname)

    tmp = f'{path}.{download_id}.part'
    try:
        with requests.get(url, headers=entry['headers'], cookies=entry['cookies'],
                          stream=True, timeout=(10, 30), verify=False,
                          allow_redirects=True) as resp:
            resp.raise_for_status()
            total = _response_total(resp, song)
            _set_dl(download_id, status='downloading', total=total, downloaded=0,
                    name=fname, path=path)
            done = 0
            last = time.time()
            last_bytes = 0
            with open(tmp, 'wb') as fp:
                for chunk in resp.iter_content(chunk_size=256 * 1024):
                    if not chunk:
                        continue
                    fp.write(chunk)
                    done += len(chunk)
                    now = time.time()
                    if now - last >= 0.25:
                        speed = (done - last_bytes) / (now - last)
                        _set_dl(download_id, downloaded=done, total=total, speed=speed)
                        last, last_bytes = now, done
        os.replace(tmp, path)
        _set_dl(download_id, status='done', downloaded=done,
                total=total or done, speed=0, name=fname, path=path)
    except Exception as err:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass
        _set_dl(download_id, status='error', message=str(err))


def _set_dl(download_id, **fields):
    with DL_LOCK:
        rec = DOWNLOADS.setdefault(download_id, {})
        rec.update(fields)
        rec['updated'] = time.time()
        _prune_downloads()


def _get_dl(download_id):
    with DL_LOCK:
        return dict(DOWNLOADS.get(download_id, {}))


# ---------------------------------------------------------------------------
# Flask app + routes
# ---------------------------------------------------------------------------
app = Flask(__name__, static_folder=None)


@app.route('/')
def index():
    return send_from_directory(STATIC_DIR, 'index.html')


@app.route('/static/<path:fname>')
def static_files(fname):
    return send_from_directory(STATIC_DIR, fname)


@app.route('/api/health')
def api_health():
    return jsonify({
        'ok': True,
        'musicdl': MUSICDL_VERSION,
        'sources': SOURCE_ORDER,
        'search_size': SEARCH_SIZE_PER_SOURCE,
        'source_timeout': PER_SOURCE_TIMEOUT,
    })


@app.route('/api/sources')
def api_sources():
    return jsonify(public_sources(load_cookies_cfg()))


@app.route('/api/cookies-status')
def api_cookies_status():
    cookie_cfg = load_cookies_cfg()
    return jsonify({sid: bool(cookie_cfg.get(sid)) for sid in ALL_SOURCE_IDS})


@app.route('/api/reload-cookies', methods=['POST'])
def api_reload_cookies():
    MANAGER.reload()
    cookie_cfg = load_cookies_cfg()
    configured = {sid: bool(cookie_cfg.get(sid)) for sid in ALL_SOURCE_IDS}
    return jsonify({'ok': True, 'configured': configured,
                    'active': [sid for sid, on in configured.items() if on]})


def _read_cookies_file():
    if not os.path.exists(COOKIES_FILE):
        return {}
    with open(COOKIES_FILE, 'r', encoding='utf-8') as fp:
        content = fp.read()
    if not content.strip():
        return {}
    data = json.loads(content)
    if not isinstance(data, dict):
        raise ValueError('cookies.json 顶层必须是 JSON 对象')
    return data


def _write_cookies_file(data):
    tmp = f'{COOKIES_FILE}.tmp'
    with open(tmp, 'w', encoding='utf-8') as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)
        fp.write('\n')
    os.replace(tmp, COOKIES_FILE)


@app.route('/api/credentials')
def api_credentials():
    return jsonify(public_credentials(load_cookies_cfg()))


@app.route('/api/credentials', methods=['POST'])
def api_save_credentials():
    payload = request.get_json(force=True, silent=True) or {}
    source = payload.get('source')
    if source not in CREDENTIAL_HINTS or source not in SOURCE_CATALOG:
        return jsonify({'ok': False, 'error': '该音源不支持配置凭据'}), 400
    try:
        data = _read_cookies_file()
    except Exception as err:
        return jsonify({'ok': False, 'error': f'cookies.json 读取失败：{err}'}), 500

    if payload.get('clear'):
        data.pop(source, None)
    else:
        raw = payload.get('value')
        if not isinstance(raw, str) or not raw.strip():
            return jsonify({'ok': False, 'error': '请输入 Cookie 或 JSON'}), 400
        text = raw.strip()
        if text.startswith('{'):
            try:
                value = json.loads(text)
            except Exception as err:
                return jsonify({'ok': False, 'error': f'JSON 解析失败：{err}'}), 400
            if not isinstance(value, dict):
                return jsonify({'ok': False, 'error': 'JSON 必须是对象'}), 400
        else:
            value = text
        data[source] = value

    try:
        _write_cookies_file(data)
    except Exception as err:
        return jsonify({'ok': False, 'error': f'cookies.json 写入失败：{err}'}), 500
    MANAGER.reload()
    configured = load_cookies_cfg()
    return jsonify({'ok': True,
                    'configured': bool(configured.get(source)),
                    'selectable': is_selectable(source, configured)})


@app.route('/api/credentials/test', methods=['POST'])
def api_test_credentials():
    payload = request.get_json(force=True, silent=True) or {}
    source = payload.get('source')
    if source not in CREDENTIAL_HINTS or source not in SOURCE_CATALOG:
        return jsonify({'ok': False, 'error': '未知音源'}), 400
    configured = load_cookies_cfg()
    if not is_selectable(source, configured):
        return jsonify({'ok': False,
                        'error': '该音源当前不可用（需配置凭据或暂不支持在线播放）'}), 400

    keyword = (payload.get('keyword') or '周杰伦').strip() or '周杰伦'
    outcome = {}

    def run_test():
        try:
            client = MANAGER.client(source)
            urls = client._constructsearchurls(keyword=keyword, rule={}, request_overrides={})
            count = 0
            for url in urls[:1]:
                bucket = []
                _search_once(client, keyword, url, bucket, _NullProgress())
                count += len(bucket)
            outcome.update(ok=True, count=count, keyword=keyword)
        except Exception as err:
            outcome.update(ok=False, error=str(err))

    worker = threading.Thread(target=run_test, daemon=True)
    worker.start()
    worker.join(timeout=15)
    if worker.is_alive():
        return jsonify({'ok': False, 'error': '测试超时（15 秒），网络或凭据可能不可用'})
    if not outcome:
        return jsonify({'ok': False, 'error': '测试未返回结果'})
    return jsonify(outcome)


@app.route('/api/favorites')
def api_favorites():
    return jsonify([_favorite_payload(it) for it in FAVORITES.list()])


@app.route('/api/favorites', methods=['POST'])
def api_favorite_add():
    payload = request.get_json(force=True, silent=True) or {}
    entry = REGISTRY.get(payload.get('token'))
    if not entry:
        return jsonify({'ok': False, 'error': '曲目已过期，请重新搜索'}), 404
    song = entry['song_info']
    key = favorite_key(song.song_name, song.singers)
    if not key or key.startswith('|'):
        return jsonify({'ok': False, 'error': '曲目信息不完整，无法收藏'}), 400
    meta = _favorite_source_meta(song)
    meta['search_keyword'] = entry.get('search_keyword', '')
    item, created = FAVORITES.add(
        key,
        str(song.song_name or ''),
        str(song.singers or ''),
        str(song.album or ''),
        str(song.duration or ''),
        entry['source'],
        meta,
    )
    return jsonify({'ok': True, 'created': created, 'favorite': _favorite_payload(item)})


@app.route('/api/favorites/<favorite_id>', methods=['DELETE'])
def api_favorite_delete(favorite_id):
    if not FAVORITES.remove(favorite_id):
        return jsonify({'ok': False, 'error': '收藏不存在'}), 404
    return jsonify({'ok': True})


@app.route('/api/favorites/<favorite_id>', methods=['PATCH'])
def api_favorite_update(favorite_id):
    payload = request.get_json(force=True, silent=True) or {}
    if 'resolve_keyword' not in payload:
        return jsonify({'ok': False, 'error': '缺少 resolve_keyword'}), 400
    value = str(payload.get('resolve_keyword') or '').strip()
    if len(value) > 200:
        return jsonify({'ok': False, 'error': '关键词过长'}), 400
    item = FAVORITES.set_resolve_keyword(favorite_id, value)
    if not item:
        return jsonify({'ok': False, 'error': '收藏不存在'}), 404
    return jsonify({'ok': True, 'favorite': _favorite_payload(item)})


@app.route('/api/favorites/<favorite_id>/resolve', methods=['POST'])
def api_favorite_resolve(favorite_id):
    fav = FAVORITES.get(favorite_id)
    if not fav:
        return jsonify({'ok': False, 'error': '收藏不存在'}), 404
    resolved = _resolve_favorite(fav)
    if not resolved:
        return jsonify({'ok': False,
                        'error': '收藏的音源暂时都无法解析，请重新搜索或从其他源收藏'}), 502
    token, song, source = resolved
    return jsonify({
        'ok': True,
        'token': token,
        'track': _track_payload(song, token),
        'source': source,
        'source_label': SOURCE_CATALOG.get(source, {}).get('label', source),
    })


@app.route('/api/favorites/<favorite_id>/cover')
def api_favorite_cover(favorite_id):
    fav = FAVORITES.get(favorite_id)
    if not fav:
        return '', 404
    sources = fav.get('sources', {}) or {}
    order = [fav.get('last_source')] + [s for s in sources if s != fav.get('last_source')]
    for sid in order:
        meta = sources.get(sid) or {}
        url = str(meta.get('cover_url') or '')
        parsed = urlparse(url) if url else None
        if parsed is None or parsed.scheme not in ('http', 'https'):
            continue
        try:
            up = requests.get(url, headers={'User-Agent': 'Mozilla/5.0'},
                              timeout=(6, 12), verify=False)
            if up.status_code < 400:
                return Response(up.content, status=200, headers={
                    'Content-Type': up.headers.get('Content-Type', 'image/jpeg'),
                    'Cache-Control': 'public, max-age=86400',
                })
        except Exception:
            continue
    return '', 404


@app.route('/api/search')
def api_search():
    keyword = (request.args.get('q') or '').strip()
    raw_sources = (request.args.get('sources') or '').strip()
    if not keyword:
        return jsonify({'error': '请输入搜索关键词'}), 400

    configured = load_cookies_cfg()
    if raw_sources:
        requested = [s for s in raw_sources.split(',') if s in SOURCE_CATALOG]
        sources = [s for s in requested if is_selectable(s, configured)]
        if not sources:
            return jsonify({'error': '所选音源暂不可用，请重新选择'}), 400
    else:
        sources = [s for s in DEFAULT_SOURCES if is_selectable(s, configured)]

    cancel_event = start_search_session()

    @stream_with_context
    def generate():
        yield 'retry: 10000\n\n'
        try:
            for msg in search_stream(keyword, sources, cancel_event):
                yield msg
        except GeneratorExit:
            cancel_event.set()
            raise

    return Response(generate(), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


@app.route('/api/stream/<token>')
def api_stream(token):
    '''Proxy the upstream audio with Range support so <audio> can seek.'''
    entry = REGISTRY.get(token)
    if not entry:
        return 'expired', 404
    song = entry['song_info']
    if not SOURCE_CATALOG.get(entry['source'], {}).get('playable', True):
        return '该音源暂不支持在线播放', 409
    if str(getattr(song, 'protocol', '')).upper() == 'HLS':
        return '暂不支持 HLS 流播放', 409
    url = getattr(song, 'download_url', None)
    parsed = urlparse(url) if isinstance(url, str) else None
    if not isinstance(url, str) or parsed is None or parsed.scheme not in ('http', 'https'):
        return 'no audio url', 404

    upstream_headers = dict(entry['headers'])
    range_header = request.headers.get('Range')
    if range_header:
        upstream_headers['Range'] = range_header
    upstream_headers.setdefault('Accept', '*/*')

    try:
        up = requests.get(url, headers=upstream_headers, cookies=entry['cookies'],
                          stream=True, timeout=(10, 30), verify=False)
    except Exception as err:
        return f'upstream error: {err}', 502
    if up.status_code >= 400:
        up.close()
        return f'upstream status {up.status_code}', 502

    ext = (str(song.ext) or 'mp3').lstrip('.').lower()
    resp_headers = {
        'Content-Type': RESULT_EXT_TO_MIME.get(ext)
                        or up.headers.get('Content-Type', 'application/octet-stream'),
        'Accept-Ranges': up.headers.get('Accept-Ranges', 'bytes'),
        'Cache-Control': 'no-cache',
    }
    for h in ('Content-Length', 'Content-Range', 'ETag', 'Last-Modified'):
        if h in up.headers:
            resp_headers[h] = up.headers[h]

    def generate():
        try:
            for chunk in up.iter_content(chunk_size=64 * 1024):
                if chunk:
                    yield chunk
        except Exception:
            pass
        finally:
            up.close()

    return Response(generate(), status=up.status_code, headers=resp_headers,
                    direct_passthrough=True)


@app.route('/api/cover/<token>')
def api_cover(token):
    '''Proxy cover art (some hosts block hotlinking / need referer).'''
    entry = REGISTRY.get(token)
    if not entry:
        return '', 404
    url = getattr(entry['song_info'], 'cover_url', None)
    parsed = urlparse(url) if isinstance(url, str) else None
    if not isinstance(url, str) or parsed is None or parsed.scheme not in ('http', 'https'):
        return '', 404
    try:
        up = requests.get(url,
                          headers={'User-Agent': entry['headers'].get('User-Agent', 'Mozilla/5.0')},
                          timeout=(6, 12), verify=False)
        if up.status_code >= 400:
            return '', 502
        return Response(up.content, status=200,
                        headers={'Content-Type': up.headers.get('Content-Type', 'image/jpeg'),
                                 'Cache-Control': 'public, max-age=86400'})
    except Exception:
        return '', 502


@app.route('/api/lyric/<token>')
def api_lyric(token):
    entry = REGISTRY.get(token)
    if not entry:
        return jsonify({'lyric': ''})
    lyric = getattr(entry['song_info'], 'lyric', '') or ''
    if isinstance(lyric, str) and lyric.strip() in {'NULL', 'null', 'None', 'none'}:
        lyric = ''
    return jsonify({'lyric': lyric})


@app.route('/api/download', methods=['POST'])
def api_download():
    data = request.get_json(force=True, silent=True) or {}
    token = data.get('token')
    entry = REGISTRY.get(token)
    if not entry:
        return jsonify({'error': '曲目已过期，请重新搜索'}), 404
    if not SOURCE_CATALOG.get(entry['source'], {}).get('playable', True):
        return jsonify({'error': '该音源暂不支持在线下载'}), 409
    download_id = uuid.uuid4().hex[:16]
    _set_dl(download_id, status='starting', downloaded=0, total=0,
            name=str(entry['song_info'].song_name))
    threading.Thread(target=run_download, args=(download_id, token), daemon=True).start()
    return jsonify({'download_id': download_id})


@app.route('/api/download/<download_id>/progress')
def api_download_progress(download_id):
    @stream_with_context
    def generate():
        yield 'retry: 10000\n\n'
        while True:
            rec = _get_dl(download_id)
            if not rec:
                yield 'event: error\ndata: {"message":"unknown download"}\n\n'
                return
            yield f'event: progress\ndata: {json.dumps(rec, ensure_ascii=False)}\n\n'
            if rec.get('status') in ('done', 'error'):
                return
            time.sleep(0.3)

    return Response(generate(), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


@app.route('/api/file/<download_id>')
def api_file(download_id):
    rec = _get_dl(download_id)
    if not rec or rec.get('status') != 'done' or not rec.get('path'):
        return 'not ready', 404
    path = rec['path']
    if not os.path.exists(path):
        return 'file missing', 404
    return send_from_directory(os.path.dirname(path), os.path.basename(path), as_attachment=True)


if __name__ == '__main__':
    import socket
    import webbrowser
    env_port = os.environ.get('PORT')
    port = int(env_port) if env_port else 5000

    def _port_free(p):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            return s.connect_ex(('127.0.0.1', p)) != 0

    if not _port_free(port):
        requested = port
        for p in range(port + 1, port + 50):
            if _port_free(p):
                port = p
                break
        if port != requested:
            print(f'  [warn] port {requested} is busy, using {port}', flush=True)

    url = f'http://127.0.0.1:{port}'
    print(f'\n  Music player running at  {url}\n')
    if os.environ.get('MUSICDL_NO_BROWSER', '').lower() not in ('1', 'true', 'yes', 'on'):
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()

    dev_mode = os.environ.get('MUSICDL_DEV', '').lower() in ('1', 'true', 'yes', 'on')
    if dev_mode:
        app.run(host='127.0.0.1', port=port, threaded=True, debug=False)
    else:
        try:
            from waitress import serve
        except ImportError:
            print('  [warn] waitress not installed, falling back to Flask dev server.',
                  file=sys.stderr, flush=True)
            app.run(host='127.0.0.1', port=port, threaded=True, debug=False)
        else:
            # SSE streams hold a worker thread each, so allow plenty of headroom.
            serve(app, host='127.0.0.1', port=port, threads=32)
