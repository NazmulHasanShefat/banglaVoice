"""
Bangla / English Voice Typer (Windows) — Language Toggle + Net & Mic Indicators + VAD + Live Wave
-------------------------------------------------------------------------------------------------
Install:
    pip install SpeechRecognition pyautogui pyperclip numpy sounddevice

Run:
    python amar-kotha.py
"""

import io
import os
import socket
import sys
import threading
import time
import tkinter as tk
import wave

import numpy as np
import pyautogui
import pyperclip
import sounddevice as sd
import speech_recognition as sr

pyautogui.FAILSAFE = False
recognizer = sr.Recognizer()

TARGET_RATE = 16000
CHANNELS = 1
BLOCK_SIZE = 1024

# Voice activity & chunk timing settings
SPEECH_RMS_THRESHOLD = 0.015   # Adjust lower (e.g. 0.008) if soft speech isn't detected
SILENCE_HOLD_SECONDS = 0.75    # Send audio after speaking once silence lasts this long
MAX_PHRASE_SECONDS = 7.0       # Max audio length per recognition request

LANG_BN = "bn-BD"
LANG_EN = "en-US"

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

vad_lock = threading.Lock()
recorded_frames = []
has_speech = False
last_speech_time = 0.0
phrase_start_time = 0.0
ready_audio_data = None

audio_stream = None

# ---------------- colors / theme ----------------
BG = "#1e1f26"
CARD = "#262832"
WAVE_BG = "#1b1d24"
PILL_BG = "#1f212a"
ACCENT = "#3b82f6"
ACCENT_HOVER = "#2563eb"
GREEN = "#2ecc71"
GREEN_HOVER = "#27ae60"
GREEN_ACTIVE = "#1e8449"
RED = "#ff5c5c"
RED_HOVER = "#e64545"
RED_ACTIVE = "#c0392b"
DARK_BTN = "#363947"
DISABLED_BTN = "#2d2f3b"
GRAY_TEXT = "#8b8d98"
WHITE_TEXT = "#f2f2f5"


def get_resource_path(relative_path):
    """Get resource path for PyInstaller or normal script run."""
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


def set_language(lang_code):
    global selected_language
    with lang_lock:
        selected_language = lang_code


def get_language():
    with lang_lock:
        return selected_language


def get_language_display_name(lang_code=None):
    code = lang_code or get_language()
    return "Bangla" if code == LANG_BN else "English"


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


def check_microphone_available():
    """Check if a real input device can actually open and read audio samples."""
    with mic_check_lock:
        try:
            dev_info = sd.query_devices(kind="input")
            max_in = int(dev_info.get("max_input_channels") or 0)
            if max_in <= 0:
                return False

            name = str(dev_info.get("name") or "").lower()
            virtual_keywords = ("stereo mix", "vb-audio", "cable output", "virtual")
            if any(k in name for k in virtual_keywords):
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


def set_ui_status(main_text, main_color, detail_text=None, detail_color=None):
    def _apply():
        if not running:
            return
        try:
            status_label.config(text=main_text, fg=main_color)
            dot_canvas.itemconfig(dot, fill=main_color)
            if detail_text is not None:
                detail_label.config(text=detail_text, fg=detail_color or GRAY_TEXT)
        except tk.TclError:
            pass

    try:
        root.after(0, _apply)
    except Exception:
        pass


def update_hardware_badges(online, has_mic):
    def _apply():
        if not running:
            return
        try:
            if online:
                net_badge_canvas.itemconfig(net_dot, fill=GREEN)
                net_badge_label.config(text="Net: Online", fg=WHITE_TEXT)
            else:
                net_badge_canvas.itemconfig(net_dot, fill=RED)
                net_badge_label.config(text="Net: Offline", fg=RED)

            if has_mic:
                mic_badge_canvas.itemconfig(mic_dot, fill=GREEN)
                mic_badge_label.config(text="Mic: Ready", fg=WHITE_TEXT)
                if not listening:
                    mic_btn.set_enabled(True)
            else:
                mic_badge_canvas.itemconfig(mic_dot, fill=RED)
                mic_badge_label.config(text="Mic: Missing", fg=RED)
                if not listening:
                    mic_btn.set_enabled(False)
        except tk.TclError:
            pass

    try:
        root.after(0, _apply)
    except Exception:
        pass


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
    global has_speech, last_speech_time, phrase_start_time, ready_audio_data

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
    global audio_stream, active_rate, mic_available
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
            audio_stream = _open_stream_with_rate(rate)
            active_rate = rate
            mic_available = True
            update_hardware_badges(net_available, True)
            lang_name = get_language_display_name()
            print(f"[Mic started] rate={active_rate} Hz, lang={get_language()}", flush=True)
            set_ui_status("Listening", GREEN, f"Speak {lang_name} now...")
            return
        except Exception as e:
            print(f"[Mic rate {rate} failed]:", e, flush=True)
            audio_stream = None

    mic_available = False
    update_hardware_badges(net_available, False)
    set_ui_status("Mic Error", RED, "Could not open microphone", RED)


