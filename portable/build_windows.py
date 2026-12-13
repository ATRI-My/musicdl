#!/usr/bin/env python3
'''
Build the Windows portable ZIP for the Soundtrack web player.

Requirements:
    - Windows x64
    - Python 3.12.x (used only on the build machine; recipients need nothing)

Output:
    dist/Soundtrack-Portable-v1/Soundtrack-Portable-v1.zip
'''
import argparse
import os
import shutil
import ssl
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

PY_VERSION = '3.12.1'
PY_URL = f'https://www.python.org/ftp/python/{PY_VERSION}/python-{PY_VERSION}-embed-amd64.zip'
PORTABLE_NAME = 'Soundtrack-Portable-v1'

REPO_ROOT = Path(__file__).resolve().parents[1]
APP_DIR = REPO_ROOT / 'examples' / 'claudeai-modern-web-music-player'
PORTABLE_DIR = REPO_ROOT / 'portable'
DIST_DIR = REPO_ROOT / 'dist'
BUILD_DIR = DIST_DIR / PORTABLE_NAME
CACHE_DIR = DIST_DIR / '_cache'
LOCK_FILE = PORTABLE_DIR / 'requirements-lock.txt'

APP_FILES = [
    'app.py', 'sources.py', 'favorites.py', 'cookies.example.json',
    'README.md', 'README.zh-CN.md', 'screenshot.png',
]
APP_DIRS = ['static']


def log(message):
    print(f'[portable] {message}', flush=True)


def download(url, destination):
    if destination.exists() and destination.stat().st_size > 1_000_000:
        log(f'using cached {destination.name}')
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    log(f'downloading {url}')
    request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(request, timeout=60) as response, open(destination, 'wb') as fp:
            shutil.copyfileobj(response, fp)
    except Exception as err:
        log(f'download failed ({err}); retrying without TLS verification')
        context = ssl._create_unverified_context()
        with urllib.request.urlopen(request, timeout=60, context=context) as response, open(destination, 'wb') as fp:
            shutil.copyfileobj(response, fp)


def install_dependencies(python_dir):
    site_packages = python_dir / 'Lib' / 'site-packages'
    site_packages.mkdir(parents=True, exist_ok=True)
    mirrors = [
        'https://pypi.tuna.tsinghua.edu.cn/simple',
        'https://mirrors.aliyun.com/pypi/simple',
        'https://pypi.org/simple',
    ]

    def pip_install(args):
        common = [
            '--target', str(site_packages), '--no-deps', '--prefer-binary',
            '--disable-pip-version-check', '--no-warn-script-location',
            '--timeout', '60', '--retries', '5', '--progress-bar', 'off',
        ]
        for mirror in mirrors:
            host = mirror.split('/')[2]
            command = [sys.executable, '-m', 'pip', 'install', *args, *common,
                       '-i', mirror, '--trusted-host', host,
                       '--trusted-host', 'pypi.org',
                       '--trusted-host', 'files.pythonhosted.org']
            log(f'pip install via {mirror}')
            if subprocess.call(command) == 0:
                return
            log(f'pip failed via {mirror}; trying next mirror')
        raise SystemExit('dependency installation failed on all mirrors')

    log('installing pinned dependencies (this can take a few minutes)')
    pip_install(['-r', str(LOCK_FILE)])
    # Some packages expect pkg_resources at runtime; the embeddable runtime has no setuptools.
    pip_install(['setuptools', 'wheel'])


def verify_runtime(python_dir):
    python_exe = python_dir / 'python.exe'
    code = (
        'import sys, flask, waitress, musicdl, nodejs_wheel; '
        'print("python", sys.version.split()[0], "musicdl", musicdl.__version__, '
        '"node", nodejs_wheel.__file__)'
    )
    subprocess.check_call([str(python_exe), '-c', code])
    node_exe = python_dir / 'Lib' / 'site-packages' / 'nodejs_wheel' / 'node.exe'
    if not node_exe.exists():
        raise SystemExit(f'node.exe not found: {node_exe}')
    log(f'bundled Node: {node_exe}')


def copy_application(destination):
    destination.mkdir(parents=True)
    for name in APP_FILES:
        source = APP_DIR / name
        if not source.exists():
            raise SystemExit(f'missing app file: {source}')
        shutil.copy2(source, destination / name)
    for name in APP_DIRS:
        shutil.copytree(APP_DIR / name, destination / name)
    log(f'copied app files to {destination}')


def make_zip():
    archive = DIST_DIR / f'{PORTABLE_NAME}.zip'
    if archive.exists():
        archive.unlink()
    log('creating ZIP (this can take a minute)')
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for root, dirs, files in os.walk(BUILD_DIR):
            root_path = Path(root)
            relative = root_path.relative_to(DIST_DIR)
            if not files and not dirs:
                zf.writestr(str(relative) + '/', '')
            for name in files:
                file_path = root_path / name
                zf.write(file_path, str(file_path.relative_to(DIST_DIR)))
    size_mb = archive.stat().st_size / (1024 * 1024)
    log(f'done: {archive} ({size_mb:.1f} MB)')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python-zip', type=Path, help='use a local Python embeddable zip')
    args = parser.parse_args()

    if os.name != 'nt':
        raise SystemExit('This build script only supports Windows.')
    if sys.version_info[:2] != (3, 12):
        raise SystemExit(f'Build with Python 3.12.x (current: {sys.version.split()[0]}).')

    if BUILD_DIR.exists():
        log(f'removing old build: {BUILD_DIR}')
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True)

    python_dir = BUILD_DIR / 'python'
    zip_path = args.python_zip or (CACHE_DIR / f'python-{PY_VERSION}-embed-amd64.zip')
    if args.python_zip:
        zip_path = args.python_zip.resolve()
        log(f'using local Python zip: {zip_path}')
    else:
        download(PY_URL, zip_path)
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(python_dir)

    pth_files = list(python_dir.glob('python*._pth'))
    if not pth_files:
        raise SystemExit('python*._pth not found in the embeddable Python zip')
    pth_files[0].write_text(
        'python312.zip\n.\nLib\\site-packages\n..\\app\nimport site\n', encoding='utf-8')

    install_dependencies(python_dir)
    verify_runtime(python_dir)

    copy_application(BUILD_DIR / 'app')
    (BUILD_DIR / 'data').mkdir()
    shutil.copy2(REPO_ROOT / 'LICENSE', BUILD_DIR / 'LICENSE')
    shutil.copy2(PORTABLE_DIR / 'launcher.bat', BUILD_DIR / '启动 Soundtrack.bat')
    shutil.copy2(PORTABLE_DIR / '使用说明.txt', BUILD_DIR / '使用说明.txt')

    make_zip()


if __name__ == '__main__':
    main()
