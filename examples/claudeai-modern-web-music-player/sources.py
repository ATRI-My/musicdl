'''
Function:
    Source catalog for the web player.

    musicdl registers 50+ clients. They are NOT all interchangeable: some need
    login cookies, some need external CLI tools, some are audiobook feeds with
    episode lists, and a few return HLS streams or special stream objects that
    the simple HTTP proxy in app.py cannot serve. This catalog classifies every
    client so the UI can show them all while only enabling the ones that can
    actually search + play + download here.

Author:
    Built on top of CharlesPikachu/musicdl.
'''


def _e(label, group, short, default=False, auth='none', playable=True, kind='song', note='', tools=''):
    return {
        'label': label,
        'group': group,
        'short': short,
        'default': default,
        'auth': auth,          # none | optional | required
        'playable': playable,  # True | False
        'kind': kind,          # song | audiobook
        'note': note,
        'tools': tools,
    }


# Display order is insertion order. Groups are rendered in GROUP_ORDER order.
SOURCE_CATALOG = {
    # ---- 国内主流 ---------------------------------------------------------
    'MiguMusicClient':      _e('咪咕音乐', 'cn', 'Migu', default=True),
    'NeteaseMusicClient':   _e('网易云音乐', 'cn', 'Netease', default=True, auth='optional', note='可选：在「登录」面板配置 Cookie，提升音质'),
    'KuwoMusicClient':      _e('酷我音乐', 'cn', 'Kuwo', default=True, auth='optional', note='可选：在「登录」面板配置 Cookie，提升音质'),
    'QQMusicClient':        _e('QQ音乐', 'cn', 'QQ', default=True, auth='optional', note='可选：在「登录」面板配置 Cookie，提升音质'),
    'KugouMusicClient':     _e('酷狗音乐', 'cn', 'Kugou', auth='optional', note='可选：在「登录」面板配置会员 Cookie（需专用格式）'),
    'QianqianMusicClient':  _e('千千音乐', 'cn', 'Qianqian'),
    'BodianMusicClient':    _e('波点音乐', 'cn', 'Bodian', auth='optional', note='可选：在「登录」面板配置 VIP Cookie（App 抓包）'),
    'SodaMusicClient':      _e('汽水音乐', 'cn', 'Soda', auth='optional', note='可选：在「登录」面板配置会员 Cookie（旧版桌面端抓包）'),
    'FiveSingMusicClient':  _e('5SING音乐', 'cn', 'FiveSing'),
    'BilibiliMusicClient':  _e('哔哩哔哩', 'cn', 'Bilibili', auth='optional', note='可选：在「登录」面板配置 Cookie，提升音质'),
    'StreetVoiceMusicClient': _e('街声', 'cn', 'StreetVoice', auth='optional', playable=False,
                                 note='HLS 流，暂不支持在线播放', tools='FFmpeg'),
    'MOOVMusicClient':      _e('摩音符', 'cn', 'MOOV', auth='optional', playable=False,
                               note='HLS 流，暂不支持在线播放', tools='FFmpeg / N_m3u8DL-RE / Bento4'),

    # ---- 海外 / 免费 / 流媒体 --------------------------------------------
    'AudiusMusicClient':    _e('Audius', 'global', 'Audius'),
    'JamendoMusicClient':   _e('Jamendo', 'global', 'Jamendo'),
    'FMAMusicClient':       _e('FMA', 'global', 'FMA', note='可选：解析播放列表需在「登录」面板配置 Cookie'),
    'CCMixterMusicClient':  _e('ccMixter', 'global', 'CCMixter'),
    'OpenGameArtMusicClient': _e('OpenGameArt', 'global', 'OpenGameArt'),
    'WikimediaCommonsMusicClient': _e('维基共享', 'global', 'Wikimedia'),
    'JioSaavnMusicClient':  _e('JioSaavn', 'global', 'JioSaavn'),
    'JooxMusicClient':      _e('JOOX', 'global', 'Joox', auth='optional', note='可选：在「登录」面板配置 Cookie（推荐脚本生成）'),
    'DeezerMusicClient':    _e('Deezer', 'global', 'Deezer', auth='optional', note='内置会员；可选配置 arl，未配置可能只有试听'),
    'SoundCloudMusicClient': _e('SoundCloud', 'global', 'SoundCloud', auth='optional',
                                note='可选：在「登录」面板配置 oauth_token；需 FFmpeg 等工具',
                                tools='FFmpeg / N_m3u8DL-RE / Bento4'),
    'YouTubeMusicClient':   _e('油管音乐', 'global', 'YouTube',
                               note='内置会员，无需 Cookie；需 Node.js', tools='Node.js'),
    'QobuzMusicClient':     _e('Qobuz', 'global', 'Qobuz', auth='optional',
                               note='内置会员；可选在「登录」面板配置 x-user-auth-token 提升音质'),
    'SpotifyMusicClient':   _e('Spotify', 'global', 'Spotify',
                               note='内置会员，无需 Cookie；依赖第三方解析服务'),
    'SunoMusicClient':      _e('Suno', 'global', 'Suno', auth='required',
                               note='需在「登录」面板配置 auth_token'),
    'AppleMusicClient':     _e('苹果音乐', 'global', 'Apple', auth='required', playable=False,
                               note='需在「登录」面板配置 media-user-token；本播放器暂不支持其流格式',
                               tools='FFmpeg / N_m3u8DL-RE / Bento4 / amdecrypt'),
    'TIDALMusicClient':     _e('TIDAL', 'global', 'TIDAL', auth='required', playable=False,
                               note='需在「登录」面板配置会话信息；本播放器暂不支持其流格式',
                               tools='FFmpeg / N_m3u8DL-RE / Bento4'),

    # ---- 聚合搜索 ---------------------------------------------------------
    'GDStudioMusicClient':  _e('GD音乐台', 'aggregator', 'GDStudio', note='多源聚合接口'),
    'JBSouMusicClient':     _e('煎饼搜', 'aggregator', 'JBSou', note='多源聚合接口'),
    'TuneHubMusicClient':   _e('TuneHub', 'aggregator', 'TuneHub', note='多源聚合接口'),
    'XiaoBaiMusicClient':   _e('小白音乐', 'aggregator', 'XiaoBai', note='多源聚合接口'),
    'MP3JuiceMusicClient':  _e('MP3 Juice', 'aggregator', 'MP3Juice', note='SoundCloud/YouTube 聚合'),
    'MyFreeMP3MusicClient': _e('MyFreeMP3', 'aggregator', 'MyFreeMP3', note='网易云/夸克聚合'),

    # ---- 第三方镜像（默认关闭） ------------------------------------------
    'MituMusicClient':      _e('米兔音乐', 'thirdparty', 'Mitu', note='可选：在「登录」面板配置夸克 Cookie（无损）'),
    'BuguyyMusicClient':    _e('布谷音乐', 'thirdparty', 'Buguyy', note='可选：在「登录」面板配置夸克 Cookie（无损）'),
    'GequbaoMusicClient':   _e('歌曲宝', 'thirdparty', 'Gequbao', note='可选：在「登录」面板配置夸克 Cookie（无损）'),
    'YinyuedaoMusicClient': _e('音乐岛', 'thirdparty', 'Yinyuedao', note='可选：在「登录」面板配置夸克 Cookie（无损）'),
    'XiagebaMusicClient':   _e('下歌吧', 'thirdparty', 'Xiageba'),
    'FangpiMusicClient':    _e('放屁音乐', 'thirdparty', 'Fangpi'),
    'FiveSongMusicClient':  _e('5Song无损', 'thirdparty', 'FiveSong'),
    'KKWSMusicClient':      _e('开开无损', 'thirdparty', 'KKWS'),
    'GequhaiMusicClient':   _e('歌曲海', 'thirdparty', 'Gequhai'),
    'HeishanMusicClient':   _e('黑山音乐', 'thirdparty', 'Heishan'),
    'HTQYYMusicClient':     _e('好听轻音乐', 'thirdparty', 'HTQYY'),
    'TwoT58MusicClient':    _e('爱听音乐网', 'thirdparty', 'TwoT58'),
    'YinyuekuMusicClient':  _e('音乐库', 'thirdparty', 'Yinyueku'),
    'GequkeMusicClient':    _e('歌曲客', 'thirdparty', 'Gequke'),
    'MGMP3MusicClient':     _e('木瓜音乐', 'thirdparty', 'MGMP3'),
    'LeedodoMusicClient':   _e('乐多多', 'thirdparty', 'Leedodo'),
    'SgogoMusicClient':     _e('搜歌网', 'thirdparty', 'Sgogo'),
    'XMFWAVMusicClient':    _e('小蜜蜂音乐', 'thirdparty', 'XMFWAV'),

    # ---- 有声书 / 电台（剧集形式，暂不支持） -----------------------------
    'XimalayaMusicClient':  _e('喜马拉雅', 'audiobook', 'Ximalaya', kind='audiobook', playable=False,
                               note='有声书/剧集，暂不支持在线播放'),
    'LizhiMusicClient':     _e('荔枝FM', 'audiobook', 'Lizhi', kind='audiobook', playable=False,
                               note='有声书/剧集，暂不支持在线播放'),
    'QingtingMusicClient':  _e('蜻蜓FM', 'audiobook', 'Qingting', kind='audiobook', playable=False,
                               note='有声书/剧集，暂不支持在线播放'),
    'LRTSMusicClient':      _e('懒人听书', 'audiobook', 'LRTS', kind='audiobook', playable=False,
                               note='有声书/剧集，暂不支持在线播放'),
    'ITunesMusicClient':    _e('苹果播客', 'audiobook', 'ITunes', kind='audiobook', playable=False,
                               note='播客/剧集，暂不支持在线播放'),
}

