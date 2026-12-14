#!/usr/bin/env python3
"""Add a '語音輸入設定' non-Steam shortcut that opens the settings page in Firefox (for Gaming Mode).

Steam must be closed while this runs, otherwise Steam overwrites the file on exit.
"""
import subprocess, sys

import steam_shortcuts as ss

NAME = "語音輸入設定"
EXE = '"/usr/bin/flatpak"'
URL = "http://127.0.0.1:8765"

if subprocess.run(["pgrep", "-x", "steam"], capture_output=True).returncode == 0:
    sys.exit("Steam is running. Close Steam first (steam -shutdown), then run this again.")

path = ss.shortcuts_path()
entries = [e for e in ss.load(path) if e.get("appname", e.get("AppName")) != NAME]
entries.append({
    "appid": ss.appid(EXE, NAME), "appname": NAME, "Exe": EXE, "StartDir": '"/usr/bin/"', "icon": "",
    "ShortcutPath": "", "LaunchOptions": f"run org.mozilla.firefox --new-window {URL}",
    "IsHidden": 0, "AllowDesktopConfig": 1, "AllowOverlay": 1, "OpenVR": 0, "Devkit": 0,
    "DevkitGameID": "", "DevkitOverrideAppID": 0, "LastPlayTime": 0, "FlatpakAppID": "", "sortas": "", "tags": {},
})
ss.save(path, entries)
print("added", NAME, "->", path)