def stop_audio_stream():
    global audio_stream, ready_audio_data
    set_amp(0.0)
    with vad_lock:
        ready_audio_data = None
    reset_vad_buffer()

    if audio_stream is not None:
        try:
            audio_stream.stop()
            audio_stream.close()
            print("[Mic stopped]", flush=True)
        except Exception as e:
            print("[Mic stop warning]:", e, flush=True)
        audio_stream = None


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


def monitor_loop():
    """Checks real mic once at start and periodically checks internet status."""
    global mic_available, net_available

    mic_available = check_microphone_available()
    net_available = check_internet_connection()
    update_hardware_badges(net_available, mic_available)

    while running:
        for _ in range(40):  # ~4.0s interval
            if not running:
                return
            time.sleep(0.1)

        net_available = check_internet_connection()
        if not listening:
            try:
                dev_info = sd.query_devices(kind="input")
                has_dev = int(dev_info.get("max_input_channels") or 0) > 0
                name = str(dev_info.get("name") or "").lower()
                virtual_keywords = ("stereo mix", "vb-audio", "cable output", "virtual")
                if not has_dev or any(k in name for k in virtual_keywords):
                    mic_available = False
            except Exception:
                mic_available = False

        update_hardware_badges(net_available, mic_available)


def process_loop():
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
                set_ui_status("Listening", GREEN, f"Typed ({lang_name}): {text}", WHITE_TEXT)
                type_at_cursor(text + " ")
        except sr.UnknownValueError:
            print(f"[STT ({lang_code})]: UnknownValueError", flush=True)
            if listening and running:
                set_ui_status("Listening", GREEN, f"Speak {lang_name} clearly...")
        except sr.RequestError as e:
            print("[STT RequestError]:", e, flush=True)
            set_ui_status("API Error", RED, f"Network/Google STT error: {e}", RED)
            time.sleep(1.5)
        except Exception as e:
            print("[STT Error]:", repr(e), flush=True)
            set_ui_status("Error", RED, f"{e}", RED)
            time.sleep(1)


# ---------------- Main Window ----------------
root = tk.Tk()
root.title("Bangla / English Voice Typer")
root.geometry("320x378")
root.minsize(295, 365)
root.configure(bg=BG)

# Keep window above normal windows when switching apps
root.attributes("-topmost", True)


def keep_on_top():
    if running:
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
    if running:
        root.after(1500, keep_on_top)


root.after(1500, keep_on_top)

try:
    icon_path = get_resource_path("app_icon.ico")
    root.iconbitmap(icon_path)
except Exception:
    pass

card = tk.Frame(root, bg=CARD)
card.pack(fill="both", expand=True, padx=14, pady=14)

# ---------------- Hardware Indicators (Net & Mic) ----------------
badge_row = tk.Frame(card, bg=CARD)
badge_row.pack(pady=(10, 2))


def make_indicator_pill(parent, initial_text):
    pill = tk.Frame(
        parent,
        bg=PILL_BG,
        highlightthickness=1,
        highlightbackground="#343746",
        padx=8,
        pady=3,
    )
    pill.pack(side="left", padx=4)

    dot_c = tk.Canvas(pill, width=8, height=8, bg=PILL_BG, highlightthickness=0)
    dot_c.pack(side="left", padx=(0, 5))
    dot_id = dot_c.create_oval(1, 1, 7, 7, fill=GRAY_TEXT, outline="")

    lbl = tk.Label(
        pill,
        text=initial_text,
        font=("Segoe UI", 8, "bold"),
        fg=GRAY_TEXT,
        bg=PILL_BG,
    )
    lbl.pack(side="left")
    return dot_c, dot_id, lbl


net_badge_canvas, net_dot, net_badge_label = make_indicator_pill(badge_row, "Net: Checking")
mic_badge_canvas, mic_dot, mic_badge_label = make_indicator_pill(badge_row, "Mic: Checking")