GROUP_ORDER = ['cn', 'global', 'aggregator', 'thirdparty', 'audiobook']
GROUP_META = {
    'cn': {'label': '国内主流', 'note': '', 'default_open': True},
    'global': {'label': '海外 / 免费', 'note': '', 'default_open': True},
    'aggregator': {'label': '聚合搜索', 'note': '第三方聚合接口，稳定性取决于服务方', 'default_open': True},
    'thirdparty': {'label': '第三方镜像', 'note': '非官方下载站，稳定性与版权风险自负', 'default_open': False},
    'audiobook': {'label': '有声书 / 电台', 'note': '剧集形式，本播放器暂不支持', 'default_open': False},
}

ALL_SOURCE_IDS = list(SOURCE_CATALOG.keys())
DEFAULT_SOURCES = [sid for sid, meta in SOURCE_CATALOG.items() if meta.get('default')]


# Sources that accept user-supplied credentials (cookies / tokens / Quark config).
# Each entry is {"hint": ..., "doc": ...}; the hint is shown in the login panel
# and the doc link points to the official docs or a helper script.
_DOCS = 'https://musicdl.readthedocs.io/en/latest/Clients.html'
_DOCS_QUARK = 'https://musicdl.readthedocs.io/en/latest/Quickstart.html#scenarios-where-quark-netdisk-login-cookies-are-required'
_SCRIPT_KUGOU = 'https://github.com/CharlesPikachu/musicdl/blob/master/scripts/build_cookies_for_kugou.py'
_SCRIPT_QOBUZ = 'https://github.com/CharlesPikachu/musicdl/blob/master/scripts/build_cookies_for_qobuz.py'
_SCRIPT_JOOX = 'https://github.com/CharlesPikachu/musicdl/blob/master/scripts/build_cookies_for_joox.py'
_SCRIPT_TIDAL = 'https://github.com/CharlesPikachu/musicdl/blob/master/scripts/build_cookies_for_tidal.py'
_QUARK_HINT = '可选：夸克网盘 Cookie，用于无损解析；JSON：{"quark_parser_config":{"cookies":"..."}}。'


