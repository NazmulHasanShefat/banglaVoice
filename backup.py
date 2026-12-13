"""
বাংলা ভয়েস টাইপার (Windows)
----------------------------
Hotkey চাপলে Listening মোড টগল হবে। Listening অবস্থায় আপনি যা বলবেন,
তা cursor যেখানে আছে সেখানে টাইপ হয়ে যাবে।

চালু/বন্ধ বোঝার উপায়:
  - সিস্টেম ট্রে-তে আইকনের রঙ বদলাবে (সবুজ = শুনছে, ধূসর = বন্ধ)
  - Windows Toast notification দেখাবে
  - একটা বিপ শব্দ শোনা যাবে

Default Hotkey: Ctrl + Alt + B  (চাইলে নিচে বদলে নিতে পারেন)

ইনস্টল করতে হবে:
    pip install SpeechRecognition pyautogui pyperclip keyboard pystray pillow plyer pipwin
    pipwin install pyaudio
"""

import threading
import time
import winsound

import speech_recognition as sr
import pyautogui
import pyperclip
import keyboard
import pystray
from PIL import Image, ImageDraw
from plyer import notification

HOTKEY = "ctrl+alt+b"

listening = False
recognizer = sr.Recognizer()
microphone = sr.Microphone()
tray_icon = None


def make_icon(color):
    img = Image.new("RGB", (64, 64), "white")
    draw = ImageDraw.Draw(img)
    draw.ellipse((8, 8, 56, 56), fill=color)
    return img


def notify(title, message):
    try:
        notification.notify(title=title, message=message, timeout=2)
    except Exception:
        pass  # কোনো কারণে notification fail করলে script বন্ধ হবে না


def type_at_cursor(text):
    old_clip = pyperclip.paste()
    pyperclip.copy(text)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.2)
    pyperclip.copy(old_clip)  # আগের clipboard ফেরত দেওয়া হলো


def listen_loop():
    global listening
    with microphone as source:
        recognizer.adjust_for_ambient_noise(source, duration=1)

    while True:
        if not listening:
            time.sleep(0.2)
            continue
        try:
            with microphone as source:
                audio = recognizer.listen(source, timeout=3, phrase_time_limit=8)
            text = recognizer.recognize_google(audio, language="bn-BD")
            print("টাইপ হচ্ছে:", text)
            type_at_cursor(text + " ")
        except sr.WaitTimeoutError:
            continue
        except sr.UnknownValueError:
            continue
        except sr.RequestError as e:
            print("API সমস্যা:", e)
            time.sleep(2)


def toggle_listening():
    global listening
    listening = not listening
    if listening:
        winsound.Beep(1000, 150)
        tray_icon.icon = make_icon("green")
        tray_icon.title = "বাংলা ভয়েস টাইপার — শুনছি"
        notify("বাংলা ভয়েস টাইপার", "শুনছি... এখন বলুন।")
    else:
        winsound.Beep(500, 150)
        tray_icon.icon = make_icon("gray")
        tray_icon.title = "বাংলা ভয়েস টাইপার — বন্ধ"
        notify("বাংলা ভয়েস টাইপার", "বন্ধ হয়েছে।")


def on_quit(icon, item):
    icon.stop()
    keyboard.unhook_all()


def setup_tray():
    global tray_icon
    menu = pystray.Menu(
        pystray.MenuItem("Toggle Listening (Ctrl+Alt+B)", lambda: toggle_listening()),
        pystray.MenuItem("Quit", on_quit),
    )
    tray_icon = pystray.Icon("bangla_voice_typer", make_icon("gray"), "বাংলা ভয়েস টাইপার — বন্ধ", menu)
    tray_icon.run()


if __name__ == "__main__":
    threading.Thread(target=listen_loop, daemon=True).start()
    keyboard.add_hotkey(HOTKEY, toggle_listening)
    print(f"চালু হয়েছে। '{HOTKEY}' চাপুন Listening চালু/বন্ধ করতে। Tray icon-এ ডান-ক্লিক করে Quit করা যাবে।")
    setup_tray()  # এটা blocking call, তাই সবার শেষে

    


    # v2 
    """
Bangla Voice Typer (Windows) — Modern UI version
--------------------------------------------------
Install:
    pip install SpeechRecognition pyautogui pyperclip pipwin
    pipwin install pyaudio

Run:
    python bangla_voice_typer_ui.py
"""

import threading
import time
import sys
import tkinter as tk

import speech_recognition as sr
import pyautogui
import pyperclip

recognizer = sr.Recognizer()
microphone = sr.Microphone()

listening = False
running = True

