"""
Bangla / English / Arabic Voice Typer (Windows)
Glass UI + Resizable / Fullscreen + Net & Mic indicators + VAD + instant mic-removal detection
-----------------------------------------------------------------------------------------------
Install:
    pip install SpeechRecognition pyautogui pyperclip numpy sounddevice

Run:
    python amar-kotha.py

Keys:
    F11  -> toggle full screen        Esc -> leave full screen
    (The normal Windows maximize / resize buttons and window edges also work.)
"""

import base64
import ctypes
import io
import math
import os
import socket
import struct
import sys
import threading
import time
import tkinter as tk
import wave
import zlib

import numpy as np
import pyautogui
import pyperclip
import sounddevice as sd
import speech_recognition as sr

try:
    import winreg  # Windows only - used for instant microphone plug/unplug detection
except ImportError:
    winreg = None

pyautogui.FAILSAFE = False
recognizer = sr.Recognizer()

APP_VERSION = "v1.3.0"

TARGET_RATE = 16000
CHANNELS = 1
BLOCK_SIZE = 1024

# Voice activity & chunk timing settings
SPEECH_RMS_THRESHOLD = 0.015   # Adjust lower (e.g. 0.008) if soft speech isn't detected
SILENCE_HOLD_SECONDS = 0.75    # Send audio after speaking once silence lasts this long
MAX_PHRASE_SECONDS = 7.0       # Max audio length per recognition request

# Hardware watching
MIC_POLL_SECONDS = 0.3         # how often the mic plug/unplug state is checked
NET_POLL_SECONDS = 3.0         # how often internet state is checked
STREAM_STALL_SECONDS = 1.5     # no audio callbacks for this long while listening => mic is gone

# Window look
WINDOW_ALPHA = 1.0             # Fully opaque window
BASE_W, BASE_H = 340, 424      # design size; everything scales from this when you resize

LANG_BN = "bn-BD"
LANG_EN = "en-US"
LANG_AR = "ar-SA"

VIRTUAL_MIC_KEYWORDS = ("stereo mix", "vb-audio", "cable output", "virtual")

active_rate = TARGET_RATE
listening = False
running = True
mic_available = False
net_available = False

lang_lock = threading.Lock()
selected_language = LANG_BN

amp = 0.0
amp_lock = threading.Lock()
mic_check_lock = threading.Lock()
audio_ctl_lock = threading.RLock()   # protects (re)initialising PortAudio / opening / closing the stream

vad_lock = threading.Lock()
recorded_frames = []
has_speech = False
last_speech_time = 0.0
phrase_start_time = 0.0
ready_audio_data = None

audio_stream = None
last_callback_time = 0.0

# ---------------- colors / theme ----------------
BG = "#1a2030"
GREEN = "#4ade80"
RED = "#ef5350"
GRAY_TEXT = "#94a3b8"
WHITE_TEXT = "#f1f5f9"
WAVE_IDLE = "#64748b"

BG_TOP_RGB = (26, 32, 48)
BG_BOT_RGB = (14, 17, 24)
BTN_GREEN_RGB = (34, 197, 94)
BTN_RED_RGB = (239, 83, 80)
BTN_DARK_RGB = (62, 71, 90)
BTN_OFF_RGB = (48, 54, 68)
ACCENT_RGB = (59, 130, 246)


def get_resource_path(relative_path):
    """Get resource path for PyInstaller or normal script run."""
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


def create_rounded_rect(canvas, x1, y1, x2, y2, radius=14, **kwargs):
    r = min(radius, abs(x2 - x1) / 2, abs(y2 - y1) / 2)
    points = [
        x1 + r, y1,
        x1 + r, y1,
        x2 - r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


# ---------------- glass / image helpers (pure numpy -> PNG, no Pillow needed) ----------------
def _png_b64(arr):
    """RGBA uint8 array (h, w, 4) -> base64 PNG bytes that tk.PhotoImage can load (with alpha)."""
    h, w = arr.shape[:2]
    raw = np.zeros((h, w * 4 + 1), dtype=np.uint8)
    raw[:, 1:] = np.ascontiguousarray(arr).reshape(h, w * 4)

    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw.tobytes(), 1))
        + chunk(b"IEND", b"")
    )
    return base64.b64encode(png)


def _rr_sdf(w, h, r):
    """Signed distance to a rounded rectangle (negative inside)."""
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    px = xs + 0.5 - w / 2.0
    py = ys + 0.5 - h / 2.0
    qx = np.abs(px) - (w / 2.0 - r)
    qy = np.abs(py) - (h / 2.0 - r)
    outside = np.hypot(np.maximum(qx, 0.0), np.maximum(qy, 0.0))
    inside = np.minimum(np.maximum(qx, qy), 0.0)
    return outside + inside - r


def make_glass(w, h, r, tint=(255, 255, 255), a_top=0.14, a_bot=0.05,
               border_top=0.40, border_bot=0.12, border_w=1.2):
    """Translucent glass panel: soft vertical sheen + bright rim, anti-aliased rounded corners."""
    w = max(6, int(w))
    h = max(6, int(h))
    r = max(1.0, min(float(r), w / 2.0, h / 2.0))
    d = _rr_sdf(w, h, r)
    outer = np.clip(0.5 - d, 0.0, 1.0)
    inner = np.clip(0.5 - (d + border_w), 0.0, 1.0)
    border = np.clip(outer - inner, 0.0, 1.0)
    t = (np.arange(h, dtype=np.float32) / max(1, h - 1))[:, None]
    fill_a = (a_top + (a_bot - a_top) * t) * inner
    edge_a = (border_top + (border_bot - border_top) * t) * border
    alpha = np.clip(fill_a + edge_a, 0.0, 1.0)
    wsum = np.maximum(fill_a + edge_a, 1e-6)
    out = np.empty((h, w, 4), dtype=np.uint8)
    for c in range(3):
        col = (tint[c] * fill_a + 255.0 * edge_a) / wsum
        out[..., c] = np.clip(col, 0, 255).astype(np.uint8)
    out[..., 3] = (alpha * 255).astype(np.uint8)
    return out


