# Soundtrack 便携版构建（Windows）

面向没有 Python 的用户：把 Python 运行时、全部依赖和应用打包成一个 ZIP，对方解压后双击即可使用。

## 产物

```
dist/
├─ Soundtrack-Portable-v1/
│  ├─ python/                  # 嵌入式 Python 3.12.1 + site-packages
│  ├─ app/                     # app.py / sources.py / favorites.py / static/ ...
│  ├─ data/                    # 运行时数据（cookies.json / favorites.json / downloads/）
│  ├─ LICENSE
│  ├─ 使用说明.txt
│  └─ 启动 Soundtrack.bat
└─ Soundtrack-Portable-v1.zip
```

`dist/` 已在 `.gitignore` 中，构建产物不会进仓库。

## 构建

要求：Windows x64，Python **3.12.x**（仅构建机需要），可访问 Python.org 和 PyPI。

```bash
python portable/build_windows.py
```

可选：如果 Python 嵌入式包下载失败，先手动下载再传入：

```bash
python portable/build_windows.py --python-zip C:\path\to\python-3.12.1-embed-amd64.zip
```

脚本会：

1. 下载/解压 `python-3.12.1-embed-amd64.zip`
2. 配置 `python312._pth`（启用 `Lib\site-packages`）
3. 按 `portable/requirements-lock.txt` 把依赖装到 `python\Lib\site-packages`
4. 校验 `musicdl` 版本和 `nodejs_wheel\node.exe`
5. 复制应用、`LICENSE`、启动脚本和说明
6. 生成 `dist/Soundtrack-Portable-v1.zip`

## 运行时约定

- 启动脚本设置 `MUSICDL_DATA_DIR=<便携目录>\data`，所有数据写在 `data/`：
  - `cookies.json`（敏感）
  - `favorites.json`
  - `downloads/`
  - `musicdl_outputs/`
- 启动脚本把 `python\Lib\site-packages\nodejs_wheel` 加入 `PATH`，YouTube 源使用的是这个内置 Node。
- 和开发机保持一致：**不额外打包** FFmpeg / N_m3u8DL-RE / Bento4；依赖这些工具的源仍会显示“需工具”，和当前开发环境行为一致。
- 只支持 Windows x64；没有 macOS/Linux 包。

## 验证清单

在没有安装 Python/Node 的 Windows 上：

1. 解压到可写目录（不要放 `Program Files`）。
2. 双击 `启动 Soundtrack.bat`，浏览器自动打开。
3. `data/` 正常生成；搜索、播放、拖动进度、下载、登录、收藏。
4. 关闭黑窗口后服务停止；重新打开，收藏仍在。
5. 检查 ZIP 中不包含 `cookies.json`、`favorites.json`、`.venv`、下载文件。

本地快速检查（不需要另一台机器）：

```bat
cd dist\Soundtrack-Portable-v1
set MUSICDL_NO_BROWSER=1
set PORT=5090
启动 Soundtrack.bat
```

然后访问 `http://127.0.0.1:5090/api/health`，确认 `musicdl` 版本为 `2.14.2`。

## 许可

打包内容包含 [musicdl](https://github.com/CharlesPikachu/musicdl)，使用 **PolyForm Noncommercial License 1.0.0**。只能非商业分发/使用；请保留 `LICENSE` 和 `使用说明.txt`。
