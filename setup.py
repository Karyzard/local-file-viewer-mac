"""py2app build configuration.

Build:
    python3 setup.py py2app

Output:
    dist/local-file-viewer-mac.app
"""

import os.path
from setuptools import setup

APP = ["launcher.py"]
# Menu-bar PNGs (+ @2x retina) need to live next to launcher.py inside the
# bundle. py2app preserves directory structure when DATA_FILES uses tuples.
_assets_dir = os.path.join(os.path.dirname(__file__) or ".", "assets")
_assets = [os.path.join(_assets_dir, f)
           for f in ("menubar-icon.png", "menubar-icon@2x.png")
           if os.path.isfile(os.path.join(_assets_dir, f))]
DATA_FILES = [("assets", _assets)] if _assets else []

OPTIONS = {
    "argv_emulation": False,
    "plist": {
        "LSUIElement": True,                 # menu bar only, no Dock icon
        "CFBundleName": "lfv",
        "CFBundleDisplayName": "Local File Viewer",
        "CFBundleIdentifier": "cz.simek.lfv",
        "CFBundleVersion": "0.1.0",
        "CFBundleShortVersionString": "0.1.0",
        "NSHighResolutionCapable": True,
    },
    "packages": ["rumps"],
}

# Optional custom icon — drop assets/icon.icns to override the default
_icon = os.path.join(os.path.dirname(__file__) or ".", "assets", "icon.icns")
if os.path.isfile(_icon):
    OPTIONS["iconfile"] = _icon

setup(
    app=APP,
    name="local-file-viewer-mac",
    data_files=DATA_FILES,
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)
