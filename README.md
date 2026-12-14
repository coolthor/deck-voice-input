# deck-voice-input

Steam Deck 背鍵語音輸入：按住 L4 說話，放開後文字直接貼到目前的視窗或遊戲裡。
辨識完全在本機離線執行，桌面模式和遊戲模式都能用。

> **English summary** — Push-to-talk voice typing for the Steam Deck. Hold a back button (L4 by
> default), speak, release: the text is recognised offline with
> [SenseVoice](https://github.com/FunAudioLLM/SenseVoice) (via
> [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)), put on the clipboard and pasted through a
> virtual keyboard, so it works in Desktop Mode, Gaming Mode, native apps and Proton games.
> Chinese (Mandarin/Cantonese), English, Japanese and Korean are supported. The settings page and
> this README are in Traditional Chinese. Install with `./install.sh`.

<p align="center">
  <img src="docs/settings.png" width="620" alt="語音輸入設定頁面：觸發按鍵、辨識語言、貼上行為與最近辨識的句子">
</p>
<p align="center"><sub>設定頁面（<code>http://127.0.0.1:8765</code>）。畫面中「最近辨識」的句子是示範用的範例文字。</sub></p>

## 功能

- **按住說話**：按住背鍵錄音，放開就辨識並貼上；也可以改成「按一下開始、再按一下結束」。
- **離線辨識**：使用 SenseVoice 模型在 CPU 上執行，不需要網路，聲音不會離開你的 Deck。
- **到處都能用**：桌面模式（KDE）、遊戲模式（gamescope）、原生程式、Proton 遊戲都能貼上。
- **繁體中文輸出**：辨識結果用 OpenCC 轉成台灣用語的繁體字，也可改成香港繁體或不轉換。
- **多語言**：國語、粵語、英文、日文、韓文，或自動偵測。
- **各程式專屬行為**：例如 FFXIV 會先按 Enter 打開聊天框再貼上。用設定檔可以替任何遊戲加規則。
- **設定頁面**：瀏覽器開 `http://127.0.0.1:8765` 就能改按鍵、模式、語言，並看到最近辨識的句子。
- **系統匣圖示**：桌面模式下顯示目前狀態（待命／錄音中／辨識中），可以一鍵停用。
- **自訂按鍵**：任何背鍵或組合鍵（例如 `L4+R4`），可在設定頁面直接「按一下來設定」。

## 需求

- Steam Deck（LCD 或 OLED）與 SteamOS 3。程式直接讀取 Deck 內建手把的訊號，其他掌機不適用。
- 約 700 MB 空間（模型 230 MB，Python 套件約 400 MB）。
- 用到的系統工具 SteamOS 都已內建：`python3`（含 tkinter）、`pw-record`、`pw-play`、`xdotool`。
- 不需要 root，也不用解除 SteamOS 的唯讀鎖定，系統更新後不會被洗掉。

## 安裝

在桌面模式打開 Konsole：

```bash
git clone https://github.com/coolthor/deck-voice-input.git ~/voice-input
cd ~/voice-input
./install.sh
```

安裝程式會做這些事：

1. 在資料夾裡建立 Python 虛擬環境並安裝套件。
2. 下載 SenseVoice 模型到 `models/`。
3. 從 `config.example.json` 建立你自己的 `config.json`。
4. 安裝並啟動使用者層級的 systemd 服務 `voice-input.service`（開機自動執行）。
5. 設定桌面模式登入時自動顯示系統匣圖示。

裝好後按住 **L4** 約 0.3 秒，聽到「嘟」一聲就可以說話，放開後文字會貼到游標所在的位置。

### 在遊戲模式加一個設定捷徑（選用）

想在遊戲模式也能開設定頁面，可以加一個非 Steam 捷徑「語音輸入設定」（用 Flatpak 版 Firefox 開啟）。
**執行前要先關閉 Steam**，不然 Steam 結束時會把修改蓋掉：

```bash
steam -shutdown          # 等 Steam 完全關閉
.venv/bin/python add_steam_settings_shortcut.py
```

再重新開啟 Steam 即可。原本的捷徑檔會自動備份成 `shortcuts.vdf.bak.<時間>`。

