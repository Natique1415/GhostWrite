# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

a = Analysis(
    ['main.py'],
    pathex=['src'],
    binaries=[
        ('.gw\\Lib\\site-packages\\llama_cpp\\lib\\llama.dll', 'llama_cpp\\lib'),
        ('.gw\\Lib\\site-packages\\llama_cpp\\lib\\ggml.dll',  'llama_cpp\\lib'),
        ('.gw\\Lib\\site-packages\\llama_cpp\\lib\\llava.dll', 'llama_cpp\\lib'),
        ('.gw\\Lib\\site-packages\\bin\\llama.dll',            'bin'),
    ],
    datas=[
        ('src/ghostwrite/icon.ico', '.'),
    ],
    hiddenimports=[
        'llama_cpp',
        'llama_cpp.llama',
        'llama_cpp.llama_cpp',
        'PyQt6.QtCore',
        'PyQt6.QtGui',
        'PyQt6.QtWidgets',
        'PyQt6.sip',
        'keyboard',
        'pyperclip',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'matplotlib',
        'pandas',
        'scipy',
        # numpy NOT excluded — llama-cpp-python requires it
        'tkinter',
        'unittest',
        'xml',
        'xmlrpc',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='GhostWrite',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=['vcruntime140.dll', 'python3*.dll'],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='src/ghostwrite/icon.ico',
    version='version_info.txt',
    uac_admin=True,        # always request elevation — fixes keyboard global hotkey
)