def make_circle(d, rgb, state):
    """Flat solid circular button. state: 0 normal, 1 hover, 2 pressed, 3 disabled."""
    d = max(8, int(d))
    ys, xs = np.mgrid[0:d, 0:d].astype(np.float32)
    px = xs + 0.5 - d / 2.0
    py = ys + 0.5 - d / 2.0
    dist = np.hypot(px, py) - d / 2.0
    coverage = np.clip(0.5 - dist, 0.0, 1.0)

    base = np.array(rgb, dtype=np.float32)
    # Only a subtle color change on hover/press; no gloss, bevel, shadow, or 3D rim.
    factor = {0: 1.0, 1: 1.06, 2: 0.90, 3: 0.72}[state]
    color = np.clip(base * factor, 0, 255).astype(np.uint8)

    out = np.empty((d, d, 4), dtype=np.uint8)
    out[..., :3] = color
    out[..., 3] = (coverage * 255).astype(np.uint8)
    return out


def make_background_array(w, h, factor):
    """Dark gradient with soft colored glows (so the glass has something to sit on)."""
    sw = int(math.ceil(w / factor)) + 1
    sh = int(math.ceil(h / factor)) + 1
    ys, xs = np.mgrid[0:sh, 0:sw].astype(np.float32)
    t = (ys / max(1, sh - 1))[..., None]
    top = np.array(BG_TOP_RGB, dtype=np.float32)
    bot = np.array(BG_BOT_RGB, dtype=np.float32)
    img = top + (bot - top) * t
    m = float(max(sw, sh))
    blobs = [
        (0.16 * sw, 0.20 * sh, 0.55 * m, (40, 110, 235), 0.28),
        (0.88 * sw, 0.82 * sh, 0.50 * m, (34, 197, 130), 0.20),
        (0.82 * sw, 0.08 * sh, 0.30 * m, (140, 90, 240), 0.13),
    ]
    for bx, by, sigma, color, strength in blobs:
        g = np.exp(-(((xs - bx) ** 2 + (ys - by) ** 2) / (2.0 * (sigma * 0.5) ** 2)))[..., None]
        img = img + np.array(color, dtype=np.float32) * g * strength
    img = img + np.random.uniform(-0.6, 0.6, img.shape).astype(np.float32)
    out = np.empty((sh, sw, 4), dtype=np.uint8)
    out[..., :3] = np.clip(img, 0, 255).astype(np.uint8)
    out[..., 3] = 255
    return out
# ---------------- end image helpers ----------------


def set_language(lang_code):
    global selected_language
    with lang_lock:
        selected_language = lang_code


def get_language():
    with lang_lock:
        return selected_language


def get_language_display_name(lang_code=None):
    code = lang_code or get_language()
    return {
        LANG_BN: "Bangla",
        LANG_EN: "English",
        LANG_AR: "Arabic",
    }.get(code, "English")


def get_sub_prompt(lang_code=None, is_listening=True):
    code = lang_code or get_language()
    if code == LANG_AR:
        return "تحدث بوضوح في الميكروفون..." if is_listening else "اضغط على زر الميكروفون للبدء"
    if is_listening:
        return "মুখে স্পষ্ট করে বলুন..." if code == LANG_BN else "Speak clearly into mic..."
    return "মাইক বাটনে চাপ দিন" if code == LANG_BN else "Tap mic button to start"


def get_mic_missing_prompt(lang_code=None):
    code = lang_code or get_language()
    if code == LANG_AR:
        return "يرجى توصيل الميكروفون"
    return "অনুগ্রহ করে মাইক্রোফোন সংযোগ করুন" if code == LANG_BN else "Please connect the microphone"


def set_amp(value):
    global amp
    with amp_lock:
        amp = value


def get_amp():
    with amp_lock:
        return amp


def check_internet_connection(timeout=1.5):
    """Check internet reachability without blocking UI."""
    targets = [("8.8.8.8", 53), ("1.1.1.1", 53)]
    for host, port in targets:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


# ---------------- microphone presence ----------------
MMDEVICES_CAPTURE = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Capture"
_PKEYS_NAME = (
    "{a45c254e-df1c-4efd-8020-67d146a850e0},14",   # friendly name
    "{a45c254e-df1c-4efd-8020-67d146a850e0},2",    # device description
    "{b3f8fa53-0004-438e-9003-51a46e139bfc},6",    # adapter name
)


def _read_endpoint_name(endpoint_key):
    try:
        with winreg.OpenKey(endpoint_key, "Properties") as props:
            for prop in _PKEYS_NAME:
                try:
                    value, _ = winreg.QueryValueEx(props, prop)
                except OSError:
                    continue
                if isinstance(value, str) and value:
                    return value
    except OSError:
        pass
    return ""


def list_active_capture_endpoints():
    """
    Instantly reflects plug / unplug: Windows updates each capture endpoint's DeviceState
    (1 = active, 8 = unplugged, 4 = not present, 2 = disabled) the moment the mic is removed.
    Returns a frozenset of active, non-virtual endpoint ids - or None if this isn't available.
    """
    if winreg is None:
        return None
    found = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, MMDEVICES_CAPTURE) as root_key:
            index = 0
            while True:
                try:
                    guid = winreg.EnumKey(root_key, index)
                except OSError:
                    break
                index += 1
                try:
                    with winreg.OpenKey(root_key, guid) as endpoint:
                        state, _ = winreg.QueryValueEx(endpoint, "DeviceState")
                        if (int(state) & 0xF) != 1:
                            continue
                        name = _read_endpoint_name(endpoint).lower()
                    if any(k in name for k in VIRTUAL_MIC_KEYWORDS):
                        continue
                    found.append(guid)
                except OSError:
                    continue
    except OSError:
        return None
    return frozenset(found)


