<div align="right">

[English](README.md) · **简体中文**

</div>

# 声轨 · Soundtrack

一个基于 [musicdl](https://github.com/CharlesPikachu/musicdl) 的现代化音乐 **搜索 / 下载 / 播放器**（Web 界面）。

音源列表由 `sources.py` 数据驱动，展示 musicdl 注册的全部客户端（截至 musicdl 2.14.2 共 57 个），并按能力分组。**默认开启咪咕、网易云、酷我、QQ**，其余在顶部「音源」面板里一键启用。

![界面导览：音源 / 登录 / 收藏夹](screenshot.png)

截图标出了最常改的三个入口：**音源**（勾选/禁用音源）、**登录**（添加 Cookie/Token）、**收藏夹**。截图为了演示额外启用了几个源；默认只开四个。

## 界面导览 —— 在哪里改

| 控件 | 位置 | 作用 |
|---|---|---|
| 搜索框 | 顶部中间 | 输入歌名或歌手搜索。 |
| 音源 | 左上（红框） | 打开音源面板：启用/禁用、查看分组与 `需登录` / `需工具` / `不可播放` 徽标，点 `↻` 重读 `cookies.json`。 |
| 登录 | 左上（红框） | 打开凭据面板：选源 → 编辑 → 粘贴 Cookie 或 JSON → 保存；可点「测试」。保存后自动重载客户端。 |
| ♥ 收藏 N | 右上（红框） | 打开收藏抽屉：播放/下载/移除、编辑解析关键词、重搜。 |
| 结果行 | 中间 | ♥ 收藏 / ▷ 播放 / ⭳ 下载（鼠标悬停显示）。双击行也可播放。 |
| 播放模式 | 播放键左侧 | 顺序 → 单曲 → 随机。 |
| 播放控制 | 底部中间 | 上一首 / 播放暂停 / 下一首、进度拖动。 |
| 音量/静音 | 底部右侧 | 拖动音量；点喇叭或按 `M` 静音。 |
| 词 | 播放条左侧 | 同步歌词面板。 |
| 下载列表 | 右下角浮动按钮 | 下载进度与「保存到本地」。 |

## 想改什么，去哪里

| 想改什么 | 去哪里 |
|---|---|
| 音源列表、默认项、分组、登录需求、可播放性 | `sources.py` |
| Cookie / Token | **登录** 面板（推荐）或 `cookies.json` |
| 每个源解析数量 / 单源超时 | `MUSICDL_SEARCH_SIZE` / `MUSICDL_SEARCH_TIMEOUT` |
| 端口 / 代理 / TLS 校验 | `PORT` / `MUSICDL_USE_PROXY` / `MUSICDL_VERIFY_SSL` |
| 收藏上限 / 下载记录上限 | `MUSICDL_MAX_FAVORITES` / `MUSICDL_MAX_DOWNLOADS` |
| 下载文件 | `downloads/<源>/` |
| 启动 / 安装 | `start.bat` 或根目录 `启动网页面板.bat` |
| 收藏数据 | UI 或 `favorites.json`（gitignore） |
| 播放模式/音量记忆 | 浏览器 `localStorage`（`musicdl.playmode`、`musicdl.volume`、`musicdl.muted`） |

## 音源

`/api/sources` 由 `sources.py` 生成，UI 展示的是完整目录，而不是硬编码的几个：

- **分组（共 57 个）：** 国内主流 12、海外/免费 16、聚合搜索 6、第三方镜像 18、有声书/电台 5。默认开启 4 个；截至 musicdl 2.14.2，**无额外凭据时可勾选 47 个**。
- **国内主流 / 海外免费 / 聚合搜索**：可勾选，默认开启咪咕、网易云、酷我、QQ。
- **无需登录**：Qobuz、Deezer、Spotify、YouTube 都内置会员账号，Cookie 只影响音质；YouTube 需要 Node.js。
- **需要凭据**：Suno 需要 `auth_token`；TIDAL 需要自有账号 Cookie、苹果音乐接受 `media-user-token`，但两者在本播放器中因流格式不支持而保持禁用。
- **可选工具**：SoundCloud/街声/摩符/苹果音乐/TIDAL 可能需要 FFmpeg/N_m3u8DL-RE/Bento4，音源列表会显示「需工具」徽标。

只有能真正“搜索 + HTTP 播放 + 下载”，并且（需要时）凭据已配置的源才可勾选。每个源独立懒加载，某个源构建失败或被禁用不会影响其他源。

## 为什么不会卡死

musicdl 的搜索很慢，因为它会为**每一条结果**实时解析真正的音频直链（多次网络往返）。如果直接 `music_client.search()` 同步等待，界面会一次性卡住十几到几十秒。本项目用了几个手段规避：

- **逐条流式返回**：后端直接驱动 musicdl 的 `_search`，监听它内部边解析边追加的结果列表，每解析出一首就通过 SSE（Server-Sent Events）立刻推给前端 —— 结果是逐条浮现，而不是整页等待。
- **多源并发**：每个音乐源各自独立线程，快的源（咪咕）先出，慢的源后到，互不阻塞。
- **看门狗超时**：覆盖客户端初始化、搜索 URL 构造和逐条解析；任何源卡住超过 `PER_SOURCE_TIMEOUT` 秒就被丢弃并标记，绝不拖垮整个界面。
- **即点即放**：搜索时已解析出直链，播放走后端代理（支持 Range 拖动进度），无需先下载整首。
- **下载实时进度**：分块下载，实时显示已下载 MB 与速度。

## 登录 / 凭据

项目没有账号密码登录。很多源自带会员账号，Cookie 是可选增强项；少数需要 token 或你自己的账号 Cookie。点顶部「登录」按钮，面板里每条都带官方文档或脚本链接。

- **浏览器 Cookie**：多数源接受整条 `Cookie` 请求头或字典。
- **辅助脚本**：酷狗 / JOOX / Qobuz / TIDAL —— 仓库 `scripts/build_cookies_for_*.py`。
- **App 抓包**：波点 `{"uid","token","dev_id"}`；汽水（≤3.4.0 桌面端）`{"cookies","device_id","x_helios","x_medusa","iid"}`。
- **Token**：Suno `{"auth_token": "..."}`（Authorization Bearer）；Deezer `{"arl": "..."}`；SoundCloud `{"oauth_token","client_id"}`。
- **夸克网盘**：仅米兔/歌曲宝/音乐岛/布谷，`{"quark_parser_config": {"cookies": "..."}}`。
- **不在登录面板**：Spotify 和 YouTube 不使用 Cookie；Spotify 开箱即用，YouTube 需要 Node.js。

保存后会自动重载客户端，可点「测试」跑一个小搜索验证。`↻` 只用于你手动改完 `cookies.json` 后重新读取。

凭据只写入本机 `cookies.json`，接口不会回传明文，且该文件已被 `.gitignore` 忽略。Cookie 等同于密码，请勿分享或提交。

## 收藏

- 搜索结果行点 ♥ 收藏，再点取消；顶栏「♥ 收藏 N」打开收藏抽屉。
- 收藏保存在服务端 `favorites.json`（已 gitignore），重启后仍在。
- 同一首歌从不同源收藏会合并成一条，抽屉里显示源徽标。合并键是「规范化歌名 + 第一歌手」，属于启发式：同名不同版本可能合并，同名不同歌可能分开。
- 播放收藏时会用记录过的源重新搜索解析（优先 `last_source`，按 identifier/歌名/歌手/时长匹配）；新收藏会记住原始搜索关键词，旧收藏或超长标题会回退到 BV/ID 与标题核心片段。不存音频直链和音频文件，所以音频链接不会过期，但解析需要几秒，源不可用时会失败。
- 收藏抽屉会显示「解析关键词」，可点「编辑」覆盖，或点「重搜」用该关键词/歌名重新搜索；解析成功后会回填一个可用关键词，下次更快。
- 只用该收藏记录过的源兜底，不做全局搜索。
- 播放收藏会追加到当前队列，暂不支持「播放全部」。
- `MUSICDL_MAX_FAVORITES`（默认 2000）限制收藏数量。

## 运行

**Windows 一键启动**：双击仓库根目录的 `启动网页面板.bat`，或本目录下的 `start.bat`。首次运行会自动创建 `.venv`、安装依赖（约 1–3 分钟）、启动服务并打开浏览器；之后启动很快。

**手动运行**：在本目录下使用本仓库的 musicdl（本分支推荐）：

```bash
pip install -e ../.. flask waitress
python app.py
# 浏览器打开 http://127.0.0.1:5000
```

也可以 `pip install -r requirements.txt`，这会从 PyPI 安装 musicdl。本分支测试于 musicdl **2.14.2**；升级后客户端列表或私有 `_search` 签名可能变化，如发现某个源消失，请同步更新 `sources.py`。

默认使用 [waitress](https://docs.pylonsproject.org/projects/waitress/) 作为服务器。常用环境变量：

- `PORT=8080` —— 指定端口（5000 被占用时会自动往后找）。
- `MUSICDL_DEV=1` —— 改用 Flask 调试服务器（便于开发）。
- `MUSICDL_NO_BROWSER=1` —— 不自动打开浏览器。
- `MUSICDL_USE_PROXY=1` —— 保留系统代理，而不是默认绕过代理。
- `MUSICDL_VERIFY_SSL=1` —— 恢复严格的 TLS 证书校验（默认跳过校验，与音频/封面代理保持一致，避免 Clash/公司网络中间人证书导致搜索全部失败）。

下载的文件保存在 `downloads/<源>/` 下。若依赖安装失败，删除 `.venv` 文件夹后重新运行启动脚本即可。

> ⚠️ 需要能正常访问各音乐平台的网络环境。本工具仅供学习研究，请尊重版权与各平台条款。

## Windows 便携版

如果对方没有 Python，可以构建便携 ZIP：

```bash
python portable/build_windows.py
```

输出 `dist/Soundtrack-Portable-v1.zip`。内置 Python 3.12.1、锁定依赖和 Node（nodejs-wheel）；对方解压后双击 `启动 Soundtrack.bat` 即可。运行时数据在 `data/` 下。详见 [portable/README.md](../../portable/README.md)。

## 调整

配置分两处：`app.py`（常量/环境变量）和 `sources.py`（客户端目录）：

- `sources.py` —— 增删客户端、调整分组/默认项/登录需求/可播放性。
- `SEARCH_SIZE_PER_SOURCE`（`MUSICDL_SEARCH_SIZE`，默认 8）—— 每个源尝试解析的歌曲数（越大越慢）。
- `PER_SOURCE_TIMEOUT`（`MUSICDL_SEARCH_TIMEOUT`，默认 35）—— 单源超时秒数。
- `MAX_TRACKS`（`MUSICDL_MAX_TRACKS`，默认 1000）—— 内存中已解析曲目的上限。
- `MAX_DOWNLOADS`（`MUSICDL_MAX_DOWNLOADS`，默认 300）—— 内存中下载记录的上限。
- `MAX_FAVORITES`（`MUSICDL_MAX_FAVORITES`，默认 2000）—— 收藏数量上限。
- `MUSICDL_DATA_DIR` —— 运行时数据根目录（Cookie、收藏、下载、musicdl 工作目录）；默认是 app 目录，便携版设为 `data/`。
- `COOKIES_FILE` / `FAVORITES_FILE` —— `MUSICDL_DATA_DIR` 下的 `cookies.json`、`favorites.json`（默认与 `app.py` 同目录）。

如需会员音质，用「登录」面板或直接编辑 `cookies.json`（见上方“登录 / 凭据”）。

## API

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/api/search?q=&sources=` | 流式搜索（SSE）。 |
| GET | `/api/stream/<token>` | 音频代理，支持 Range/拖动。 |
| GET | `/api/cover/<token>` | 封面代理。 |
| GET | `/api/lyric/<token>` | 已解析曲目的歌词。 |
| POST | `/api/download` | 为曲目 token 启动下载。 |
| GET | `/api/download/<id>/progress` | 下载进度（SSE）。 |
| GET | `/api/file/<id>` | 保存已完成的下载。 |
| GET | `/api/sources` | 完整音源目录与能力标记。 |
| GET | `/api/credentials` | 可配置凭据的音源及状态。 |
| GET | `/api/cookies-status` | 每个源是否已配置凭据。 |
| POST | `/api/credentials` | 保存/清除凭据。 |
| POST | `/api/credentials/test` | 构建音源并跑一个小搜索。 |
| POST | `/api/reload-cookies` | 重新读取 `cookies.json` 并重建客户端。 |
| GET | `/api/favorites` | 收藏列表。 |
| POST | `/api/favorites` | 收藏一个曲目 token。 |
| PATCH | `/api/favorites/<id>` | 设置/清除解析关键词。 |
| DELETE | `/api/favorites/<id>` | 删除收藏。 |
| POST | `/api/favorites/<id>/resolve` | 重新解析为可播放 token。 |
| GET | `/api/favorites/<id>/cover` | 收藏封面代理。 |
| GET | `/api/health` | 版本、音源数与限制。 |

## 数据文件与隐私

设置 `MUSICDL_DATA_DIR` 可以把所有运行时文件移走（便携版使用 `data/`）；默认在 `app.py` 同目录。

| 文件 / 目录 | 用途 | Git |
|---|---|---|
| `cookies.json` | Cookie/Token；接口不会回传 | 忽略（敏感） |
| `favorites.json` | 收藏、源标识与封面 URL | 忽略 |
| `downloads/<源>/` | 下载的音频 | 忽略 |
| `musicdl_outputs/` | musicdl 运行时/工作目录 | 忽略 |
| `.venv/` | 启动脚本创建的本地 Python 环境 | 忽略 |
| `screenshot.png` | 本界面导览图 | 跟踪 |

## 排障

- **没有结果 / 某个源报错**：在「音源」里多勾几个源，检查「登录」面板，调大 `MUSICDL_SEARCH_TIMEOUT`（默认 35 秒）。
- **`CERTIFICATE_VERIFY_FAILED`**：应用默认对自己的请求跳过 TLS 校验；如果你设置了 `MUSICDL_VERIFY_SSL=1`，需要信任代理 CA 或取消该变量。只有网络必须走系统代理时才用 `MUSICDL_USE_PROXY=1`。
- **端口被占用**：应用会自动往后找空闲端口；也可以设置 `PORT`。
- **首次安装失败**：删除 `.venv` 后重新运行 `start.bat`，脚本会自动重试镜像和宽松 TLS。
- **收藏解析失败**：点「编辑」换一个更短/可用的关键词，或点「重搜」；也可以从另一个源再收藏同一首。记录过的源可能临时不可用。
- **播放失败**：该源可能是 HLS/不支持播放（`不可播放`）或需要工具（`需工具`），换一个源试试。Spotify/YouTube 不在登录面板；YouTube 需要 Node.js。

## 结构

```
app.py             Flask 后端：流式搜索(SSE) / 音频代理(Range) / 封面代理 / 下载 / 凭据 / 收藏 / API
sources.py         完整音源目录：分组、默认项、登录需求、可播放性
favorites.py       收藏存储：匹配键、候选打分、原子 JSON 持久化
start.bat          Windows 启动器：虚拟环境、依赖检查、waitress
requirements.txt   flask / musicdl / requests / waitress
cookies.example.json  凭据模板
screenshot.png     标注版界面导览
static/index.html  界面结构
static/style.css   视觉样式（深色"录音棚"主题）
static/app.js      前端逻辑：音源选择 / 流式渲染 / 频谱 / 歌词 / 下载 / 收藏
README.md          English
README.zh-CN.md    本文件
```

## 致谢与许可证

基于 [CharlesPikachu/musicdl](https://github.com/CharlesPikachu/musicdl) 构建。所有搜索与音频解析逻辑均来自 musicdl；本项目在其之上提供了流式 Web 界面、播放器、收藏与下载体验。

musicdl 使用 **PolyForm Noncommercial License 1.0.0** —— 见仓库根目录 [LICENSE](https://github.com/CharlesPikachu/musicdl/blob/master/LICENSE)。本示例沿用同一许可证，**禁止商业使用**。仅供学习研究，请尊重版权与各平台条款。