def _cred(hint, doc=_DOCS):
    return {'hint': hint, 'doc': doc}


CREDENTIAL_HINTS = {
    'MiguMusicClient': _cred('可选：浏览器登录后，F12 → Network → 复制整条 Cookie；用于会员音质。'),
    'NeteaseMusicClient': _cred('可选：网易云 Cookie（关键项 MUSIC_U、__csrf），用于会员音质。'),
    'KuwoMusicClient': _cred('可选：酷我 Cookie（关键项 kw_token），用于会员音质。'),
    'QQMusicClient': _cred('可选：QQ音乐 Cookie（关键项 uin、qm_keyst、qqmusic_key），用于会员音质。'),
    'KugouMusicClient': _cred('可选：酷狗会员 Cookie。浏览器直接复制容易失效，建议用仓库脚本 build_cookies_for_kugou.py 生成；格式为 KUGOU_API_GUID/MID/MAC/DEV + token/userid/dfid。', _SCRIPT_KUGOU),
    'QianqianMusicClient': _cred('可选：千千音乐 Cookie，用于会员音质。'),
    'BodianMusicClient': _cred('可选：仅接受 VIP 会员 Cookie，需从波点桌面端/App 抓包；格式 {"uid":"...","token":"...","dev_id":"..."}。'),
    'SodaMusicClient': _cred('可选：需从 ≤3.4.0 旧版汽水桌面端抓包；格式 {"cookies":"...","device_id":"...","x_helios":"...","x_medusa":"...","iid":"..."}。'),
    'BilibiliMusicClient': _cred('可选：哔哩哔哩 Cookie，用于更高音质。'),
    'StreetVoiceMusicClient': _cred('可选：街声 Cookie（csrf-token）。'),
    'MOOVMusicClient': _cred('可选：摩音符 Cookie，必须包含 MOOVUUID 和 MTGSESSIONID。'),
    'JooxMusicClient': _cred('可选：建议用仓库脚本 build_cookies_for_joox.py 生成 JOOX 会员 Cookie。', _SCRIPT_JOOX),
    'FMAMusicClient': _cred('可选：解析 FMA 播放列表时需配置 Cookie（default_parse_cookies）。'),
    'DeezerMusicClient': _cred('可选：{"arl":"..."}；未配置或内置会员过期时可能只有约 30s 试听，非会员 128kbps。'),
    'SoundCloudMusicClient': _cred('可选：{"oauth_token":"OAuth ...","client_id":"..."}；下载还需 FFmpeg、N_m3u8DL-RE、Bento4。'),
    'QobuzMusicClient': _cred('内置会员，可直接使用；可选 {"x-user-auth-token":"..."} 提升音质，或用仓库 build_cookies_for_qobuz.py 生成。', _SCRIPT_QOBUZ),
    'SunoMusicClient': _cred('必需：{"auth_token":"..."}，取请求头 Authorization 中 Bearer 后的长 token。'),
    'AppleMusicClient': _cred('可选：{"media-user-token":"..."}；未配置只有 30-90s 预览；完整下载需 FFmpeg/N_m3u8DL-RE，高质量还需 Bento4/amdecrypt。'),
    'TIDALMusicClient': _cred('必需自有账号 Cookie（免费账号即可），建议用 build_cookies_for_tidal.py；含 access_token/refresh_token/user_id/client_id/client_secret 等。', _SCRIPT_TIDAL),
    'MituMusicClient': _cred(_QUARK_HINT, _DOCS_QUARK),
    'BuguyyMusicClient': _cred(_QUARK_HINT, _DOCS_QUARK),
    'GequbaoMusicClient': _cred(_QUARK_HINT, _DOCS_QUARK),
    'YinyuedaoMusicClient': _cred(_QUARK_HINT, _DOCS_QUARK),
}