# ---------------- Language Selector (বাংলা / EN) ----------------
lang_box = tk.Frame(
    card,
    bg=PILL_BG,
    highlightthickness=1,
    highlightbackground="#343746",
    padx=3,
    pady=3,
)
lang_box.pack(pady=(8, 4))

bn_btn = tk.Button(
    lang_box,
    text="বাংলা",
    font=("Nirmala UI", 9, "bold"),
    bd=0,
    relief="flat",
    padx=14,
    pady=3,
    cursor="hand2",
)
en_btn = tk.Button(
    lang_box,
    text="EN",
    font=("Segoe UI", 9, "bold"),
    bd=0,
    relief="flat",
    padx=16,
    pady=3,
    cursor="hand2",
)


def select_language(lang_code):
    set_language(lang_code)
    is_bn = lang_code == LANG_BN

    bn_btn.config(
        bg=ACCENT if is_bn else PILL_BG,
        fg="white" if is_bn else GRAY_TEXT,
        activebackground=ACCENT_HOVER if is_bn else DARK_BTN,
        activeforeground="white",
    )
    en_btn.config(
        bg=ACCENT if not is_bn else PILL_BG,
        fg="white" if not is_bn else GRAY_TEXT,
        activebackground=ACCENT_HOVER if not is_bn else DARK_BTN,
        activeforeground="white",
    )

    lang_name = get_language_display_name(lang_code)
    if listening:
        set_ui_status("Listening", GREEN, f"Speak {lang_name} now...")
    else:
        set_ui_status("Stopped", GRAY_TEXT, f"{lang_name} selected • Tap mic")


bn_btn.config(command=lambda: select_language(LANG_BN))
en_btn.config(command=lambda: select_language(LANG_EN))
bn_btn.pack(side="left", padx=(0, 2))
en_btn.pack(side="left", padx=(2, 0))
select_language(LANG_BN)

# Status row: animated dot + text
status_row = tk.Frame(card, bg=CARD)
status_row.pack(pady=(6, 2))

dot_canvas = tk.Canvas(status_row, width=14, height=14, bg=CARD, highlightthickness=0)
dot_canvas.pack(side="left", padx=(0, 8))
dot = dot_canvas.create_oval(2, 2, 12, 12, fill=GRAY_TEXT, outline="")

status_label = tk.Label(
    status_row,
    text="Stopped",
    font=("Segoe UI", 13, "bold"),
    fg=GRAY_TEXT,
    bg=CARD,
)
status_label.pack(side="left")

detail_label = tk.Label(
    card,
    text="Bangla selected • Tap mic",
    font=("Segoe UI", 9),
    fg=GRAY_TEXT,
    bg=CARD,
    wraplength=250,
)
detail_label.pack(pady=(1, 10))

# ---------------- Sound Wave Bar ----------------
wave_w = 252
wave_h = 64
wave_canvas = tk.Canvas(
    card,
    width=wave_w,
    height=wave_h,
    bg=WAVE_BG,
    highlightthickness=1,
    highlightbackground="#343746",
)
wave_canvas.pack(pady=(0, 14))

bars = 20
gap = 4
bar_w = (wave_w - gap * (bars + 1)) / bars
wave_items = [
    wave_canvas.create_rectangle(0, 0, 0, 0, fill=GREEN, width=0)
    for _ in range(bars)
]
levels = [0.0] * bars


def draw_wave():
    if not running:
        return

    target = get_amp() if listening else 0.0
    levels.pop(0)
    levels.append(target)

    bar_color = GREEN if listening else "#3f4252"
    center_y = wave_h / 2

    for i, val in enumerate(levels):
        h = max(6.0, val * (wave_h - 14))
        x1 = gap + i * (bar_w + gap)
        y1 = center_y - h / 2
        wave_canvas.coords(wave_items[i], x1, y1, x1 + bar_w, y1 + h)
        wave_canvas.itemconfig(wave_items[i], fill=bar_color)

    root.after(40, draw_wave)


