#!/bin/bash
# Install deck-voice-input for the current user. No root needed; safe to run again.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
HERE=$PWD
MODEL=sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17
MODEL_URL=https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/$MODEL.tar.bz2

for c in python3 pw-record pw-play xdotool curl tar; do
  command -v "$c" >/dev/null || { echo "missing command: $c" >&2; exit 1; }
done
python3 -c 'import tkinter' 2>/dev/null || { echo "python3 has no tkinter" >&2; exit 1; }

echo "==> Python environment"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

echo "==> SenseVoice model (about 230 MB)"
if [ ! -f "models/$MODEL/model.int8.onnx" ]; then
  mkdir -p models
  curl -L --fail --progress-bar "$MODEL_URL" | tar -xj -C models
fi

[ -f config.json ] || cp config.example.json config.json

echo "==> systemd user service"
mkdir -p ~/.config/systemd/user
cat > ~/.config/systemd/user/voice-input.service <<EOF
[Unit]
Description=Steam Deck back-button push-to-talk voice input (SenseVoice)
After=pipewire.service

[Service]
ExecStart=$HERE/.venv/bin/python -u $HERE/voice_input.py
Restart=always
RestartSec=5
Nice=5

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable voice-input.service
systemctl --user restart voice-input.service

echo "==> Desktop Mode tray icon (autostart)"
mkdir -p ~/.config/autostart
cat > ~/.config/autostart/voice-input-tray.desktop <<EOF
[Desktop Entry]
Type=Application
Name=語音輸入（系統匣）
Exec=$HERE/.venv/bin/python $HERE/tray.py
Icon=audio-input-microphone
X-KDE-autostart-after=panel
EOF

cat <<EOF

Done. Hold L4 and speak; release to paste.
Settings page : http://127.0.0.1:8765
Service log   : journalctl --user -u voice-input -f
Gaming Mode settings shortcut (optional, Steam must be closed):
  .venv/bin/python add_steam_settings_shortcut.py
EOF
