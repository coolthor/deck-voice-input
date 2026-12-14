#!/usr/bin/env python3
"""System-tray icon (Desktop Mode) for voice_input: shows status, toggles on/off, opens settings."""
import json, subprocess, sys, urllib.request

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap, QBrush, QPen
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

URL = "http://127.0.0.1:8765"
COLORS = {"idle": "#3ecf8e", "recording": "#ff5c5c", "processing": "#f5b83d", "off": "#6b7380", "down": "#6b7380"}
LABEL = {"idle": "待命中", "recording": "錄音中", "processing": "辨識中", "off": "已停用", "down": "服務未執行"}


def api(path, body=None):
    req = urllib.request.Request(URL + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Origin": URL})
    with urllib.request.urlopen(req, timeout=1) as r:
        return json.loads(r.read())


def mic_icon(color):
    px = QPixmap(64, 64); px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = QColor(color)
    p.setBrush(QBrush(c)); p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(22, 6, 20, 34, 10, 10)                 # capsule
    pen = QPen(c, 5); pen.setCapStyle(Qt.PenCapStyle.RoundCap); p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawArc(13, 14, 38, 36, 200 * 16, 140 * 16)             # holder
    p.drawLine(32, 50, 32, 58); p.drawLine(22, 58, 42, 58)    # stand
    p.end()
    return QIcon(px)


class Tray:
    def __init__(self):
        self.icons = {k: mic_icon(v) for k, v in COLORS.items()}
        self.tray = QSystemTrayIcon(self.icons["down"])
        self.menu = QMenu()
        self.a_status = QAction("…"); self.a_status.setEnabled(False)
        self.a_last = QAction("最近：（無）"); self.a_last.triggered.connect(self.copy_last)
        self.a_toggle = QAction("啟用語音輸入"); self.a_toggle.setCheckable(True)
        self.a_toggle.triggered.connect(self.toggle)
        a_open = QAction("開啟設定…"); a_open.triggered.connect(self.open_ui)
        a_restart = QAction("重新啟動服務"); a_restart.triggered.connect(
            lambda: subprocess.Popen(["systemctl", "--user", "restart", "voice-input"]))
        a_quit = QAction("關閉圖示"); a_quit.triggered.connect(QApplication.quit)
        for a in (self.a_status, self.a_last, None, self.a_toggle, a_open, a_restart, None, a_quit):
            self.menu.addSeparator() if a is None else self.menu.addAction(a)
        self._keep = [a_open, a_restart, a_quit]
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda r: self.open_ui() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()
        self.last = ""
        self.timer = QTimer(); self.timer.timeout.connect(self.poll); self.timer.start(400); self.poll()

    def poll(self):
        try:
            s = api("/api/status")
        except Exception:
            self.set("down", "語音輸入：服務未執行"); self.a_toggle.setEnabled(False); return
        key = s["state"] if s["enabled"] else "off"
        bits = [LABEL.get(key, key), f"按鍵 {s['button']}"]
        if not s["controller"] and s["enabled"]: bits.append("手把未連線")
        if s["game"]: bits.append(s["game"])
        self.set(key, "語音輸入：" + " · ".join(bits))
        self.a_toggle.setEnabled(True); self.a_toggle.setChecked(s["enabled"])
        if s["history"]:
            self.last = s["history"][0]["text"]
            short = self.last if len(self.last) <= 24 else self.last[:24] + "…"
            self.a_last.setText(f"複製最近一句：{short}")

    def set(self, key, tip):
        self.tray.setIcon(self.icons.get(key, self.icons["down"])); self.tray.setToolTip(tip)
        self.a_status.setText(tip)

    def toggle(self, on):
        try: api("/api/enabled", {"enabled": on})
        except Exception: pass
        self.poll()

    def open_ui(self):
        subprocess.Popen(["xdg-open", URL])

    def copy_last(self):
        if self.last: QApplication.clipboard().setText(self.last)


if __name__ == "__main__":
    app = QApplication(sys.argv); app.setQuitOnLastWindowClosed(False)
    t = Tray()
    sys.exit(app.exec())