## 使用方式

| 動作 | 結果 |
| --- | --- |
| 按住 L4 說話，放開 | 辨識後貼上文字 |
| 輕點一下 L4（不到 0.3 秒） | 不會觸發，避免誤觸 |
| 錄到的聲音太短或沒聽到內容 | 低音提示，不貼任何東西 |

提示音有三種：開始錄音（上升音）、結束錄音（下降音）、失敗或沒聽到（低音）。

建議只用背鍵（L4、R4、L5、R5）當觸發鍵。正面按鍵也可以設定，但按下去時遊戲同樣會收到那個按鍵。

## 設定

最簡單的方式是開設定頁面 `http://127.0.0.1:8765`（或點系統匣的麥克風圖示）。
頁面上改的東西會立刻生效，不用重新啟動。

也可以直接編輯 `config.json`，存檔後幾秒內自動套用：

| 欄位 | 預設 | 說明 |
| --- | --- | --- |
| `button` | `"L4"` | 觸發鍵。可用 `+` 組合，全部按住才觸發，例如 `"L4+R4"` |
| `mode` | `"hold"` | `hold`：按住說、放開結束。`toggle`：按一下開始、再按一下結束 |
| `hold_ms` | `300` | 要按住多久才開始錄音（毫秒），用來防誤觸 |
| `min_sec` | `0.35` | 短於這個秒數的錄音直接丟棄 |
| `max_sec` | `30` | 單次最長錄音秒數，到了會自動結束 |
| `language` | `"zh"` | `zh` 國語、`yue` 粵語、`en`、`ja`、`ko`、`auto` 自動偵測 |
| `opencc` | `"s2twp"` | `s2twp` 繁體（台灣用語）、`s2tw` 繁體（台灣字形）、`s2hk` 繁體（香港）、`none` 不轉換 |
| `beep` | `true` | 是否播放提示音 |
| `everywhere` | `true` | `true`：任何時候都能用。`false`：只有 `profiles` 裡的程式在執行時才監聽按鍵 |
| `enabled` | `true` | 總開關，系統匣和設定頁面切換的就是這個 |
| `port` | `8765` | 設定頁面的連接埠（改了要重新啟動服務；系統匣圖示固定連 8765） |
| `profiles` | 見下 | 各程式專屬的貼上行為 |
| `default` | | 沒有符合任何 profile 時使用的行為 |

可用的按鍵名稱：`L4 R4 L5 R5 L1 R1 L2 R2 L3 R3 A B X Y UP DOWN LEFT RIGHT VIEW MENU QAM STEAM LPAD RPAD`

### 替遊戲加專屬行為

每個 profile 用正規表示式比對正在執行的程式的命令列，符合就套用它的按鍵順序：

```json
{
  "name": "FFXIV",
  "match": ["ffxiv_dx11\\.exe"],
  "before": ["enter"],
  "paste": ["ctrl+v"],
  "after": []
}
```

- `before`：開始錄音**前**送出的按鍵（這裡是按 Enter 打開聊天框）。
- `paste`：貼上用的按鍵。大多數程式是 `ctrl+v`，終端機通常是 `ctrl+shift+v`。
- `after`：貼上**後**送出的按鍵。填 `["enter"]` 就會說完自動送出。

可用的鍵名：`ctrl shift alt meta enter tab esc space backspace delete insert up down left right
slash comma dot minus equal semicolon apostrophe grave backslash`、`a`–`z`、`0`–`9`、`f1`–`f12`。

遊戲模式下，只要 profile 對應的遊戲正在執行就會套用。桌面模式下，只有該程式的視窗在最上層時才套用，
其他視窗使用 `default`。

## 運作原理

```
Deck 手把 (hidraw) ─► 按鍵狀態機 ─► pw-record 錄音 ─► SenseVoice 辨識 ─► OpenCC 轉繁體
                                                                              │
              目標視窗 ◄─ uinput 虛擬鍵盤送出貼上鍵 ◄─ 寫入每個 X display 的剪貼簿 ◄┘
```