# ---------------- colors / theme ----------------
BG = "#1e1f26"
CARD = "#262832"
GREEN = "#2ecc71"
GREEN_HOVER = "#27ae60"
RED = "#ff5c5c"
RED_HOVER = "#e64545"
GRAY_TEXT = "#8b8d98"
WHITE_TEXT = "#f2f2f5"


def type_at_cursor(text):
    old_clip = pyperclip.paste()
    pyperclip.copy(text)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.2)
    pyperclip.copy(old_clip)


def listen_loop():
    with microphone as source:
        recognizer.adjust_for_ambient_noise(source, duration=1)

    while running:
        if not listening:
            time.sleep(0.2)
            continue
        try:
            with microphone as source:
                audio = recognizer.listen(source, timeout=3, phrase_time_limit=8)
            text = recognizer.recognize_google(audio, language="bn-BD")
            update_status(f"Typed: {text}", WHITE_TEXT)
            type_at_cursor(text + " ")
        except sr.WaitTimeoutError:
            continue
        except sr.UnknownValueError:
            continue
        except sr.RequestError as e:
            update_status(f"API error: {e}", RED)
            time.sleep(2)


# ---------------- window ----------------

root = tk.Tk()
root.title("Bangla Voice Typer")
root.geometry("320x220")
root.minsize(280, 200)
root.configure(bg=BG)
root.attributes("-topmost", True)
root.resizable(True, True)

card = tk.Frame(root, bg=CARD)
card.pack(fill="both", expand=True, padx=14, pady=14)

# Status row: animated dot + text
status_row = tk.Frame(card, bg=CARD)
status_row.pack(pady=(18, 4))

dot_canvas = tk.Canvas(status_row, width=14, height=14, bg=CARD, highlightthickness=0)
dot_canvas.pack(side="left", padx=(0, 8))
dot = dot_canvas.create_oval(2, 2, 12, 12, fill=GRAY_TEXT, outline="")

status_label = tk.Label(status_row, text="Stopped", font=("Segoe UI", 13, "bold"),
                         fg=GRAY_TEXT, bg=CARD)
status_label.pack(side="left")

detail_label = tk.Label(card, text="Press Start to begin listening",
                         font=("Segoe UI", 9), fg=GRAY_TEXT, bg=CARD,
                         wraplength=260)
detail_label.pack(pady=(2, 16))


def update_status(detail_text="", color=None):
    if listening:
        status_label.config(text="Listening", fg=GREEN)
        dot_canvas.itemconfig(dot, fill=GREEN)
    else:
        status_label.config(text="Stopped", fg=GRAY_TEXT)
        dot_canvas.itemconfig(dot, fill=GRAY_TEXT)
    if detail_text:
        detail_label.config(text=detail_text, fg=color or GRAY_TEXT)


def make_icon_button(parent, icon, text, bg, hover_bg, command):
    btn = tk.Button(
        parent, text=f"{icon}  {text}", command=command,
        bg=bg, fg="white", activebackground=hover_bg, activeforeground="white",
        font=("Segoe UI", 10, "bold"), bd=0, relief="flat",
        padx=16, pady=10, cursor="hand2"
    )
    btn.bind("<Enter>", lambda e: btn.config(bg=hover_bg))
    btn.bind("<Leave>", lambda e: btn.config(bg=bg))
    return btn


def toggle_listening():
    global listening
    listening = not listening
    if listening:
        start_stop_btn.config(text="⏹  Stop Typing", bg=RED, activebackground=RED_HOVER)
        start_stop_btn.bind("<Enter>", lambda e: start_stop_btn.config(bg=RED_HOVER))
        start_stop_btn.bind("<Leave>", lambda e: start_stop_btn.config(bg=RED))
        update_status("Listening... speak now")
    else:
        start_stop_btn.config(text="🎤  Start Typing", bg=GREEN, activebackground=GREEN_HOVER)
        start_stop_btn.bind("<Enter>", lambda e: start_stop_btn.config(bg=GREEN_HOVER))
        start_stop_btn.bind("<Leave>", lambda e: start_stop_btn.config(bg=GREEN))
        update_status("Stopped")


def quit_script():
    global running
    running = False
    root.destroy()
    sys.exit(0)


start_stop_btn = make_icon_button(card, "🎤", "Start Typing", GREEN, GREEN_HOVER, toggle_listening)
start_stop_btn.pack(fill="x", padx=6, pady=(0, 8))

quit_btn = make_icon_button(card, "✕", "Close", RED, RED_HOVER, quit_script)
quit_btn.pack(fill="x", padx=6)

if __name__ == "__main__":
    threading.Thread(target=listen_loop, daemon=True).start()
    root.mainloop()