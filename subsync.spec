# subsync.spec
import os
from PyInstaller.building.build_main import Analysis, PYZ, EXE, COLLECT

block_cipher = None

a = Analysis(
    ['app_window.py'],
    pathex=['.'],
    binaries=[],
    datas=[
        ('frontend/dist', 'frontend/dist'),
        ('assets', 'assets'),
        ('src', 'src'),
        ('bin', 'bin'),
    ],
    hiddenimports=[
        'uvicorn.logging',
        'uvicorn.loops',
        'uvicorn.loops.auto',
        'uvicorn.protocols',
        'uvicorn.protocols.http',
        'uvicorn.protocols.http.auto',
        'uvicorn.protocols.websockets',
        'uvicorn.protocols.websockets.auto',
        'uvicorn.lifespan',
        'uvicorn.lifespan.on',
        'fastapi',
        'multipart',
        'webview',
        'webview.platforms.winforms',
        'clr',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'gradio',
        'gradio_client',
        'pandas',
        'pydub',
        'matplotlib',
        'IPython',
        'jupyter',
        'notebook',
        'pytest',
        'tkinter',
        '_tkinter',
    ],
    cipher=block_cipher,
    noarchive=False,
)

# ── Filter datas — chỉ bỏ file rác rõ ràng ──────────────────────────────────
EXCLUDE_DATA_PATTERNS = [
    'demo.gif',
    'demo.mp4',
    '__pycache__',
]

def should_exclude_data(src):
    src_lower = src.lower()
    return any(pat.lower() in src_lower for pat in EXCLUDE_DATA_PATTERNS)

a.datas = [d for d in a.datas if not should_exclude_data(d[0])]

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='SubSync',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='SubSync',
)