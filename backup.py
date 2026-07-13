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

    