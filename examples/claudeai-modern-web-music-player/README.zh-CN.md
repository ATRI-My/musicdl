<div align="right">

[English](README.md) · **简体中文**

</div>

# 声轨 · Soundtrack

一个基于 [musicdl](https://github.com/CharlesPikachu/musicdl) 的现代化音乐 **搜索 / 下载 / 播放器**（Web 界面）。
音源列表由 `sources.py` 数据驱动，展示 musicdl 注册的全部 57 个客户端，并按能力分组。**默认开启咪咕、网易云、酷我、QQ**，其余在顶部「音源」面板里一键启用。

## 为什么不会卡死

musicdl 的搜索很慢，因为它会为**每一条结果**实时解析真正的音频直链（多次网络往返）。
如果直接 `music_client.search()` 同步等待，界面会一次性卡住十几到几十秒。本项目用了几个手段规避：

- **逐条流式返回**：后端直接驱动 musicdl 的 `_search`，监听它内部边解析边追加的结果列表，
  每解析出一首就通过 SSE（Server-Sent Events）立刻推给前端 —— 结果是逐条浮现，而不是整页等待。
- **多源并发**：每个音乐源各自独立线程，快的源（咪咕）先出，慢的源后到，互不阻塞。
- **看门狗超时**：任何源若卡住超过 `PER_SOURCE_TIMEOUT` 秒就被丢弃并标记，绝不拖垮整个界面。
- **即点即放**：搜索时已解析出直链，播放走后端代理（支持 Range 拖动进度），无需先下载整首。
- **下载实时进度**：分块下载，实时显示已下载 MB 与速度。

## 音源

`/api/sources` 由 `sources.py` 生成，UI 展示的是完整目录，而不是硬编码的几个：

- **国内主流 / 海外免费 / 聚合搜索**：可勾选，默认开启咪咕、网易云、酷我、QQ。
- **无需登录**：Qobuz、Deezer、Spotify、YouTube 都内置会员账号，Cookie 只影响音质；YouTube 需要 Node.js。
- **需要凭据**：Suno 需要 `auth_token`；TIDAL 需要自有账号 Cookie、苹果音乐接受 `media-user-token`，但两者在本播放器中因流格式不支持而保持禁用。
- **可选工具**：SoundCloud/街声/摩符/苹果音乐/TIDAL 可能需要 FFmpeg/N_m3u8DL-RE/Bento4，音源列表会显示「需工具」徽标。

只有能真正“搜索 + HTTP 播放 + 下载”的源才可勾选。每个源独立懒加载，某个源构建失败或被禁用不会影响其他源。

## 登录 / 凭据

项目没有账号密码登录。很多源自带会员账号，Cookie 是可选增强项；少数需要 token 或你自己的账号 Cookie。点顶部「登录」按钮，面板里每条都带官方文档或脚本链接。

- **浏览器 Cookie**：多数源接受整条 `Cookie` 请求头或字典。
- **辅助脚本**：酷狗 / JOOX / Qobuz / TIDAL —— 仓库 `scripts/build_cookies_for_*.py`。
- **App 抓包**：波点 `{"uid","token","dev_id"}`；汽水（≤3.4.0 桌面端）`{"cookies","device_id","x_helios","x_medusa","iid"}`。
- **Token**：Suno `{"auth_token": "..."}`（Authorization Bearer）；Deezer `{"arl": "..."}`；SoundCloud `{"oauth_token","client_id"}`。
- **夸克网盘**：仅米兔/歌曲宝/音乐岛/布谷，`{"quark_parser_config": {"cookies": "..."}}`。

凭据只写入本机 `cookies.json`，接口不会回传明文，且该文件已被 `.gitignore` 忽略。Cookie 等同于密码，请勿分享或提交。

## 收藏

- 搜索结果行点 ♥ 收藏，再点取消；顶栏「♥ 收藏 N」打开收藏抽屉。
- 收藏保存在服务端 `favorites.json`（已 gitignore），重启后仍在。
- 同一首歌从不同源收藏会合并成一条，抽屉里显示源徽标。
- 播放收藏时会用记录过的源重新搜索解析（优先 `last_source`，按 identifier/歌名/歌手/时长匹配）；新收藏会记住原始搜索关键词，旧收藏或超长标题会回退到 BV/ID 与标题核心片段。不存直链和音频，所以链接不会过期，但解析需要几秒，源不可用时会失败。
- 收藏抽屉会显示「解析关键词」，可点「编辑」覆盖，或点「重搜」用该关键词/歌名重新搜索。
- 只用该收藏记录过的源兜底，不做全局搜索。
- `MUSICDL_MAX_FAVORITES`（默认 2000）限制收藏数量。

## 运行

**Windows 一键启动**：双击仓库根目录的 `启动网页面板.bat`，或本目录下的 `start.bat`。首次运行会自动创建 `.venv`、安装依赖（约 1–3 分钟）、启动服务并打开浏览器；之后启动很快。

**手动运行**：

```bash
pip install -r requirements.txt
python app.py
# 浏览器打开 http://127.0.0.1:5000
```

默认使用 [waitress](https://docs.pylonsproject.org/projects/waitress/) 作为服务器。常用环境变量：

- `PORT=8080` —— 指定端口。
- `MUSICDL_DEV=1` —— 改用 Flask 调试服务器（便于开发）。
- `MUSICDL_NO_BROWSER=1` —— 不自动打开浏览器。
- `MUSICDL_USE_PROXY=1` —— 保留系统代理，而不是默认绕过代理。
- `MUSICDL_VERIFY_SSL=1` —— 恢复严格的 TLS 证书校验（默认跳过校验，与音频/封面代理保持一致，避免 Clash/公司网络中间人证书导致搜索全部失败）。

下载的文件保存在 `downloads/<源>/` 下。若依赖安装失败，删除 `.venv` 文件夹后重新运行启动脚本即可。

> ⚠️ 需要能正常访问各音乐平台的网络环境。本工具仅供学习研究，请尊重版权与各平台条款。

## 使用

- 顶部输入关键词搜索，结果逐条流式出现。
- 在顶部「音源」面板切换音源（默认咪咕/网易云/酷我/QQ，共 57 个客户端，已分组并标注能力）。
- 每行：♥ 收藏，▷ 播放，⭳ 下载。双击行也可播放。
- 顶栏「♥ 收藏 N」打开收藏抽屉。
- 底部播放条：上一首 / 播放暂停 / 下一首、进度拖动、音量 + 一键静音、实时频谱。
- 播放模式：播放键左侧按钮循环切换 **顺序 → 单曲 → 随机**；模式和音量会记住。
- 「词」按钮打开同步歌词面板；右下角按钮打开下载列表。
- 快捷键：空格播放/暂停，`M` 静音，`Alt+←/→` 上一首/下一首。

## 结构

```
app.py             Flask 后端：流式搜索(SSE) / 音频代理(Range) / 封面代理 / 下载进度(SSE) / 收藏
sources.py         完整音源目录：分组、默认项、登录需求、可播放性
favorites.py       收藏存储：匹配键、候选打分、原子 JSON 持久化
static/index.html  界面结构
static/style.css   视觉样式（深色"录音棚"主题）
static/app.js      前端逻辑：音源选择 / 流式渲染 / 频谱 / 歌词 / 下载 / 收藏
```

## 调整

`app.py` 顶部常量（均可用环境变量覆盖）：

- `sources.py` —— 增删客户端、调整分组/默认项/登录需求/可播放性。
- `SEARCH_SIZE_PER_SOURCE`（`MUSICDL_SEARCH_SIZE`，默认 8）—— 每个源尝试解析的歌曲数（越大越慢）。
- `PER_SOURCE_TIMEOUT`（`MUSICDL_SEARCH_TIMEOUT`，默认 35）—— 单源超时秒数。
- `MAX_TRACKS`（`MUSICDL_MAX_TRACKS`，默认 1000）—— 内存中已解析曲目的上限。
- `MAX_FAVORITES`（`MUSICDL_MAX_FAVORITES`，默认 2000）—— 收藏数量上限。

如需会员音质，用「登录」面板或直接编辑 `cookies.json`（见上方“登录 / 凭据”）。

## 致谢

基于 [CharlesPikachu/musicdl](https://github.com/CharlesPikachu/musicdl) 构建。所有搜索与音频解析逻辑均来自 musicdl；本项目在其之上提供了流式 Web 界面、播放器与下载体验。
