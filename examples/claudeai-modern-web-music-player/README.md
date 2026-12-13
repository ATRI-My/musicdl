<div align="right">

**English** · [简体中文](README.zh-CN.md)

</div>

# Soundtrack · 声轨

A modern web-based music **search / download / player** built on top of [musicdl](https://github.com/CharlesPikachu/musicdl).
The source picker is data-driven from `sources.py` and lists every client musicdl registers (57), grouped and capability-gated. **Migu, NetEase, Kuwo and QQ Music are enabled by default** — everything else is one click away in the **音源** panel.

## Why it doesn't freeze

musicdl's search is slow because it resolves the **real audio URL for every single result** (multiple network round-trips). A naive blocking `music_client.search()` makes the UI hang for 10–30 seconds. This project avoids that with a few techniques:

- **Per-result streaming.** The backend drives musicdl's `_search` directly, watches the result list it fills in as it resolves each track, and pushes every track to the browser the instant it's ready via Server-Sent Events (SSE). Results appear one by one instead of all at once after a long wait.
- **Concurrent sources.** Each music source runs on its own thread, so fast sources (Migu) show up first and slow ones never block them.
- **Watchdog timeout.** Any source that hangs longer than `PER_SOURCE_TIMEOUT` seconds is dropped and flagged, so one stuck platform can never freeze the whole UI.
- **Instant playback.** The direct URL is already resolved during search, so playback streams through a backend proxy (with HTTP Range support for seeking) — no need to download the full track first.
- **Live download progress.** Chunked downloads report downloaded MB and speed in real time.

## Sources

`/api/sources` is generated from `sources.py`, so the UI shows the whole catalog instead of a hardcoded handful:

- **Domestic / free / aggregator** groups are selectable. Migu, NetEase, Kuwo and QQ are on by default.
- **No login required:** Qobuz, Deezer, Spotify and YouTube ship with built-in accounts (cookies only improve quality); YouTube needs Node.js.
- **Credentials required:** Suno (`auth_token`). TIDAL needs your own account cookies and Apple Music accepts `media-user-token`, but both stay disabled here because this player cannot serve their stream formats.
- **Optional tools:** SoundCloud/StreetVoice/MOOV/Apple/TIDAL may need FFmpeg/N_m3u8DL-RE/Bento4; the source panel shows a `需工具` badge.

A source is only selectable when it can actually search, stream over HTTP(S), and download here. Each source is built lazily and in isolation, so one broken or unconfigured client can never break the others.

## Login / credentials

There is no username/password login. Many clients ship with a built-in premium account, so cookies are optional and mainly improve quality; a few need a token or your own account cookies. Click **登录** in the top source bar; the panel links each entry to the official docs or a helper script.

- **Browser cookie:** most sources accept the whole `Cookie` request header or a dict.
- **Helper scripts:** Kugou/JOOX/Qobuz/TIDAL — `scripts/build_cookies_for_*.py`.
- **App capture:** Bodian `{"uid","token","dev_id"}`; Soda (desktop ≤3.4.0) `{"cookies","device_id","x_helios","x_medusa","iid"}`.
- **Tokens:** Suno `{"auth_token": "..."}` (Authorization Bearer); Deezer `{"arl": "..."}`; SoundCloud `{"oauth_token","client_id"}`.
- **Quark netdisk:** only Mitu/Gequbao/Yinyuedao/Buguyy, via `{"quark_parser_config": {"cookies": "..."}}`.

Credentials are written only to `cookies.json` on this machine, never returned by the API, and that file is git-ignored. Treat cookies like passwords and never share them.

## Favorites

- Click the ♥ on any result to save it; click again to remove. The **♥ 收藏** button in the top bar opens the favorites drawer.
- Favorites are stored in `favorites.json` on the server (git-ignored) and survive restarts.
- The same song favorited from different sources is merged into one entry; the drawer shows source badges.
- Playing a favorite re-resolves it by searching the recorded sources (`last_source` first), matching by identifier/name/artist/duration. New favorites remember the original search keyword; older or very long titles also fall back to BV/ID and core title fragments. No direct URLs or audio are stored, so links never expire — but re-resolution takes a few seconds and can fail if the source is unavailable.
- The drawer shows the **resolution keyword**; click 编辑 to override it, or 重搜 to run a fresh search with that keyword/song name.
- Fallbacks use only the sources recorded with that favorite; there is no global search fallback.
- `MUSICDL_MAX_FAVORITES` (default 2000) caps the file.

## Run

**Windows (one click).** Double-click `启动网页面板.bat` in the repo root, or `start.bat` in this folder. On first run it creates a local `.venv`, installs dependencies (1–3 minutes), starts the server, and opens the browser. Later runs start instantly.

**Manual.**

```bash
pip install -r requirements.txt
python app.py
# open http://127.0.0.1:5000 in your browser
```

The server uses [waitress](https://docs.pylonsproject.org/projects/waitress/) by default. Useful environment variables:

- `PORT=8080` — pick a different port.
- `MUSICDL_DEV=1` — use the Flask dev server instead (for debugging).
- `MUSICDL_NO_BROWSER=1` — don't auto-open the browser.
- `MUSICDL_USE_PROXY=1` — keep the OS proxy instead of bypassing it.
- `MUSICDL_VERIFY_SSL=1` — restore strict TLS verification (by default the app skips it, matching its audio/cover proxies, so Clash/corporate MITM setups still work).

Downloaded files are saved under `downloads/<source>/`. If dependency installation ever fails, delete the `.venv` folder and run the launcher again.

> ⚠️ You need a network environment that can reach the music platforms. For learning and research only — please respect copyright and each platform's terms of service.

## Usage

- Type a keyword in the top bar to search; results stream in one by one.
- Toggle music sources in the **音源** panel (Migu/NetEase/Kuwo/QQ are on by default; 57 clients are listed and grouped).
- Each row: ♥ favorite, ▷ play, ⭳ download. Double-clicking a row also plays it.
- The **♥ 收藏** button in the top bar opens the favorites drawer.
- Bottom player bar: previous / play-pause / next, seek, volume + mute, live spectrum.
- Play modes: the button left of play cycles **sequential → repeat-one → shuffle**; the mode and volume are remembered.
- The "词" button opens the synced lyrics panel; the button in the bottom-right opens the downloads list.
- Shortcuts: `Space` to play/pause, `M` to mute, `Alt+←/→` for previous/next track.

## Structure

```
app.py             Flask backend: streaming search (SSE) / audio proxy (Range) / cover proxy / download progress (SSE) / favorites
sources.py         Full client catalog: groups, defaults, auth needs, playability
favorites.py       Favorite store: key normalization, candidate scoring, atomic JSON persistence
static/index.html  UI markup
static/style.css   Visual styling (dark "recording-studio" theme)
static/app.js      Frontend logic: source picker / streaming render / spectrum / lyrics / downloads / favorites
```

## Configuration

Constants at the top of `app.py` (all overridable via environment variables):

- `sources.py` — edit the catalog to add/remove clients, change groups/defaults, auth needs and playability.
- `SEARCH_SIZE_PER_SOURCE` (`MUSICDL_SEARCH_SIZE`, default 8) — how many tracks to resolve per source (larger = slower).
- `PER_SOURCE_TIMEOUT` (`MUSICDL_SEARCH_TIMEOUT`, default 35) — per-source timeout in seconds.
- `MAX_TRACKS` (`MUSICDL_MAX_TRACKS`, default 1000) — in-memory resolved-track cap.
- `MAX_FAVORITES` (`MUSICDL_MAX_FAVORITES`, default 2000) — favorites cap.

For member-quality audio, use the **登录** panel or write `cookies.json` directly (see *Login / credentials* above).

## Credits

Built on [CharlesPikachu/musicdl](https://github.com/CharlesPikachu/musicdl). All search and audio-resolution logic comes from musicdl; this project adds the streaming web UI, player, and download experience.
