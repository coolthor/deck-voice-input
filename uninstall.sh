#!/bin/bash
# Stop and remove the service and tray autostart. The program folder itself is left alone.
systemctl --user disable --now voice-input.service 2>/dev/null
rm -f ~/.config/systemd/user/voice-input.service ~/.config/autostart/voice-input-tray.desktop
systemctl --user daemon-reload
pkill -f "$(dirname "$(readlink -f "$0")")/tray.py" 2>/dev/null
echo "Removed. Delete this folder to remove the program, model and settings."