def refresh_audio_backend():
    """
    PortAudio caches the device list, so a removed / added mic is invisible to sounddevice until
    it is re-initialised. Only safe while no stream is open.
    """
    with audio_ctl_lock:
        if audio_stream is not None:
            return
        try:
            sd._terminate()
            sd._initialize()
        except Exception as e:
            print("[Audio backend refresh warning]:", e, flush=True)


def check_microphone_available():
    """Check if a real input device can actually open and read audio samples."""
    with mic_check_lock:
        try:
            dev_info = sd.query_devices(kind="input")
            max_in = int(dev_info.get("max_input_channels") or 0)
            if max_in <= 0:
                return False

            name = str(dev_info.get("name") or "").lower()
            if any(k in name for k in VIRTUAL_MIC_KEYWORDS):
                return False

            samplerate = int(dev_info.get("default_samplerate") or TARGET_RATE)
            with sd.InputStream(
                channels=1,
                samplerate=samplerate,
                dtype="float32",
                blocksize=256,
            ) as test_stream:
                data, _overflowed = test_stream.read(256)
                if data is None or data.size == 0:
                    return False
            return True
        except Exception:
            return False


# ---------------- UI state (everything the canvas draws comes from here) ----------------
ui = {
    "status": "Stopped",
    "status_color": GRAY_TEXT,
    "detail": "Bangla selected",
    "detail_color": WHITE_TEXT,
    "sub": "মাইক বাটনে চাপ দিন",
    "net": None,          # None = checking, True = online, False = offline
    "mic": None,          # None = checking, True = ready, False = missing / removed
    "mic_removed": False,
    "hover": None,
    "pressed": None,
}

geo = {}            # filled by layout_static()
images = {}         # keeps PhotoImage references alive
wave_ids = []
wave_level = 0.0
wave_state = None
dyn_pending = False
layout_job = None


def request_redraw():
    global dyn_pending
    if dyn_pending:
        return
    dyn_pending = True
    try:
        root.after(0, _run_dynamic)
    except Exception:
        dyn_pending = False


def _run_dynamic():
    global dyn_pending
    dyn_pending = False
    draw_dynamic()


def set_ui_status(main_text, main_color, detail_text=None, detail_color=None, sub_text=None):
    if not running:
        return
    ui["status"] = main_text
    ui["status_color"] = main_color
    if detail_text is not None:
        ui["detail"] = detail_text
        ui["detail_color"] = detail_color or WHITE_TEXT
    if sub_text is not None:
        ui["sub"] = sub_text
    request_redraw()


def set_net_state(online):
    ui["net"] = bool(online)
    request_redraw()


def set_mic_state(ok, removed=False):
    ui["mic"] = bool(ok)
    ui["mic_removed"] = bool(removed) and not ok
    request_redraw()


# ---------------- VAD / audio ----------------
def reset_vad_buffer():
    global recorded_frames, has_speech, last_speech_time, phrase_start_time
    with vad_lock:
        recorded_frames.clear()
        has_speech = False
        last_speech_time = 0.0
        phrase_start_time = 0.0


