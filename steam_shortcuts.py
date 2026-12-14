"""Minimal reader/writer for Steam's binary shortcuts.vdf (non-Steam shortcuts). Stdlib only."""
import shutil, struct, time, zlib
from pathlib import Path

STEAM = Path.home() / ".local/share/Steam"


def shortcuts_path():
    """shortcuts.vdf of the most recently used Steam account."""
    users = [u for u in (STEAM / "userdata").iterdir() if (u / "config").is_dir() and u.name != "0"]
    if not users:
        raise SystemExit("no Steam user found under ~/.local/share/Steam/userdata")
    return max(users, key=lambda u: u.stat().st_mtime) / "config/shortcuts.vdf"


def parse(b, i=0):
    d = {}
    while True:
        t = b[i]; i += 1
        if t == 8:
            return d, i
        j = b.index(0, i); k = b[i:j].decode("utf-8", "surrogateescape"); i = j + 1
        if t == 0:
            d[k], i = parse(b, i)
        elif t == 1:
            j = b.index(0, i); d[k] = b[i:j].decode("utf-8", "surrogateescape"); i = j + 1
        elif t == 2:
            d[k] = struct.unpack("<i", b[i:i + 4])[0]; i += 4
        else:
            raise ValueError(f"unsupported vdf type {t}")


def dump(d):
    out = b""
    for k, v in d.items():
        kb = k.encode("utf-8", "surrogateescape") + b"\0"
        if isinstance(v, dict):
            out += b"\0" + kb + dump(v)
        elif isinstance(v, int):
            out += b"\2" + kb + struct.pack("<i", v)
        else:
            out += b"\1" + kb + v.encode("utf-8", "surrogateescape") + b"\0"
    return out + b"\x08"


def load(path):
    if not path.exists():
        return []
    root, _ = parse(path.read_bytes())
    return list(root["shortcuts"].values())


def save(path, entries):
    """Write entries back, keeping a timestamped backup of the previous file."""
    if path.exists():
        shutil.copy2(path, f"{path}.bak.{time.strftime('%Y%m%d%H%M%S')}")
    path.write_bytes(b"\0shortcuts\0" + dump({str(i): v for i, v in enumerate(entries)}) + b"\x08")


def appid(exe, name):
    """Steam's id for a non-Steam shortcut, as the signed int32 stored in the file."""
    u = (zlib.crc32((exe + name).encode()) & 0xFFFFFFFF) | 0x80000000
    return struct.unpack("<i", struct.pack("<I", u))[0]
