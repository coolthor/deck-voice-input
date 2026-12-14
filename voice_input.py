#!/usr/bin/env python3
"""
Steam Deck push-to-talk voice input — works in Desktop Mode and Gaming Mode, any app/game.

Hold the back button (default L4) -> record mic -> release -> SenseVoice (offline, CPU)
-> Traditional Chinese (Taiwan) -> X clipboard on every Xwayland display -> paste keys sent
through a uinput virtual keyboard (reaches Wayland apps, Xwayland and Proton games alike).

Per-app behaviour (e.g. FFXIV: press Enter first to open chat) lives in config.json,
which is reloaded automatically when saved.

  voice_input.py            run the daemon
  voice_input.py --detect   print controller bit changes (to verify button masks)
  voice_input.py --test F   transcribe a wav file and exit
"""
import argparse, fcntl, glob, json, os, re, select, struct, subprocess, sys, threading, time, queue, wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config.json"
MODEL_DIR = HERE / "models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17"
# Steam Deck input report (SDL hidapi_steamdeck layout): uint32 buttonsL at offset 8, buttonsH at 12.
# Read as one uint64: bit = buttonsL | buttonsH << 32.
_L = {"R2": 0x1, "L2": 0x2, "R1": 0x4, "L1": 0x8, "Y": 0x10, "B": 0x20, "X": 0x40, "A": 0x80,
      "UP": 0x100, "RIGHT": 0x200, "LEFT": 0x400, "DOWN": 0x800, "VIEW": 0x1000, "STEAM": 0x2000,
      "MENU": 0x4000, "L5": 0x8000, "R5": 0x10000, "LPAD": 0x20000, "RPAD": 0x40000,
      "L3": 0x400000, "R3": 0x4000000}
_H = {"L4": 0x200, "R4": 0x400, "QAM": 0x40000}
BUTTONS = {**_L, **{k: v << 32 for k, v in _H.items()}}


def combo_mask(spec):
    """'L4+R4' -> bitmask (all bits must be down). Unknown names raise KeyError."""
    m = 0
    for n in str(spec).upper().replace(" ", "").split("+"):
        m |= BUTTONS[n]
    return m


def read_buttons(rep):
    return struct.unpack_from("<Q", rep, 8)[0]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


class Config:
    def __init__(self):
        self.mtime = 0; self.data = {}; self.reload()

    def reload(self):
        try:
            m = CONFIG_PATH.stat().st_mtime
            if m != self.mtime:
                self.data = json.loads(CONFIG_PATH.read_text(encoding="utf-8")); self.mtime = m
                log("config loaded: button", self.data.get("button"))
        except Exception as e:
            log("config error (keeping previous):", e)

    def __getitem__(self, k):
        return self.data[k]

    def get(self, k, d=None):
        return self.data.get(k, d)


CFG = None


# ---------------------------------------------------------------- processes / displays
def proc_env(pid):
    try:
        raw = open(f"/proc/{pid}/environ", "rb").read().decode("utf-8", "replace")
        return dict(kv.split("=", 1) for kv in raw.split("\0") if "=" in kv)
    except OSError:
        return {}


def proc_cmd(pid):
    try:
        return open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode("utf-8", "replace")
    except OSError:
        return ""


def my_pids():
    uid = os.getuid()
    for d in glob.glob("/proc/[0-9]*"):
        try:
            if os.stat(d).st_uid == uid:
                yield int(d[6:])
        except OSError:
            pass


def scan():
    """-> (displays {DISPLAY: XAUTHORITY}, running profile matches [(profile, pid, DISPLAY)], gaming_mode)"""
    displays, running, gaming = {}, [], False
    profs = CFG.get("profiles", [])
    pats = [(p, [re.compile(m, re.I) for m in p.get("match", [])]) for p in profs]
    for pid in my_pids():
        cmd = proc_cmd(pid)
        if not cmd:
            continue
        if re.match(r"\S*gamescope(-wl)?\s", cmd) or cmd.startswith("gamescope"):
            gaming = True
        hit = [p for p, ps in pats if any(x.search(cmd) for x in ps)]
        env = proc_env(pid)
        d = env.get("DISPLAY")
        if d:
            displays.setdefault(d, env.get("XAUTHORITY"))
        for p in hit:
            running.append((p, pid, d))
    for s in glob.glob("/tmp/.X11-unix/X*"):
        displays.setdefault(":" + s.rsplit("X", 1)[1], None)
    return displays, running, gaming


