# -*- mode: python ; coding: utf-8 -*-
#
# DEBUG build spec: console window + symbol info (debug=True). Driven by build_debug.py.
# Shared Analysis config lives in spec_common.py; this file only sets the debug/console
# EXE flags. The release spec (DistrictHeatingSim_Release.spec) is identical except for
# those two flags.

import sys

sys.setrecursionlimit(sys.getrecursionlimit() * 5)
sys.path.insert(0, SPECPATH)  # noqa: F821 - SPECPATH is injected by PyInstaller

from spec_common import ENTRY_SCRIPT, EXCLUDES, HIDDENIMPORTS, drop_unused_qt, get_datas

a = Analysis(
    [ENTRY_SCRIPT],
    pathex=[],
    binaries=[],
    datas=get_datas(),
    hiddenimports=HIDDENIMPORTS,
    hookspath=["hooks"],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=True,
)
a.binaries = drop_unused_qt(a.binaries)
a.datas = drop_unused_qt(a.datas)
pyz = PYZ(a.pure)

# upx=False on purpose: UPX-packed binaries frequently trigger Windows Defender / AV
# false positives on a distributed exe (and UPX isn't installed in the build env anyway).
exe = EXE(
    pyz,
    a.scripts,
    [("v", None, "OPTION")],  # verbose import logging (debug only)
    exclude_binaries=True,
    name="DistrictHeatingSim",
    debug=True,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

# onedir COLLECT. Everything lands in _internal/; build_common.move_user_data_outside()
# lifts the user-editable folders (data/project_data/images/leaflet) to the root afterwards.
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="DistrictHeatingSim",
)