- **讀按鍵**：直接讀 Deck 手把的 `hidraw` 裝置，所以不受 Steam Input 的按鍵配置影響，遊戲模式也讀得到背鍵。
- **錄音與提示音**：透過 PipeWire 的 `pw-record` / `pw-play`，使用系統目前的預設麥克風。
- **辨識**：sherpa-onnx 載入 SenseVoice int8 模型，用 4 個 CPU 執行緒，不佔用 GPU。
- **剪貼簿**：遊戲模式的 gamescope 和桌面模式各有自己的 Xwayland，程式會在找到的每個 X display
  上都放一份剪貼簿內容。
- **貼上**：建立一個 uinput 虛擬鍵盤送出按鍵，核心層級的輸入對 Wayland、Xwayland、Proton 遊戲都有效。
- **設定頁面**：內建的小型 HTTP 伺服器，只監聽 `127.0.0.1`，並拒絕其他網站來源的修改請求。

### 檔案說明

| 檔案 | 用途 |
| --- | --- |
| `voice_input.py` | 主程式（背景服務） |
| `webui.py`、`web/index.html` | 設定頁面與 JSON API |
| `tray.py` | 桌面模式的系統匣圖示 |
| `steam_shortcuts.py`、`add_steam_settings_shortcut.py` | 新增遊戲模式的設定捷徑 |
| `config.example.json` | 預設設定；你自己的設定存在 `config.json` |
| `install.sh`、`uninstall.sh` | 安裝與移除 |

## 疑難排解

先看服務狀態和紀錄：

```bash
systemctl --user status voice-input
journalctl --user -u voice-input -f
```

| 狀況 | 處理方式 |
| --- | --- |
| 按了沒反應 | 看紀錄裡有沒有 `controller opened`。顯示 `NOT FOUND` 表示找不到 Deck 手把 |
| 不確定按鍵有沒有被讀到 | 先停掉服務，執行 `.venv/bin/python voice_input.py --detect`，按按鍵會印出名稱 |
| 有提示音但沒貼上文字 | 那個程式的貼上鍵可能不是 Ctrl+V，替它加一個 profile 改 `paste` |
| 辨識結果很差 | 到 SteamOS 音訊設定確認預設輸入裝置是正確的麥克風，並調高輸入音量 |
| 想單獨測試辨識 | `.venv/bin/python voice_input.py --test 某個檔案.wav`（16-bit 單聲道 WAV） |
| 設定頁面打不開 | 服務沒在執行：`systemctl --user restart voice-input` |
| 改了設定檔沒生效 | JSON 格式有誤時會沿用舊設定，紀錄裡會有 `config error` |

## 已知限制

- 貼上是透過剪貼簿，所以會蓋掉你原本複製的內容。
- 純 Wayland（不經 Xwayland）的程式收得到貼上按鍵，但剪貼簿內容是寫在 X 這一側，
  要靠桌面環境同步過去；KDE 桌面模式下正常。
- 桌面模式判斷「目前是哪個程式」是用 `xdotool`，只認得 X 視窗。
- 只支援 Steam Deck 內建手把，不支援外接手把當觸發鍵。
- 首次啟動載入模型需要幾秒，這段時間按鍵不會有反應。

## 移除

```bash
./uninstall.sh      # 停用並移除服務與系統匣自動啟動
rm -rf ~/voice-input
```

如果加過遊戲模式的捷徑，在 Steam 收藏庫裡對它按「管理 → 移除非 Steam 遊戲」。

## 授權與致謝

程式碼以 [MIT 授權](LICENSE) 釋出。

- 語音模型：[SenseVoice](https://github.com/FunAudioLLM/SenseVoice)（FunAudioLLM），安裝時另外下載，
  授權條款見模型資料夾內的 `LICENSE`。
- 推論引擎：[sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)（Apache-2.0）。
- 簡繁轉換：[OpenCC](https://github.com/BYVoid/OpenCC) 與
  [opencc-python-reimplemented](https://github.com/yichen0831/opencc-python)。
- Deck 手把的按鍵位元配置參考 SDL 的 `hidapi_steamdeck` 驅動。

本專案與 Valve、Square Enix 無關。Steam Deck 是 Valve Corporation 的商標。
