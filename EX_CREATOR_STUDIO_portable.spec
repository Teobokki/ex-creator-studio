# -*- mode: python ; coding: utf-8 -*-
# Portable build: one standalone .exe (no zip, no install), shipped next to the Setup.
from PyInstaller.utils.hooks import collect_all
d, b, h = collect_all('imageio_ffmpeg')
d2, b2, h2 = collect_all('soundcard')
d, b, h = d + d2, b + b2, h + h2
for _m in ('edge_tts', 'certifi', 'aiohttp', 'yarl', 'multidict', 'frozenlist', 'propcache', 'aiosignal', 'aiohappyeyeballs'):
    _d, _b, _h = collect_all(_m)
    d += _d; b += _b; h += _h
a = Analysis(['ex_creator_studio.py'], datas=[('assets', 'assets')] + d, binaries=b,
             hiddenimports=['ecs_reclink', 'ecs_studio_ui', 'ecs_studio', 'comtypes', 'comtypes.client', 'comtypes.stream', 'winsound', 'PIL.ImageTk', 'ecs_art', 'ecs_art_core', 'ecs_art_icons', 'tkinter.colorchooser', 'tkinter.simpledialog', 'PIL.ImageGrab', 'PIL.ImageFont', 'PIL.ImageDraw', 'ecs_screenrec', 'ecs_anim', 'ecs_emblade', 'ecs_emblade_media', 'edge_tts', 'aiohttp', 'certifi', 'tabulate', 'soundcard', 'soundcard.mediafoundation', 'cffi', '_cffi_backend'] + h,
             excludes=['matplotlib', 'scipy', 'pandas', 'IPython', 'pytest', 'webview', 'fitz', 'pymupdf', 'clr', 'pythonnet'],
             noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='EX CREATOR STUDIO Portable', console=False, upx=False,
          version='version.txt', icon=['assets/logo.ico'], runtime_tmpdir=None)
