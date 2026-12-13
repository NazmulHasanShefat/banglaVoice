"""
Bangla Voice Typer (Windows) — Call-Style Icon UI + Live Mic Wave
--------------------------------------------------
Install:
    pip install SpeechRecognition pyautogui pyperclip numpy sounddevice pipwin
    pipwin install pyaudio

Run:
    python bangla_voice_typer_ui.py
"""

import os
import sys
import threading
import time
import tkinter as tk

import numpy as np
import pyautogui
import pyperclip
import sounddevice as sd
import speech_recognition as sr

recognizer = sr.Recognizer()
microphone = sr.Microphone()

listening = False
running = True
amp = 0.0
amp_lock = threading.Lock()
audio_stream = None

# ---------------- colors / theme ----------------
BG = "#1e1f26"
CARD = "#262832"
WAVE_BG = "#1b1d24"
GREEN = "#2ecc71"
GREEN_HOVER = "#27ae60"
GREEN_ACTIVE = "#1e8449"
RED = "#ff5c5c"
RED_HOVER = "#e64545"
RED_ACTIVE = "#c0392b"
DARK_BTN = "#363947"
GRAY_TEXT = "#8b8d98"
WHITE_TEXT = "#f2f2f5"


def get_resource_path(relative_path):
    """ PyInstaller-এর অস্থায়ী ফোল্ডার বা সাধারণ ফোল্ডার থেকে ফাইলের সঠিক পাথ নেয় """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


def set_amp(value):
    global amp
    with amp_lock:
        amp = value


def get_amp():
    with amp_lock:
        return amp


def audio_callback(indata, frames, time_info, status):
    if not listening or not running:
        set_amp(0.0)
        return
    rms = float(np.sqrt(np.mean(np.square(indata))))
    val = min(1.0, rms * 14)
    set_amp(val)


def start_audio_stream():
    global audio_stream
    if audio_stream is not None:
        return
    try:
        audio_stream = sd.InputStream(
            channels=1,
            samplerate=16000,
            callback=audio_callback,
            blocksize=1024,
        )
        audio_stream.start()
    except Exception as e:
        update_status(f"Mic wave error: {e}", RED)
        audio_stream = None


def stop_audio_stream():
    global audio_stream
    set_amp(0.0)
    if audio_stream is not None:
        try:
            audio_stream.stop()
            audio_stream.close()
        except Exception:
            pass
        audio_stream = None


def type_at_cursor(text):
    old_clip = pyperclip.paste()
    pyperclip.copy(text)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.2)
    pyperclip.copy(old_clip)


def listen_loop():
    try:
        with microphone as source:
            recognizer.adjust_for_ambient_noise(source, duration=1)
    except Exception as e:
        root.after(0, lambda: update_status(f"Mic init error: {e}", RED))

    while running:
        if not listening:
            time.sleep(0.2)
            continue
        try:
            with microphone as source:
                audio = recognizer.listen(source, timeout=3, phrase_time_limit=8)
            if not listening or not running:
                continue
            text = recognizer.recognize_google(audio, language="bn-BD")
            root.after(0, lambda t=text: update_status(f"Typed: {t}", WHITE_TEXT))
            type_at_cursor(text + " ")
        except sr.WaitTimeoutError:
            continue
        except sr.UnknownValueError:
            continue
        except sr.RequestError as e:
            root.after(0, lambda err=e: update_status(f"API error: {err}", RED))
            time.sleep(2)
        except Exception as e:
            root.after(0, lambda err=e: update_status(f"Audio error: {err}", RED))
            time.sleep(1)


# ---------------- Main Window ----------------
root = tk.Tk()
root.title("Bangla Voice Typer")
root.geometry("320x310")
root.minsize(290, 295)
root.configure(bg=BG)

try:
    icon_path = get_resource_path("app_icon.ico")
    root.iconbitmap(icon_path)
except Exception:
    pass

card = tk.Frame(root, bg=CARD)
card.pack(fill="both", expand=True, padx=14, pady=14)

# Status row: animated dot + text
status_row = tk.Frame(card, bg=CARD)
status_row.pack(pady=(14, 4))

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
    text="Tap mic to start",
    font=("Segoe UI", 9),
    fg=GRAY_TEXT,
    bg=CARD,
    wraplength=250,
)
detail_label.pack(pady=(2, 12))

# ---------------- Sound Wave Bar ----------------
wave_w = 252
wave_h = 66
wave_canvas = tk.Canvas(
    card,
    width=wave_w,
    height=wave_h,
    bg=WAVE_BG,
    highlightthickness=1,
    highlightbackground="#343746",
)
wave_canvas.pack(pady=(0, 16))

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


def update_status(detail_text="", color=None):
    if listening:
        status_label.config(text="Listening", fg=GREEN)
        dot_canvas.itemconfig(dot, fill=GREEN)
    else:
        status_label.config(text="Stopped", fg=GRAY_TEXT)
        dot_canvas.itemconfig(dot, fill=GRAY_TEXT)
    if detail_text:
        detail_label.config(text=detail_text, fg=color or GRAY_TEXT)


class CircleIconButton:
    def __init__(self, parent, icon, bg, hover_bg, active_bg, command, size=54, font_size=18):
        self.command = command
        self.bg = bg
        self.hover_bg = hover_bg
        self.active_bg = active_bg
        self.size = size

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

    def set_style(self, icon=None, bg=None, hover_bg=None, active_bg=None):
        if icon is not None:
            self.canvas.itemconfig(self.text_id, text=icon)
        if bg is not None:
            self.bg = bg
            self.canvas.itemconfig(self.oval, fill=bg)
        if hover_bg is not None:
            self.hover_bg = hover_bg
        if active_bg is not None:
            self.active_bg = active_bg

    def _on_enter(self, _event):
        self.canvas.itemconfig(self.oval, fill=self.hover_bg)

    def _on_leave(self, _event):
        self.canvas.itemconfig(self.oval, fill=self.bg)

    def _on_press(self, _event):
        self.canvas.itemconfig(self.oval, fill=self.active_bg)
        self.canvas.move(self.text_id, 0, 1)

    def _on_release(self, event):
        self.canvas.move(self.text_id, 0, -1)
        inside = 0 <= event.x <= self.size and 0 <= event.y <= self.size
        self.canvas.itemconfig(self.oval, fill=self.hover_bg if inside else self.bg)
        if inside and callable(self.command):
            self.command()


def toggle_listening():
    global listening
    listening = not listening
    if listening:
        start_audio_stream()
        mic_btn.set_style(icon="⏹", bg=RED, hover_bg=RED_HOVER, active_bg=RED_ACTIVE)
        update_status("Listening... speak now")
    else:
        stop_audio_stream()
        mic_btn.set_style(icon="🎤", bg=GREEN, hover_bg=GREEN_HOVER, active_bg=GREEN_ACTIVE)
        update_status("Stopped")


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
    threading.Thread(target=listen_loop, daemon=True).start()
    draw_wave()
    root.mainloop()