def active_x_pid(display, xauth):
    env = dict(os.environ, DISPLAY=display)
    if xauth: env["XAUTHORITY"] = xauth
    try:
        r = subprocess.run(["xdotool", "getactivewindow", "getwindowpid"], env=env,
                           capture_output=True, text=True, timeout=1)
        return int(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None
    except Exception:
        return None


def pick_profile(displays, running, gaming):
    """Which profile applies to the window that will receive the paste?"""
    if not running:
        return CFG["default"]
    if gaming:  # gamescope: the running game is what's on screen
        return running[0][0]
    for p, pid, d in running:  # desktop: only if that app's X window is focused
        apid = active_x_pid(d or ":0", displays.get(d or ":0"))
        if apid and any(re.search(m, proc_cmd(apid), re.I) for m in p.get("match", [])):
            return p
    return CFG["default"]


# ---------------------------------------------------------------- controller
def open_deck_hidraw():
    for h in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            if "Steam Controller" not in open(h + "/device/uevent").read():
                continue
            fd = os.open("/dev/" + os.path.basename(h), os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            continue
        r, _, _ = select.select([fd], [], [], 0.3)
        if r:
            try:
                d = os.read(fd, 64)
                if len(d) == 64 and d[2] == 0x09:
                    return fd
            except OSError:
                pass
        os.close(fd)
    return None


# ---------------------------------------------------------------- virtual keyboard (uinput)
KEYCODES = {"esc": 1, "minus": 12, "equal": 13, "backspace": 14, "tab": 15, "enter": 28, "return": 28,
            "ctrl": 29, "shift": 42, "alt": 56, "space": 57, "slash": 53, "comma": 51, "dot": 52,
            "semicolon": 39, "apostrophe": 40, "grave": 41, "backslash": 43, "meta": 125, "super": 125,
            "insert": 110, "delete": 111, "up": 103, "down": 108, "left": 105, "right": 106}
for i, c in enumerate("1234567890"): KEYCODES[c] = 2 + i
for row, start in (("qwertyuiop", 16), ("asdfghjkl", 30), ("zxcvbnm", 44)):
    for i, c in enumerate(row): KEYCODES[c] = start + i
for i in range(10): KEYCODES[f"f{i+1}"] = 59 + i
KEYCODES["f11"], KEYCODES["f12"] = 87, 88


class VKeyboard:
    UI_SET_EVBIT, UI_SET_KEYBIT, UI_DEV_CREATE = 0x40045564, 0x40045565, 0x5501

    def __init__(self):
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        fcntl.ioctl(self.fd, self.UI_SET_EVBIT, 0x01)  # EV_KEY
        for code in set(KEYCODES.values()):
            fcntl.ioctl(self.fd, self.UI_SET_KEYBIT, code)
        dev = struct.pack("80sHHHHi", b"deck-voice-input keyboard", 0x06, 0x1234, 0x5678, 1, 0) + b"\0" * (256 * 4)
        os.write(self.fd, dev)
        fcntl.ioctl(self.fd, self.UI_DEV_CREATE)
        time.sleep(0.3)

    def _ev(self, typ, code, val):
        t = time.time()
        os.write(self.fd, struct.pack("llHHi", int(t), int((t % 1) * 1e6), typ, code, val))

    def combo(self, spec):
        codes = [KEYCODES[k.strip().lower()] for k in spec.split("+")]
        for c in codes: self._ev(1, c, 1); self._ev(0, 0, 0); time.sleep(0.012)
        for c in reversed(codes): self._ev(1, c, 0); self._ev(0, 0, 0); time.sleep(0.012)

    def run(self, specs):
        for s in specs:
            self.combo(s); time.sleep(0.04)


# ---------------------------------------------------------------- clipboard (Tk per X display)
class Clipboard:
    def __init__(self):
        self.roots = {}

    def sync(self, displays):
        import tkinter
        for d, xa in displays.items():
            if d in self.roots:
                continue
            if xa: os.environ["XAUTHORITY"] = xa
            try:
                r = tkinter.Tk(screenName=d); r.withdraw(); self.roots[d] = r
                log("clipboard owner on DISPLAY", d)
            except Exception as e:
                self.roots[d] = None  # unreachable; don't retry every tick
        for d in [d for d in self.roots if d not in displays]:
            self._drop(d)

    def _drop(self, d):
        r = self.roots.pop(d, None)
        try: r and r.destroy()
        except Exception: pass

    def pump(self):
        for d, r in list(self.roots.items()):
            if r is None: continue
            try: r.update()
            except Exception: self._drop(d)

    def set(self, text):
        for d, r in list(self.roots.items()):
            if r is None: continue
            try: r.clipboard_clear(); r.clipboard_append(text); r.update()
            except Exception: self._drop(d)


# ---------------------------------------------------------------- audio
BEEPS = {}


def make_beeps():
    for name, freqs in (("start", (660, 990)), ("stop", (990, 660)), ("err", (300, 300))):
        p = HERE / f"beep_{name}.wav"
        if not p.exists():
            sr = 24000
            tone = np.concatenate([np.sin(2 * np.pi * f * np.arange(int(sr * .07)) / sr) for f in freqs])
            tone = (tone * np.hanning(len(tone)) * 0.25 * 32767).astype("<i2")
            with wave.open(str(p), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(tone.tobytes())
        BEEPS[name] = str(p)


def beep(name):
    if CFG.get("beep", True) and name in BEEPS:
        subprocess.Popen(["pw-play", BEEPS[name]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Recorder:
    def start(self):
        self.buf = bytearray()
        self.p = subprocess.Popen(["pw-record", "--rate", "16000", "--channels", "1", "--format", "s16",
                                   "--raw", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.t = threading.Thread(target=self._pump, daemon=True); self.t.start()

    def _pump(self):
        while True:
            b = self.p.stdout.read(3200)
            if not b: break
            self.buf += b

    def stop(self):
        time.sleep(0.15)
        self.p.terminate(); self.p.wait(); self.t.join(1)
        return np.frombuffer(bytes(self.buf[: len(self.buf) // 2 * 2]), dtype="<i2").astype(np.float32) / 32768


class ASR:
    def __init__(self):
        import sherpa_onnx
        from opencc import OpenCC
        self.lang = CFG.get("language", "zh")
        self.rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(MODEL_DIR / "model.int8.onnx"), tokens=str(MODEL_DIR / "tokens.txt"),
            language=self.lang, use_itn=True, num_threads=4)
        self.conv = CFG.get("opencc", "s2twp")
        self.cc = OpenCC(self.conv) if self.conv != "none" else None

    def __call__(self, samples, sr=16000):
        s = self.rec.create_stream(); s.accept_waveform(sr, samples); self.rec.decode_stream(s)
        t = s.result.text.strip()
        return self.cc.convert(t) if self.cc else t


# ---------------------------------------------------------------- shared state (for web UI / tray)
class Shared:
    def __init__(self):
        import collections
        self.lock = threading.Lock()
        self.state = "idle"; self.profile = ""; self.controller = False; self.game = ""
        self.history = collections.deque(maxlen=30)
        self.capture = None          # None | {"active": bool, "mask": int, "result": str|None, "t": float}
        self.reload = threading.Event()

    def status(self):
        with self.lock:
            cap = None
            if self.capture:
                cap = {"active": self.capture["active"], "result": self.capture["result"]}
            return {"enabled": CFG.get("enabled", True), "state": self.state, "profile": self.profile,
                    "controller": self.controller, "game": self.game, "button": CFG.get("button"),
                    "history": list(self.history)[::-1], "capture": cap}


SH = None


def mask_names(m):
    return "+".join(n for n, b in BUTTONS.items() if m & b)


# ---------------------------------------------------------------- main loop
def run():
    global CFG, SH
    CFG = Config(); SH = Shared(); make_beeps()
    log("loading SenseVoice ..."); asr = ASR(); log("ready")
    sys.path.insert(0, str(HERE)); import webui; webui.serve(SH, CFG, CONFIG_PATH, combo_mask, port=CFG.get("port", 8765))
    kb = VKeyboard(); clip = Clipboard(); rec = Recorder()
    fd = None; last = 0; profile = None
    state = "idle"   # idle -> pending (combo down, waiting hold_ms) -> rec -> (toggle: wait release / wait 2nd press)
    t_press = t_rec = 0; released_since_start = False; mask = 0x200 << 32
    displays, running, gaming = {}, [], False
    jobs, done = queue.Queue(), queue.Queue()

    def set_state(st, prof=None):
        with SH.lock:
            SH.state = st
            if prof is not None: SH.profile = prof

    def worker():
        while True:
            audio, prof = jobs.get()
            t = time.time(); text = asr(audio)
            if not re.sub(r"[\s\W_]+", "", text):  # punctuation only (e.g. lone "。") -> nothing heard
                text = ""
            log(f"[{prof['name']}] {len(audio)/16000:.1f}s audio, asr {time.time()-t:.2f}s: {text!r}")
            if text:
                with SH.lock:
                    SH.history.append({"t": time.strftime("%H:%M:%S"), "text": text, "profile": prof["name"]})
            done.put((text, prof))
    threading.Thread(target=worker, daemon=True).start()

    while True:
        now = time.time()
        if (now - last > 3 or SH.reload.is_set()) and state == "idle":
            last = now; SH.reload.clear(); CFG.reload()
            if CFG.get("language", "zh") != asr.lang or CFG.get("opencc", "s2twp") != asr.conv:
                asr = ASR()
            try: mask = combo_mask(CFG.get("button", "L4"))
            except KeyError as e: log("bad button name in config:", e)
            displays, running, gaming = scan()
            with SH.lock: SH.game = running[0][0]["name"] if running else ""
            capturing = bool(SH.capture and SH.capture["active"])
            active = capturing or (CFG.get("enabled", True) and (CFG.get("everywhere", True) or bool(running)))
            if active and fd is None:
                fd = open_deck_hidraw(); log("controller", "opened" if fd is not None else "NOT FOUND")
            elif not active and fd is not None:
                os.close(fd); fd = None; log("controller closed (disabled / no target)")
            with SH.lock: SH.controller = fd is not None
            clip.sync(displays)
        clip.pump()
        while not done.empty():
            text, prof = done.get()
            if text:
                clip.set(text); time.sleep(0.08)
                kb.run(prof.get("paste", ["ctrl+v"])); kb.run(prof.get("after", []))
            else:
                beep("err")
            if state == "idle": set_state("idle")
        if fd is None:
            time.sleep(0.5); continue
        r, _, _ = select.select([fd], [], [], 0.05)
        if not r: continue
        rep = None
        try:
            while True:
                try: rep = os.read(fd, 64)
                except BlockingIOError: break
        except OSError:
            os.close(fd); fd = None; continue
        if not rep or len(rep) < 16 or rep[2] != 0x09: continue
        time.sleep(0.02)  # ~50Hz polling instead of 250Hz to save battery
        bits = read_buttons(rep)
        now = time.time()

        # ---- capture mode: record the combo the user presses (from the web UI)
        cap = SH.capture
        if cap and cap["active"]:
            known = bits & combo_mask("+".join(BUTTONS))
            with SH.lock:
                if known: cap["mask"] |= known
                elif cap["mask"]:
                    cap["result"] = mask_names(cap["mask"]); cap["active"] = False
                elif now - cap["t"] > 10:
                    cap["active"] = False
            continue
        if not CFG.get("enabled", True):
            continue

        down = (bits & mask) == mask
        hold = CFG.get("hold_ms", 0) / 1000; toggle = CFG.get("mode", "hold") == "toggle"

        def start():
            nonlocal state, t_rec, profile, released_since_start
            profile = pick_profile(displays, running, gaming)
            kb.run(profile.get("before", []))
            rec.start(); beep("start"); state = "rec"; t_rec = time.time(); released_since_start = False
            set_state("recording", profile["name"])

        def finish(cancel=False):
            nonlocal state
            audio = rec.stop(); state = "idle"
            beep("err" if cancel else "stop")
            if not cancel and time.time() - t_rec >= CFG.get("min_sec", 0.35) and len(audio):
                jobs.put((audio, profile)); set_state("processing")
            else:
                set_state("idle")

        if state == "idle":
            if down: state = "pending"; t_press = now
        elif state == "pending":
            if not down: state = "idle"                      # short tap: ignored
            elif now - t_press >= hold: start()
        elif state == "rec":
            if now - t_rec > CFG.get("max_sec", 30): finish(); continue
            if not toggle:
                if not down: finish()
            else:
                if not down: released_since_start = True
                elif released_since_start:                    # 2nd press of the combo stops
                    finish(); state = "wait_release"
        elif state == "wait_release":
            if not down: state = "idle"


def detect():
    fd = open_deck_hidraw()
    if fd is None: sys.exit("no Deck controller hidraw")
    print("press buttons; Ctrl+C to quit"); prev = None
    while True:
        select.select([fd], [], [])
        try: d = os.read(fd, 64)
        except BlockingIOError: continue
        cur = read_buttons(d)
        if prev is not None and cur != prev:
            names = [n for n, m in BUTTONS.items() if cur & m]
            print(f"{cur:#018x} {'+'.join(names) or '(none)'}")
        prev = cur


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--detect", action="store_true"); ap.add_argument("--test")
    a = ap.parse_args()
    if a.detect: detect()
    elif a.test:
        CFG = Config()
        with wave.open(a.test) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768
            print(ASR()(x, w.getframerate()))
    else: run()
