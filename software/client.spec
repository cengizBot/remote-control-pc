# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ['client.py'],
    pathex=[],
    binaries=[],
    datas=[('image.ico', '.')],  # Inclut image.ico dans le bundle
    hiddenimports=['mss', 'cv2', 'pyaudio', 'numpy', 'pyautogui', 'websockets', 'asyncio'],  # Ajoute les dépendances explicites
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='client',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,  # Compression UPX activée, mais attention à ne pas compresser DLL critiques
    upx_exclude=['vcruntime140.dll', 'msvcp140.dll'],  # Exclut certaines DLL pour éviter corruption
    runtime_tmpdir=None,
    console=False,  # Pas de console (fenêtre GUI seulement)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['image.ico'],
)