def _build_audio_data_locked():
    global recorded_frames, has_speech, last_speech_time, phrase_start_time

    if not recorded_frames or not has_speech:
        recorded_frames.clear()
        has_speech = False
        phrase_start_time = 0.0
        return None

    raw_pcm = b"".join(recorded_frames)
    recorded_frames.clear()
    has_speech = False
    phrase_start_time = 0.0

    # Require at least ~0.45s of PCM audio
    if len(raw_pcm) < int(active_rate * 2 * 0.45):
        return None

    # Light normalization so quiet speech is easier for STT
    samples = np.frombuffer(raw_pcm, dtype=np.int16).astype(np.float32)
    peak = float(np.max(np.abs(samples))) if samples.size else 0.0
    if 0 < peak < 8000:
        gain = min(4.0, 14000.0 / peak)
        samples = np.clip(samples * gain, -32768.0, 32767.0)
    normalized_pcm = samples.astype(np.int16).tobytes()

    wav_buffer = io.BytesIO()
    with wave.open(wav_buffer, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(active_rate)
        wf.writeframes(normalized_pcm)

    wav_buffer.seek(0)
    with sr.AudioFile(wav_buffer) as source:
        return recognizer.record(source)


def take_ready_audio_data():
    global ready_audio_data
    with vad_lock:
        data = ready_audio_data
        ready_audio_data = None
        return data


def audio_callback(indata, frames, time_info, status):
    global has_speech, last_speech_time, phrase_start_time, ready_audio_data, last_callback_time

    last_callback_time = time.monotonic()

    if status:
        print("[Stream status]:", status, flush=True)

    if not listening or not running:
        set_amp(0.0)
        return

    try:
        float_data = indata[:, 0].astype(np.float32)
        rms = float(np.sqrt(np.mean(np.square(float_data))))
        set_amp(min(1.0, rms * 24))

        now = time.monotonic()
        int16_bytes = (np.clip(float_data, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes()

        with vad_lock:
            is_voice = rms >= SPEECH_RMS_THRESHOLD

            if is_voice:
                if not has_speech:
                    has_speech = True
                    phrase_start_time = now
                last_speech_time = now
                recorded_frames.append(int16_bytes)
            elif has_speech:
                recorded_frames.append(int16_bytes)
                silence_elapsed = now - last_speech_time
                phrase_elapsed = now - phrase_start_time

                if silence_elapsed >= SILENCE_HOLD_SECONDS or phrase_elapsed >= MAX_PHRASE_SECONDS:
                    if ready_audio_data is None:
                        ready_audio_data = _build_audio_data_locked()
                    else:
                        recorded_frames.clear()
                        has_speech = False
                        phrase_start_time = 0.0
    except Exception as e:
        print("[Callback error]:", e, flush=True)
        set_amp(0.0)


def _open_stream_with_rate(rate):
    stream = sd.InputStream(
        channels=CHANNELS,
        samplerate=rate,
        dtype="float32",
        blocksize=BLOCK_SIZE,
        callback=audio_callback,
    )
    stream.start()
    return stream


def start_audio_stream():
    global audio_stream, active_rate, mic_available, last_callback_time
    with audio_ctl_lock:
        if audio_stream is not None:
            return

        reset_vad_buffer()
        rates_to_try = [TARGET_RATE]
        try:
            dev_info = sd.query_devices(kind="input")
            default_sr = int(dev_info.get("default_samplerate") or TARGET_RATE)
            if default_sr not in rates_to_try:
                rates_to_try.append(default_sr)
        except Exception as e:
            print("[Device query warning]:", e, flush=True)

        for rate in rates_to_try:
            try:
                last_callback_time = time.monotonic()
                audio_stream = _open_stream_with_rate(rate)
                active_rate = rate
                mic_available = True
                set_mic_state(True)
                lang_code = get_language()
                lang_name = get_language_display_name(lang_code)
                print(f"[Mic started] rate={active_rate} Hz, lang={lang_code}", flush=True)
                set_ui_status(
                    "Listening",
                    GREEN,
                    f"Speak {lang_name} clearly...",
                    sub_text=get_sub_prompt(lang_code, True),
                )
                return
            except Exception as e:
                print(f"[Mic rate {rate} failed]:", e, flush=True)
                audio_stream = None

        mic_available = False
        set_mic_state(False)
        set_ui_status("No Mic", RED, get_mic_missing_prompt(), RED, "")


def stop_audio_stream():
    global audio_stream, ready_audio_data
    set_amp(0.0)
    with vad_lock:
        ready_audio_data = None
    reset_vad_buffer()

    with audio_ctl_lock:
        if audio_stream is not None:
            stream = audio_stream
            audio_stream = None
            try:
                stream.stop()
            except Exception as e:
                print("[Mic stop warning]:", e, flush=True)
            try:
                stream.close()
                print("[Mic stopped]", flush=True)
            except Exception as e:
                print("[Mic close warning]:", e, flush=True)


def type_at_cursor(text):
    try:
        try:
            old_clip = pyperclip.paste()
        except Exception:
            old_clip = None

        pyperclip.copy(text)
        time.sleep(0.1)

        pyautogui.keyDown("ctrl")
        time.sleep(0.05)
        pyautogui.press("v")
        time.sleep(0.05)
        pyautogui.keyUp("ctrl")

        time.sleep(0.35)
        if old_clip is not None:
            try:
                pyperclip.copy(old_clip)
            except Exception:
                pass

        print("[Typed]:", text.strip(), flush=True)
    except Exception as e:
        print("[Type error]:", repr(e), flush=True)
        set_ui_status("Type Error", RED, f"Paste failed: {e}", RED)


# ---------------- hardware monitors ----------------
def handle_mic_lost(detail="Microphone removed from PC"):
    """Show 'removed' immediately, stop everything, then check whether another mic can take over."""
    global listening, mic_available
    code = get_language()
    listening = False
    mic_available = False
    set_amp(0.0)

    # 1) tell the user right away
    set_mic_state(False, removed=True)
    set_ui_status("Mic Removed", RED, detail, RED, get_mic_missing_prompt(code))

    # 2) clean up and see if some other microphone is still usable
    stop_audio_stream()
    refresh_audio_backend()
    if check_microphone_available():
        mic_available = True
        set_mic_state(True)
        set_ui_status(
            "Mic Removed",
            RED,
            "Active microphone disconnected",
            RED,
            "অন্য মাইক পাওয়া গেছে, মাইক বাটনে চাপ দিন" if code == LANG_BN
            else ("اضغط على زر الميكروفون للبدء" if code == LANG_AR
                  else "Another microphone found - tap mic to start"),
        )


def handle_mic_connected():
    global mic_available
    mic_available = True
    set_mic_state(True)
    if not listening:
        set_ui_status(
            "Stopped",
            GRAY_TEXT,
            "Microphone connected",
            GREEN,
            get_sub_prompt(get_language(), False),
        )


def mic_monitor_loop():
    """Watches the microphone ~3 times per second so plug / unplug is shown immediately."""
    global mic_available
    last_ids = None
    first = True

    while running:
        try:
            ids = list_active_capture_endpoints()

            if first:
                first = False
                last_ids = ids
                ok = check_microphone_available()
                mic_available = ok
                set_mic_state(ok)
            elif ids is not None:
                if ids != last_ids:
                    last_ids = ids
                    if not ids:
                        # every real microphone is gone
                        handle_mic_lost()
                    elif not listening:
                        refresh_audio_backend()
                        ok = check_microphone_available()
                        if ok and not mic_available:
                            handle_mic_connected()
                        elif not ok:
                            mic_available = False
                            set_mic_state(False)
            else:
                # Fallback (no Windows registry): re-scan devices once a second
                if not listening and audio_stream is None:
                    refresh_audio_backend()
                    ok = check_microphone_available()
                    if ok and not mic_available:
                        handle_mic_connected()
                    elif not ok and mic_available:
                        handle_mic_lost()
                    time.sleep(0.7)

            # The stream itself died or stalled while listening (device yanked)
            if listening and audio_stream is not None and running:
                try:
                    dead = not audio_stream.active
                except Exception:
                    dead = True
                if not dead and (time.monotonic() - last_callback_time) > STREAM_STALL_SECONDS:
                    dead = True
                if dead:
                    handle_mic_lost("Active microphone disconnected")
        except Exception as e:
            print("[Mic monitor error]:", repr(e), flush=True)

        time.sleep(MIC_POLL_SECONDS)


def net_monitor_loop():
    global net_available
    while running:
        net_available = check_internet_connection()
        set_net_state(net_available)
        for _ in range(int(NET_POLL_SECONDS / 0.1)):
            if not running:
                return
            time.sleep(0.1)


def process_loop():
    global listening

    """Waits for complete spoken phrases detected by VAD and transcribes selected language."""
    while running:
        if not listening:
            time.sleep(0.1)
            continue

        audio_data = take_ready_audio_data()
        if audio_data is None:
            time.sleep(0.05)
            continue

        if not net_available and not check_internet_connection(timeout=1.0):
            set_ui_status("Offline", RED, "No internet for speech recognition", RED)
            time.sleep(1.5)
            continue

        lang_code = get_language()
        lang_name = get_language_display_name(lang_code)
        set_ui_status("Recognizing", GREEN, f"Recognizing {lang_name}...")
        try:
            text = recognizer.recognize_google(audio_data, language=lang_code)
            print(f"[Recognized ({lang_code})]:", text, flush=True)
            if text and listening and running:
                set_ui_status(
                    "Listening",
                    GREEN,
                    f"Typed ({lang_name}): {text}",
                    WHITE_TEXT,
                    get_sub_prompt(lang_code, True),
                )
                type_at_cursor(text + " ")
        except sr.UnknownValueError:
            print(f"[STT ({lang_code})]: UnknownValueError", flush=True)
            if listening and running:
                set_ui_status(
                    "Listening",
                    GREEN,
                    f"Speak {lang_name} clearly...",
                    sub_text=get_sub_prompt(lang_code, True),
                )
        except sr.RequestError as e:
            print("[STT RequestError]:", e, flush=True)
            if not mic_available:
                listening = False
                set_mic_state(False)
                set_ui_status("No Mic", RED, get_mic_missing_prompt(), RED, "")
            else:
                set_ui_status("API Error", RED, f"Network/Google STT error: {e}", RED)
            time.sleep(1.5)
        except Exception as e:
            print("[STT Error]:", repr(e), flush=True)
            if not mic_available:
                listening = False
                set_mic_state(False)
                set_ui_status("No Mic", RED, get_mic_missing_prompt(), RED, "")
            else:
                set_ui_status("Error", RED, f"{e}", RED)
            time.sleep(1)


# ---------------- Main Window (native frame => resize / maximize / full screen work) ----------------
try:  # crisp text on high-DPI screens
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

root = tk.Tk()
root.title("Bangla / English / Arabic Voice Typer")
root.configure(bg=BG)
root.resizable(True, True)

try:
    _dpi_k = max(1.0, root.winfo_fpixels("1i") / 96.0)
except Exception:
    _dpi_k = 1.0
root.geometry(f"{int(BASE_W * _dpi_k)}x{int(BASE_H * _dpi_k)}")
root.minsize(int(280 * _dpi_k), int(360 * _dpi_k))

# Keep window above normal windows when switching apps
root.attributes("-topmost", True)
try:
    root.attributes("-alpha", WINDOW_ALPHA)
except Exception:
    pass


def keep_on_top():
    if running:
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
        root.after(1500, keep_on_top)


root.after(1500, keep_on_top)

try:
    icon_path = get_resource_path("app_icon.ico")
    root.iconbitmap(icon_path)
except Exception:
    pass


def _colorref(rgb):
    r, g, b = rgb
    return (b << 16) | (g << 8) | r


def apply_windows_chrome():
    """Dark title bar that matches the glass theme (Windows 10/11, ignored elsewhere)."""
    try:
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        dwm = ctypes.windll.dwmapi

        def set_attr(attr, value):
            v = ctypes.c_int(value)
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))

        set_attr(20, 1)                                  # immersive dark mode
        set_attr(19, 1)                                  # same flag on older Windows 10 builds
        set_attr(35, _colorref(BG_TOP_RGB))              # caption color (Windows 11)
        set_attr(36, _colorref((241, 245, 249)))         # caption text color
        set_attr(34, _colorref(BG_TOP_RGB))             # blend native border into background
    except Exception:
        pass


root.update_idletasks()
apply_windows_chrome()


def quit_script():
    global running, listening
    running = False
    listening = False
    stop_audio_stream()
    try:
        root.destroy()
    except Exception:
        pass


def toggle_fullscreen(_event=None):
    try:
        root.attributes("-fullscreen", not bool(root.attributes("-fullscreen")))
    except Exception:
        pass
    return "break"


def exit_fullscreen(_event=None):
    try:
        if root.attributes("-fullscreen"):
            root.attributes("-fullscreen", False)
    except Exception:
        pass
    return "break"


root.bind("<F11>", toggle_fullscreen)
root.bind("<Escape>", exit_fullscreen)

canvas = tk.Canvas(root, bg=BG, highlightthickness=0, bd=0)
canvas.pack(fill="both", expand=True)

# Mini bars next to the status text (same look as before)
MINI_BAR_OFFSETS = [-4, -8, -12, -7, -10, -5]

# Sound wave: simple bars, shaped by this envelope and driven by the mic level (same as the classic look)
BARS = 20
ENVELOPE = [
    0.15, 0.25, 0.45, 0.70, 0.45, 0.25, 0.15,
    0.22, 0.55, 0.90, 1.00, 0.85, 0.55, 0.30,
    0.18, 0.14, 0.22, 0.35, 0.65, 0.95, 0.80,
    0.55, 0.35, 0.20, 0.14, 0.22, 0.40, 0.60,
    0.40, 0.22, 0.14, 0.12, 0.10, 0.10, 0.10,
]


def make_photo(arr):
    return tk.PhotoImage(master=root, data=_png_b64(arr).decode("ascii"))


def cached(key, factory):
    img = images.get(key)
    if img is None:
        img = factory()
        images[key] = img
    return img


def make_background_photo(w, h):
    factor = max(1, int(math.ceil(max(w, h) / 480.0)))
    img = make_photo(make_background_array(w, h, factor))
    return img.zoom(factor, factor) if factor > 1 else img


# ---------------- static layer (background + glass panels), rebuilt on resize ----------------
def layout_static():
    global layout_job, wave_state
    layout_job = None
    w, h = canvas.winfo_width(), canvas.winfo_height()
    if w < 80 or h < 80:
        return

    s = max(0.55, min(3.5, min(w / BASE_W, h / BASE_H)))
    ox = (w - BASE_W * s) / 2.0
    oy = (h - BASE_H * s) / 2.0

    def X(u):
        return ox + u * s

    def Y(v):
        return oy + v * s

    canvas.delete("all")
    images.clear()
    wave_ids.clear()
    wave_state = None

    canvas.create_image(0, 0, image=cached("bg", lambda: make_background_photo(w, h)), anchor="nw")

    # Main outer glass card removed: keep the app background clean and borderless.

    # net / mic pills
    pill_w, pill_h = int(130 * s), int(32 * s)
    pill_img = cached("pill", lambda: make_photo(make_glass(
        pill_w, pill_h, pill_h / 2.0, a_top=0.15, a_bot=0.06, border_top=0.42, border_bot=0.12)))
    pills = {"net": (X(34), Y(26)), "mic": (X(176), Y(26))}
    for px, py in pills.values():
        canvas.create_image(px, py, image=pill_img, anchor="nw")

    # language selector (three equal segments: Bangla, English, Arabic)
    lw, lh = int(240 * s), int(38 * s)
    lx, ly = X(50), Y(76)
    canvas.create_image(
        lx, ly, anchor="nw",
        image=cached("lang", lambda: make_photo(make_glass(
            lw, lh, 13 * s, a_top=0.15, a_bot=0.06, border_top=0.42, border_bot=0.12))),
    )
    pad = 4 * s
    third = (lw - 2 * pad) / 3.0
    cached("lang_hl", lambda: make_photo(make_glass(
        third, lh - 2 * pad, 10 * s, tint=ACCENT_RGB, a_top=0.95, a_bot=0.78,
        border_top=0.55, border_bot=0.15)))

    # sound wave panel (dark inset glass) + simple bars
    ww, wh = int(276 * s), int(62 * s)
    wx, wy = X(32), Y(232)
    canvas.create_image(
        wx, wy, anchor="nw",
        image=cached("wavepanel", lambda: make_photo(make_glass(
            ww, wh, 14 * s, tint=(6, 9, 16), a_top=0.55, a_bot=0.38,
            border_top=0.30, border_bot=0.10))),
    )
    # Classic equal-width vertical bars, matching the earlier waveform appearance.
    wave_gap = 4.0 * s
    wave_bar_w = (ww - wave_gap * (BARS + 1)) / BARS
    wcy = wy + wh / 2.0
    for i in range(BARS):
        x1 = wx + wave_gap + i * (wave_bar_w + wave_gap)
        wave_ids.append(
            canvas.create_rectangle(
                x1, wcy - 3 * s, x1 + wave_bar_w, wcy + 3 * s,
                fill=WAVE_IDLE, outline="", tags="wave"
            )
        )

    geo.clear()
    geo.update({
        "s": s, "ox": ox, "oy": oy,
        "pills": pills,
        "lang": (lx, ly, lx + lw, ly + lh),
        "lang_pad": pad, "lang_third": third,
        "wave": {
            "x0": wx + wave_gap,
            "step": wave_bar_w + wave_gap,
            "bar_w": wave_bar_w,
            "cy": wcy,
            "max_half": (wh - 14 * s) / 2.0,
        },
        "mic": (X(122), Y(348), 29 * s),
        "close": (X(218), Y(348), 29 * s),
    })
    draw_dynamic()


def on_canvas_configure(_event=None):
    global layout_job
    if layout_job is not None:
        try:
            root.after_cancel(layout_job)
        except Exception:
            pass
    layout_job = root.after(40, layout_static)


canvas.bind("<Configure>", on_canvas_configure)


# ---------------- dynamic layer (text, dots, buttons) ----------------
def draw_dynamic():
    if not geo or not running:
        return
    try:
        _draw_dynamic()
    except tk.TclError:
        pass


def _draw_dynamic():
    s, ox, oy = geo["s"], geo["ox"], geo["oy"]

    def X(u):
        return ox + u * s

    def Y(v):
        return oy + v * s

    def fnt(family, px, weight="normal"):
        return (family, -max(7, int(round(px * s))), weight)

    canvas.delete("dyn")
    listening_now = listening

    # --- Net / Mic badges ---
    net, mic = ui["net"], ui["mic"]
    if net is None:
        net_dot, net_fg, net_txt = GRAY_TEXT, GRAY_TEXT, "Net: Checking"
    elif net:
        net_dot, net_fg, net_txt = GREEN, WHITE_TEXT, "Net: Online"
    else:
        net_dot, net_fg, net_txt = RED, RED, "Net: Offline"

    if mic is None:
        mic_dot, mic_fg, mic_txt = GRAY_TEXT, GRAY_TEXT, "Mic: Checking"
    elif mic:
        mic_dot, mic_fg, mic_txt = GREEN, WHITE_TEXT, "Mic: Ready"
    else:
        mic_dot, mic_fg = RED, RED
        mic_txt = "Mic: Removed" if ui["mic_removed"] else "Mic: Missing"

    for key, dot_c, fg_c, txt in (("net", net_dot, net_fg, net_txt), ("mic", mic_dot, mic_fg, mic_txt)):
        px, py = geo["pills"][key]
        canvas.create_oval(px + 10 * s, py + 12 * s, px + 18 * s, py + 20 * s,
                           fill=dot_c, outline="", tags="dyn")
        canvas.create_text(px + 26 * s, py + 16 * s, text=txt, anchor="w", fill=fg_c,
                           font=fnt("Segoe UI", 12, "bold"), tags="dyn")

    # --- language selector highlight + labels ---
    lx1, ly1, lx2, ly2 = geo["lang"]
    pad, third = geo["lang_pad"], geo["lang_third"]
    lang_code = get_language()
    selected_index = {LANG_BN: 0, LANG_EN: 1, LANG_AR: 2}.get(lang_code, 0)
    hl_x = lx1 + pad + selected_index * third
    hl_img = images.get("lang_hl")
    if hl_img is not None:
        canvas.create_image(hl_x, ly1 + pad, image=hl_img, anchor="nw", tags="dyn")
    mid_y = (ly1 + ly2) / 2.0
    labels = (("বাংলা", "Nirmala UI"), ("EN", "Segoe UI"), ("العربية", "Segoe UI"))
    for index, (label, font_family) in enumerate(labels):
        canvas.create_text(
            lx1 + pad + third * (index + 0.5), mid_y, text=label,
            font=fnt(font_family, 12 if index == 2 else 14, "bold"),
            fill="white" if selected_index == index else GRAY_TEXT,
            tags="dyn"
        )

    # --- status row: dot + text + mini bars ---
    sy = Y(142)
    tid = canvas.create_text(X(170), sy, text=ui["status"], font=fnt("Segoe UI", 20, "bold"),
                             fill=ui["status_color"], tags="dyn")
    bbox = canvas.bbox(tid)
    if bbox:
        tx1, _, tx2, _ = bbox
        canvas.create_oval(tx1 - 20 * s, sy - 5.5 * s, tx1 - 9 * s, sy + 5.5 * s,
                           fill=ui["status_color"], outline="", tags="dyn")
        start_x = tx2 + 12 * s
        for idx, half_h in enumerate(MINI_BAR_OFFSETS):
            bx = start_x + idx * 4 * s
            canvas.create_line(bx, sy + half_h * 0.65 * s, bx, sy - half_h * 0.65 * s,
                               fill=WAVE_IDLE, width=max(1.0, 1.6 * s), capstyle="round", tags="dyn")

    # --- detail + sub text ---
    detail = ui["detail"]
    if len(detail) > 90:
        detail = detail[:87] + "..."
    canvas.create_text(X(170), Y(162), text=detail, anchor="n", justify="center",
                       width=int(286 * s), font=fnt("Segoe UI", 13),
                       fill=ui["detail_color"], tags="dyn")
    canvas.create_text(X(170), Y(204), text=ui["sub"], anchor="n", justify="center",
                       width=int(286 * s), font=fnt("Nirmala UI", 12),
                       fill=GRAY_TEXT, tags="dyn")

    # --- buttons ---
    mic_enabled = listening_now or ui["mic"] is not False
    if listening_now:
        _draw_button("mic", BTN_RED_RGB, "stop", True)
    else:
        _draw_button("mic", BTN_GREEN_RGB if mic_enabled else BTN_OFF_RGB, "mic", mic_enabled)
    _draw_button("close", BTN_DARK_RGB, "close", True)

    # --- footer ---
    canvas.create_text(X(170), Y(400), text=f"{APP_VERSION} • Ready for Voice Typing • F11 Full screen",
                       font=fnt("Segoe UI", 10), fill="#64748b", tags="dyn")


def _draw_button(name, rgb, icon, enabled):
    s = geo["s"]
    cx, cy, r = geo[name]
    if not enabled:
        state = 3
    elif ui["pressed"] == name:
        state = 2
    elif ui["hover"] == name:
        state = 1
    else:
        state = 0
    d = int(2 * r)
    img = cached(("btn", rgb, state, d), lambda: make_photo(make_circle(d, rgb, state)))
    canvas.create_image(cx, cy, image=img, anchor="center", tags="dyn")

    off = 1.0 * s if state == 2 else 0.0
    col = "white" if enabled else GRAY_TEXT
    if icon == "stop":
        create_rounded_rect(canvas, cx - 8 * s, cy - 8 * s + off, cx + 8 * s, cy + 8 * s + off,
                            radius=3 * s, fill=col, outline="", tags="dyn")
    elif icon == "mic":
        create_rounded_rect(canvas, cx - 4.5 * s, cy - 11 * s + off, cx + 4.5 * s, cy + 2 * s + off,
                            radius=4.5 * s, fill=col, outline="", tags="dyn")
        canvas.create_arc(cx - 8.5 * s, cy - 7 * s + off, cx + 8.5 * s, cy + 7 * s + off,
                          start=180, extent=180, style="arc", outline=col,
                          width=max(1.5, 2.2 * s), tags="dyn")
        canvas.create_line(cx, cy + 7 * s + off, cx, cy + 12 * s + off, fill=col,
                           width=max(1.5, 2.2 * s), capstyle="round", tags="dyn")
        canvas.create_line(cx - 5 * s, cy + 12 * s + off, cx + 5 * s, cy + 12 * s + off, fill=col,
                           width=max(1.5, 2.2 * s), capstyle="round", tags="dyn")
    elif icon == "close":
        for sign in (1, -1):
            canvas.create_line(cx - 7 * s, cy - 7 * s * sign + off, cx + 7 * s, cy + 7 * s * sign + off,
                               fill=col, width=max(1.5, 2.4 * s), capstyle="round", tags="dyn")


# ---------------- mouse handling on the canvas ----------------
def hit_test(x, y):
    if not geo:
        return None
    for name in ("mic", "close"):
        cx, cy, r = geo[name]
        if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
            return name
    lx1, ly1, lx2, ly2 = geo["lang"]
    if lx1 <= x <= lx2 and ly1 <= y <= ly2:
        pad, third = geo["lang_pad"], geo["lang_third"]
        relative_x = x - (lx1 + pad)
        if relative_x < third:
            return "lang_bn"
        if relative_x < third * 2:
            return "lang_en"
        return "lang_ar"
    return None


def on_canvas_motion(event):
    hit = hit_test(event.x, event.y)
    if hit != ui["hover"]:
        ui["hover"] = hit
        canvas.config(cursor="hand2" if hit else "")
        request_redraw()


def on_canvas_leave(_event):
    if ui["hover"] is not None or ui["pressed"] is not None:
        ui["hover"] = None
        ui["pressed"] = None
        canvas.config(cursor="")
        request_redraw()


def on_canvas_press(event):
    ui["pressed"] = hit_test(event.x, event.y)
    request_redraw()


def on_canvas_release(event):
    hit = hit_test(event.x, event.y)
    pressed = ui["pressed"]
    ui["pressed"] = None
    request_redraw()
    if not hit or hit != pressed:
        return
    if hit == "mic":
        toggle_listening()
    elif hit == "close":
        quit_script()
    elif hit == "lang_bn":
        select_language(LANG_BN)
    elif hit == "lang_en":
        select_language(LANG_EN)
    elif hit == "lang_ar":
        select_language(LANG_AR)


canvas.bind("<Motion>", on_canvas_motion)
canvas.bind("<Leave>", on_canvas_leave)
canvas.bind("<ButtonPress-1>", on_canvas_press)
canvas.bind("<ButtonRelease-1>", on_canvas_release)


# ---------------- language / listening controls ----------------
def select_language(lang_code):
    set_language(lang_code)
    lang_name = get_language_display_name(lang_code)

    if listening:
        set_ui_status(
            "Listening",
            GREEN,
            f"Speak {lang_name} clearly...",
            sub_text=get_sub_prompt(lang_code, True),
        )
    elif ui["mic"] is False:
        # keep showing the missing / removed microphone message, just in the new language
        set_ui_status(ui["status"], ui["status_color"], sub_text=get_mic_missing_prompt(lang_code))
    else:
        set_ui_status(
            "Stopped",
            GRAY_TEXT,
            f"{lang_name} selected",
            sub_text=get_sub_prompt(lang_code, False),
        )


def _begin_listening_worker():
    global listening, mic_available
    with audio_ctl_lock:
        has_mic = check_microphone_available()
        mic_available = has_mic

        if not has_mic:
            listening = False
            set_mic_state(False, removed=ui["mic_removed"])
            set_ui_status("No Mic", RED, get_mic_missing_prompt(), RED, "")
            return

        set_mic_state(True)
        start_audio_stream()


def toggle_listening():
    global listening
    if not listening and not mic_available:
        set_ui_status("No Mic", RED, get_mic_missing_prompt(), RED, "")
        return

    listening = not listening
    lang_name = get_language_display_name()
    if listening:
        set_ui_status(
            "Listening",
            GREEN,
            f"Starting {lang_name} mic...",
            sub_text=get_sub_prompt(get_language(), True),
        )
        threading.Thread(target=_begin_listening_worker, daemon=True).start()
    else:
        stop_audio_stream()
        set_ui_status(
            "Stopped",
            GRAY_TEXT,
            f"{lang_name} selected",
            sub_text=get_sub_prompt(get_language(), False),
        )


# ---------------- classic sound wave (original bar style) ----------------
# Each new microphone level enters from the right; existing bars shift left.
wave_levels = [0.0] * BARS


def draw_wave():
    global wave_levels, wave_state

    if not running:
        return

    try:
        target = get_amp() if listening else 0.0
        wave_levels.pop(0)
        wave_levels.append(target)

        g = geo.get("wave")
        if g and wave_ids:
            s = geo["s"]
            if listening != wave_state:
                wave_state = listening
                color = GREEN if listening else WAVE_IDLE
                for item in wave_ids:
                    canvas.itemconfig(item, fill=color)

            center_y = g["cy"]
            for i, item in enumerate(wave_ids):
                value = wave_levels[i]
                height = max(6.0 * s, value * (g["max_half"] * 2.0))
                x1 = g["x0"] + i * g["step"]
                y1 = center_y - height / 2.0
                canvas.coords(item, x1, y1, x1 + g["bar_w"], y1 + height)

    except tk.TclError:
        pass

    root.after(40, draw_wave)


def start_workers():
    threading.Thread(target=mic_monitor_loop, daemon=True).start()
    threading.Thread(target=net_monitor_loop, daemon=True).start()
    threading.Thread(target=process_loop, daemon=True).start()


if __name__ == "__main__":
    select_language(LANG_BN)
    root.after(80, start_workers)   # start threads once the Tk main loop is running
    draw_wave()
    root.mainloop()
