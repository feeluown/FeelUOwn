import os
import sys
import ctypes.util
from PyInstaller.utils.hooks import collect_data_files, collect_entry_point


assets_files = [
    '**/*.png',
    '**/*.qss',
    '**/*.svg',
    '**/*.ico',
    '**/*.icns',
    '**/*.colors',
    '**/*.mo',
    '**/*.ftl',
]
datas, hiddenimports = collect_entry_point('fuo.plugins_v1')

if 'fuo_ytmusic' in hiddenimports:
    hiddenimports.append('ytmusicapi')

# aionowplaying is conditionally imported.
if os.name == 'nt':
    hiddenimports.append('aionowplaying')
    # pyinstaller can't detect 'aionowplaying.interface.windows' is imported.
    hiddenimports.append('aionowplaying.interface.windows')
if sys.platform == 'darwin':
    hiddenimports.append('aionowplaying.interface.macos')
    hiddenimports.append('feeluown.aionowplaying.macos')

# Collect feeluown's resource files, like icons, qss files, etc.
# Collect plugins' resource files.
datas += collect_data_files('feeluown', includes=assets_files)
for pkg in hiddenimports:
    datas += collect_data_files(pkg, includes=assets_files)


# Collect mpv dynamic-link library.
# Windows x64 bundles historically ship mpv-1.dll, while current
# official mpv-player/mpv ARM64 builds only provide libmpv-2.dll.
if os.name == 'nt':
    mpv_dylib_candidates = ('mpv-1.dll', 'libmpv-2.dll', 'mpv-2.dll')
else:
    mpv_dylib_candidates = ('mpv',)
mpv_dylib_path = None
for _candidate in mpv_dylib_candidates:
    mpv_dylib_path = ctypes.util.find_library(_candidate)
    if mpv_dylib_path is not None:
        break
if mpv_dylib_path is None:
    raise SystemExit(
        f"Cannot find mpv library {mpv_dylib_candidates!r}. "
        "Put mpv-1.dll or libmpv-2.dll on PATH (or set MPV_DYLIB_PATH) before bundling."
    )
binaries = [(mpv_dylib_path, '.'), ]