class CircleIconButton:
    def __init__(self, parent, icon, bg, hover_bg, active_bg, command, size=54, font_size=18):
        self.command = command
        self.bg = bg
        self.hover_bg = hover_bg
        self.active_bg = active_bg
        self.size = size
        self.enabled = True

        self.canvas = tk.Canvas(
            parent,
            width=size,
            height=size,
            bg=CARD,
            highlightthickness=0,
            cursor="hand2",
        )
        pad = 2
        self.oval = self.canvas.create_oval(
            pad, pad, size - pad, size - pad, fill=bg, outline=""
        )
        self.text_id = self.canvas.create_text(
            size / 2,
            size / 2 + 1,
            text=icon,
            fill="white",
            font=("Segoe UI", font_size, "bold"),
        )

        self.canvas.bind("<Enter>", self._on_enter)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

    def set_enabled(self, enabled):
        self.enabled = enabled
        if enabled:
            self.canvas.config(cursor="hand2")
            self.canvas.itemconfig(self.oval, fill=self.bg)
            self.canvas.itemconfig(self.text_id, fill="white")
        else:
            self.canvas.config(cursor="arrow")
            self.canvas.itemconfig(self.oval, fill=DISABLED_BTN)
            self.canvas.itemconfig(self.text_id, fill=GRAY_TEXT)

    def set_style(self, icon=None, bg=None, hover_bg=None, active_bg=None):
        if icon is not None:
            self.canvas.itemconfig(self.text_id, text=icon)
        if bg is not None:
            self.bg = bg
            if self.enabled:
                self.canvas.itemconfig(self.oval, fill=bg)
        if hover_bg is not None:
            self.hover_bg = hover_bg
        if active_bg is not None:
            self.active_bg = active_bg

    def _on_enter(self, _event):
        if self.enabled:
            self.canvas.itemconfig(self.oval, fill=self.hover_bg)

    def _on_leave(self, _event):
        if self.enabled:
            self.canvas.itemconfig(self.oval, fill=self.bg)

    def _on_press(self, _event):
        if self.enabled:
            self.canvas.itemconfig(self.oval, fill=self.active_bg)
            self.canvas.move(self.text_id, 0, 1)

    def _on_release(self, event):
        if not self.enabled:
            return
        self.canvas.move(self.text_id, 0, -1)
        inside = 0 <= event.x <= self.size and 0 <= event.y <= self.size
        self.canvas.itemconfig(self.oval, fill=self.hover_bg if inside else self.bg)
        if inside and callable(self.command):
            self.command()


def _begin_listening_worker():
    global listening, mic_available
    has_mic = check_microphone_available()
    mic_available = has_mic
    update_hardware_badges(net_available, has_mic)

    if not has_mic:
        listening = False

        def _reset_ui():
            mic_btn.set_style(icon="🎤", bg=GREEN, hover_bg=GREEN_HOVER, active_bg=GREEN_ACTIVE)
            mic_btn.set_enabled(False)
            set_ui_status("No Mic", RED, "Connect a microphone first", RED)

        try:
            root.after(0, _reset_ui)
        except Exception:
            pass
        return

    start_audio_stream()


def toggle_listening():
    global listening
    if not listening and not mic_available:
        set_ui_status("No Mic", RED, "Connect a microphone first", RED)
        return

    listening = not listening
    lang_name = get_language_display_name()
    if listening:
        mic_btn.set_style(icon="⏹", bg=RED, hover_bg=RED_HOVER, active_bg=RED_ACTIVE)
        set_ui_status("Listening", GREEN, f"Starting {lang_name} mic...")
        threading.Thread(target=_begin_listening_worker, daemon=True).start()
    else:
        stop_audio_stream()
        mic_btn.set_style(icon="🎤", bg=GREEN, hover_bg=GREEN_HOVER, active_bg=GREEN_ACTIVE)
        set_ui_status("Stopped", GRAY_TEXT, f"{lang_name} selected • Tap mic")


def quit_script():
    global running, listening
    running = False
    listening = False
    stop_audio_stream()
    try:
        root.destroy()
    except Exception:
        pass
    sys.exit(0)


btn_row = tk.Frame(card, bg=CARD)
btn_row.pack(pady=(2, 6))

mic_btn = CircleIconButton(
    btn_row,
    icon="🎤",
    bg=GREEN,
    hover_bg=GREEN_HOVER,
    active_bg=GREEN_ACTIVE,
    command=toggle_listening,
    size=56,
    font_size=19,
)
mic_btn.canvas.pack(side="left", padx=16)

close_btn = CircleIconButton(
    btn_row,
    icon="✕",
    bg=DARK_BTN,
    hover_bg=RED_HOVER,
    active_bg=RED_ACTIVE,
    command=quit_script,
    size=56,
    font_size=16,
)
close_btn.canvas.pack(side="left", padx=16)

root.protocol("WM_DELETE_WINDOW", quit_script)

if __name__ == "__main__":
    threading.Thread(target=monitor_loop, daemon=True).start()
    threading.Thread(target=process_loop, daemon=True).start()
    draw_wave()
    root.mainloop()