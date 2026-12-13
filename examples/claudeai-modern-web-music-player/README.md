<div align="right">

**English** · [简体中文](README.zh-CN.md)

</div>

# Soundtrack · 声轨

A modern web-based music **search / download / player** built on top of [musicdl](https://github.com/CharlesPikachu/musicdl).

The source picker is data-driven from `sources.py` and lists every client musicdl registers (57 as of musicdl 2.14.2), grouped and capability-gated. **Migu, NetEase, Kuwo and QQ Music are enabled by default** — everything else is one click away in the **音源** panel.

![UI guide: 音源 / 登录 / 收藏夹](screenshot.png)

The screenshot highlights the three places you will change most often: **音源** (choose/enable sources), **登录** (add cookies/tokens), and **收藏夹** (favorites). A few extra sources are enabled in the screenshot for illustration; the default is four.

## UI guide — where to change things

| Control | Where | What it does |
|---|---|---|
| 搜索框 | Top center | Search by song or artist. |
| 音源 | Top-left (red box) | Open the source panel. Enable/disable sources, inspect groups and the `需登录` / `需工具` / `不可播放` badges, and re-read `cookies.json` with `↻`. |
| 登录 | Top-left (red box) | Open the credentials panel. Pick a source → 编辑 → paste a cookie header or JSON → 保存; use 测试 to verify. Saving reloads clients automatically. |
| ♥ 收藏 N | Top-right (red box) | Open the favorites drawer. Play/download/remove entries, edit the resolution keyword, or 重搜. |
| Result row | Middle | ♥ favorite / ▷ play / ⭳ download (hover a row). Double-click also plays. |
| Play mode | Left of play | Cycle 顺序 → 单曲 → 随机. |
| Playback | Bottom center | Previous / play-pause / next and seek. |
| Volume | Bottom right | Drag the slider; click the speaker or press `M` to mute. |
| 词 | Left of the player | Synced lyrics panel. |
| Download FAB | Bottom-right corner | Download progress and “save to local”. |

## Where to customize

| Want to change | Where |
|---|---|
| Source list, defaults, groups, auth needs, playability | `sources.py` |
| Cookies / tokens | **登录** panel (recommended) or `cookies.json` |
| Search results per source / per-source timeout | `MUSICDL_SEARCH_SIZE` / `MUSICDL_SEARCH_TIMEOUT` |
| Port / proxy / TLS verification | `PORT` / `MUSICDL_USE_PROXY` / `MUSICDL_VERIFY_SSL` |
| Favorites cap / download-record cap | `MUSICDL_MAX_FAVORITES` / `MUSICDL_MAX_DOWNLOADS` |
| Downloaded audio | `downloads/<source>/` |
| Launch / install | `start.bat` or the root `启动网页面板.bat` |
| Favorites data | UI or `favorites.json` (git-ignored) |
| Play-mode / volume persistence | browser `localStorage` (`musicdl.playmode`, `musicdl.volume`, `musicdl.muted`) |

## Sources

`/api/sources` is generated from `sources.py`, so the UI shows the whole catalog instead of a hardcoded handful:

- **Groups (57 total):** 12 domestic, 16 overseas/free, 6 aggregators, 18 third-party mirrors, 5 audiobook/radio. Four are on by default; **47 are selectable without extra credentials** as of musicdl 2.14.2.
- **Domestic / free / aggregator** groups are selectable. Migu, NetEase, Kuwo and QQ are on by default.
- **No login required:** Qobuz, Deezer, Spotify and YouTube ship with built-in accounts (cookies only improve quality); YouTube needs Node.js.
- **Credentials required:** Suno (`auth_token`). TIDAL needs your own account cookies and Apple Music accepts `media-user-token`, but both stay disabled here because this player cannot serve their stream formats.
- **Optional tools:** SoundCloud/StreetVoice/MOOV/Apple/TIDAL may need FFmpeg/N_m3u8DL-RE/Bento4; the source panel shows a `需工具` badge.

A source is only selectable when it can actually search, stream over HTTP(S), download here, and (when required) has credentials configured. Each source is built lazily and in isolation, so one broken or unconfigured client can never break the others.

## Why it doesn't freeze

musicdl's search is slow because it resolves the **real audio URL for every single result** (multiple network round-trips). A naive blocking `music_client.search()` makes the UI hang for 10–30 seconds. This project avoids that with a few techniques:

- **Per-result streaming.** The backend drives musicdl's `_search` directly, watches the result list it fills in as it resolves each track, and pushes every track to the browser the instant it's ready via Server-Sent Events (SSE). Results appear one by one instead of all at once after a long wait.
- **Concurrent sources.** Each music source runs on its own thread, so fast sources (Migu) show up first and slow ones never block them.
- **Watchdog timeout.** The watchdog covers client initialisation, search-URL construction and per-result resolution. Any source that hangs longer than `PER_SOURCE_TIMEOUT` seconds is dropped and flagged, so one stuck platform can never freeze the whole UI.
- **Instant playback.** The direct URL is already resolved during search, so playback streams through a backend proxy (with HTTP Range support for seeking) — no need to download the full track first.
- **Live download progress.** Chunked downloads report downloaded MB and speed in real time.

## Login / credentials

There is no username/password login. Many clients ship with a built-in premium account, so cookies are optional and mainly improve quality; a few need a token or your own account cookies. Click **登录** in the top source bar; the panel links each entry to the official docs or a helper script.

- **Browser cookie:** most sources accept the whole `Cookie` request header or a dict.
- **Helper scripts:** Kugou/JOOX/Qobuz/TIDAL — `scripts/build_cookies_for_*.py`.
- **App capture:** Bodian `{"uid","token","dev_id"}`; Soda (desktop ≤3.4.0) `{"cookies","device_id","x_helios","x_medusa","iid"}`.
- **Tokens:** Suno `{"auth_token": "..."}` (Authorization Bearer); Deezer `{"arl": "..."}`; SoundCloud `{"oauth_token","client_id"}`.
- **Quark netdisk:** only Mitu/Gequbao/Yinyuedao/Buguyy, via `{"quark_parser_config": {"cookies": "..."}}`.
- **Not in this panel:** Spotify and YouTube do not use cookies. Spotify works out of the box; YouTube needs Node.js.

Saving reloads clients automatically; use 测试 to run a small search. The `↻` button only re-reads `cookies.json` after you edit the file by hand.

Credentials are written only to `cookies.json` on this machine, never returned by the API, and that file is git-ignored. Treat cookies like passwords and never share them.

## Favorites

- Click the ♥ on any result to save it; click again to remove. The **♥ 收藏** button in the top bar opens the favorites drawer.
- Favorites are stored in `favorites.json` on the server (git-ignored) and survive restarts.
- The same song favorited from different sources is merged into one entry; the drawer shows source badges. Merging is heuristic (normalised song name + first artist), so different versions may merge and same-name different songs may stay separate.
- Playing a favorite re-resolves it by searching the recorded sources (`last_source` first), matching by identifier/name/artist/duration. New favorites remember the original search keyword; older or very long titles also fall back to BV/ID and core title fragments. No direct audio URLs or audio files are stored, so audio links never expire — but re-resolution takes a few seconds and can fail if the source is unavailable.
- The drawer shows the **resolution keyword**; click 编辑 to override it, or 重搜 to run a fresh search with that keyword/song name. A successful resolve backfills a working keyword for next time.
- Fallbacks use only the sources recorded with that favorite; there is no global search fallback.
- Playing a favorite appends it to the current queue; there is no “play all” yet.
- `MUSICDL_MAX_FAVORITES` (default 2000) caps the file.

## Run

**Windows (one click).** Double-click `启动网页面板.bat` in the repo root, or `start.bat` in this folder. On first run it creates a local `.venv`, installs dependencies (1–3 minutes), starts the server, and opens the browser. Later runs start instantly.

**Manual.** From this folder, use the repository's musicdl (recommended for this branch):

```bash
pip install -e ../.. flask waitress
python app.py
# open http://127.0.0.1:5000 in your browser
```

Alternatively, `pip install -r requirements.txt` installs musicdl from PyPI. This branch is tested with musicdl **2.14.2**; newer versions may change the registered client list or private `_search` signatures, so update `sources.py` if a source disappears.

The server uses [waitress](https://docs.pylonsproject.org/projects/waitress/) by default. Useful environment variables:

- `PORT=8080` — pick a different port (the app auto-increments when 5000 is busy).
- `MUSICDL_DEV=1` — use the Flask dev server instead (for debugging).
- `MUSICDL_NO_BROWSER=1` — don't auto-open the browser.
- `MUSICDL_USE_PROXY=1` — keep the OS proxy instead of bypassing it.
- `MUSICDL_VERIFY_SSL=1` — restore strict TLS verification (by default the app skips it, matching its audio/cover proxies, so Clash/corporate MITM setups still work).

Downloaded files are saved under `downloads/<source>/`. If dependency installation ever fails, delete the `.venv` folder and run the launcher again.

> ⚠️ You need a network environment that can reach the music platforms. For learning and research only — please respect copyright and each platform's terms of service.

## Portable Windows build

Need to hand this to a Windows user who does not have Python? Build the portable ZIP:

```bash
python portable/build_windows.py
```

Output: `dist/Soundtrack-Portable-v1.zip`. It bundles Python 3.12.1, the pinned dependencies and Node via `nodejs-wheel`; recipients unzip it and double-click `启动 Soundtrack.bat`. Runtime data lives in `data/` next to the app. See [portable/README.md](../../portable/README.md) for details.

## Configuration

Configuration lives in `app.py` (constants/environment variables) and `sources.py` (the client catalog):

- `sources.py` — add/remove clients, change groups/defaults, auth needs and playability.
- `SEARCH_SIZE_PER_SOURCE` (`MUSICDL_SEARCH_SIZE`, default 8) — how many tracks to resolve per source (larger = slower).
- `PER_SOURCE_TIMEOUT` (`MUSICDL_SEARCH_TIMEOUT`, default 35) — per-source timeout in seconds.
- `MAX_TRACKS` (`MUSICDL_MAX_TRACKS`, default 1000) — in-memory resolved-track cap.
- `MAX_DOWNLOADS` (`MUSICDL_MAX_DOWNLOADS`, default 300) — in-memory download-record cap.
- `MAX_FAVORITES` (`MUSICDL_MAX_FAVORITES`, default 2000) — favorites cap.
- `MUSICDL_DATA_DIR` — runtime data root for cookies, favorites, downloads and musicdl work dirs; defaults to the app folder. The portable build sets it to `data/`.
- `COOKIES_FILE` / `FAVORITES_FILE` — `cookies.json` and `favorites.json` under `MUSICDL_DATA_DIR` (default: next to `app.py`).

For member-quality audio, use the **登录** panel or write `cookies.json` directly (see *Login / credentials* above).

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/search?q=&sources=` | Streaming search (Server-Sent Events). |
| GET | `/api/stream/<token>` | Audio proxy with HTTP Range/seek support. |
| GET | `/api/cover/<token>` | Cover-art proxy. |
| GET | `/api/lyric/<token>` | Lyrics for a resolved track. |
| POST | `/api/download` | Start a download for a track token. |
| GET | `/api/download/<id>/progress` | Download progress (Server-Sent Events). |
| GET | `/api/file/<id>` | Save a completed download. |
| GET | `/api/sources` | Full source catalog + capability flags. |
| GET | `/api/credentials` | Credential-capable sources and status. |
| GET | `/api/cookies-status` | Whether each source has a saved credential. |
| POST | `/api/credentials` | Save/clear a credential. |
| POST | `/api/credentials/test` | Build a source and run a tiny search. |
| POST | `/api/reload-cookies` | Re-read `cookies.json` and rebuild clients. |
| GET | `/api/favorites` | List favorites. |
| POST | `/api/favorites` | Favorite a resolved track token. |
| PATCH | `/api/favorites/<id>` | Set/clear the resolution keyword. |
| DELETE | `/api/favorites/<id>` | Remove a favorite. |
| POST | `/api/favorites/<id>/resolve` | Re-resolve a favorite to a playable token. |
| GET | `/api/favorites/<id>/cover` | Cover proxy for a favorite. |
| GET | `/api/health` | Version, source count and limits. |

## Data files & privacy

Set `MUSICDL_DATA_DIR` to move all runtime files (the portable build uses `data/`). By default they live next to `app.py`.

| File / directory | Purpose | Git |
|---|---|---|
| `cookies.json` | Cookies/tokens; never returned by the API | ignored (sensitive) |
| `favorites.json` | Favorites, source identifiers and cover URLs | ignored |
| `downloads/<source>/` | Downloaded audio | ignored |
| `musicdl_outputs/` | musicdl runtime/work directory | ignored |
| `.venv/` | Local Python environment created by the launcher | ignored |
| `screenshot.png` | This UI guide | tracked |

## Troubleshooting

- **No results / a source reports an error:** enable more sources in **音源**, check the **登录** panel, and increase `MUSICDL_SEARCH_TIMEOUT` (default 35s).
- **`CERTIFICATE_VERIFY_FAILED`:** the app skips TLS verification by default for its own requests. If you set `MUSICDL_VERIFY_SSL=1`, either trust your proxy CA or unset it. Use `MUSICDL_USE_PROXY=1` only when your network requires the OS proxy.
- **Port already in use:** the app automatically picks the next free port; otherwise set `PORT`.
- **First-run install fails:** delete `.venv` and run `start.bat` again; it retries mirrors and relaxed TLS automatically.
- **A favorite will not resolve:** click 编辑 to set a shorter/working keyword, use 重搜, or favorite the same song from another source. Recorded sources may be temporarily unavailable.
- **Playback fails:** the source may be HLS/unsupported (`不可播放`) or need tools (`需工具`); try another source. Spotify/YouTube are not in the login panel; YouTube needs Node.js.

## Structure

```
app.py             Flask backend: streaming search (SSE) / audio proxy (Range) / cover proxy / downloads / credentials / favorites / API
sources.py         Full client catalog: groups, defaults, auth needs, playability
favorites.py       Favorite store: key normalization, candidate scoring, atomic JSON persistence
start.bat          Windows launcher: venv, dependency check, waitress
requirements.txt   flask / musicdl / requests / waitress
cookies.example.json  Credential template
screenshot.png     Annotated UI guide
static/index.html  UI markup
static/style.css   Visual styling (dark "recording-studio" theme)
static/app.js      Frontend: source picker / streaming render / spectrum / lyrics / downloads / favorites
README.md          This file
README.zh-CN.md    简体中文说明
```

## Credits & License

Built on [CharlesPikachu/musicdl](https://github.com/CharlesPikachu/musicdl). All search and audio-resolution logic comes from musicdl; this project adds the streaming web UI, player, favorites and download experience.

musicdl is released under the **PolyForm Noncommercial License 1.0.0** — see the repository root [LICENSE](https://github.com/CharlesPikachu/musicdl/blob/master/LICENSE). This example follows the same license; commercial use is not permitted. Use it for learning and research only and respect copyright and each platform's terms of service.