def is_selectable(source_id, configured=None):
    '''A source can be enabled in this web player only if it is a normal song
    source, its stream is proxyable, and required credentials are present.'''
    meta = SOURCE_CATALOG.get(source_id)
    if not meta:
        return False
    if meta.get('kind') != 'song' or not meta.get('playable', True):
        return False
    if meta.get('auth') == 'required' and source_id not in (configured or {}):
        return False
    return True


def public_credentials(configured=None):
    '''Serialize credential-capable sources for the login panel. Values are
    intentionally never returned: only whether a source is configured.'''
    configured = configured or {}
    out = []
    for sid, entry in CREDENTIAL_HINTS.items():
        meta = SOURCE_CATALOG.get(sid)
        if not meta:
            continue
        out.append({
            'id': sid,
            'label': meta['label'],
            'short': meta['short'],
            'group': meta['group'],
            'required': meta.get('auth') == 'required',
            'configured': bool(configured.get(sid)),
            'hint': entry.get('hint', ''),
            'doc': entry.get('doc', ''),
            'playable': bool(meta.get('playable', True)),
            'selectable': is_selectable(sid, configured),
        })
    return out


def public_sources(configured=None):
    '''Serialize the catalog for /api/sources.'''
    configured = configured or {}
    groups = [
        {'id': gid, 'label': GROUP_META[gid]['label'],
         'note': GROUP_META[gid].get('note', ''),
         'default_open': GROUP_META[gid].get('default_open', True)}
        for gid in GROUP_ORDER
    ]
    sources = []
    for sid, meta in SOURCE_CATALOG.items():
        sources.append({
            'id': sid,
            'label': meta['label'],
            'short': meta['short'],
            'group': meta['group'],
            'default': bool(meta.get('default')),
            'auth': meta.get('auth', 'none'),
            'playable': bool(meta.get('playable', True)),
            'kind': meta.get('kind', 'song'),
            'note': meta.get('note', ''),
            'tools': meta.get('tools', ''),
            'configured': bool(configured.get(sid)),
            'has_credentials': sid in CREDENTIAL_HINTS,
            'selectable': is_selectable(sid, configured),
        })
    return {'groups': groups, 'sources': sources}
