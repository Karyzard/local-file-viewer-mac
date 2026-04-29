"""py2app build configuration.

Build:
    python3 setup.py py2app

Output:
    dist/local-file-viewer-mac.app
"""

import os.path
from setuptools import setup

APP = ["launcher.py"]
DATA_FILES = []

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
