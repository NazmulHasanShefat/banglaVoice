from pathlib import Path

readme = r"""# Bangla / English Voice Typer (Windows)

একটি Windows desktop voice-typing application। এটি microphone থেকে বাংলা বা ইংরেজি speech capture করে Google Speech Recognition-এর মাধ্যমে text-এ রূপান্তর করে এবং active cursor position-এ paste করে।

## Features

- বাংলা (`bn-BD`) ও ইংরেজি (`en-US`) voice typing
- Microphone status এবং internet connection indicator
- Voice Activity Detection (VAD)
- Microphone unplug / reconnect detection
- Resizable window এবং fullscreen mode
- Glass-style UI
- Text active cursor position-এ paste করা

## Requirements

- Windows 10 / 11
- Python 3 ইনস্টল থাকতে হবে
- একটি কার্যকর microphone
- Speech recognition-এর জন্য active internet connection

> **Note:** কোডে `winreg` এবং Windows API ব্যবহার করা হয়েছে। তাই এই project Windows-এর জন্য তৈরি। `tkinter`, `winreg` এবং Python-এর standard library-র অন্যান্য module আলাদাভাবে `pip install` করতে হয় না।

## 1. Python install ও verify

Python ইনস্টল করা না থাকলে [python.org](https://www.python.org/downloads/windows/) থেকে Python 3 ইনস্টল করুন। ইনস্টল করার সময় **Add Python to PATH** নির্বাচন করুন।

Command Prompt বা PowerShell খুলে version পরীক্ষা করুন:

```bash
python --version
pip --version
```

যদি `python` command কাজ না করে, Windows-এ `py` launcher ব্যবহার করে দেখতে পারেন:

```bash
py --version
```

## 2. Project folder-এ যান

প্রথমে project-এর folder-এ যান। উদাহরণ:

```bash
cd path\to\your\project
```

এই folder-এ `amar-kotha.py` ফাইলটি থাকতে হবে।

## 3. Virtual environment তৈরি করুন (Recommended)

```bash
python -m venv .venv
```

Virtual environment activate করুন:

**Windows Command Prompt:**

```bat
.venv\Scripts\activate
```

**PowerShell:**

```powershell
.\.venv\Scripts\Activate.ps1
```

PowerShell execution policy-এর কারণে activation আটকে গেলে, বর্তমান terminal session-এর জন্য নিচের command ব্যবহার করতে পারেন:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## 4. Required packages install করুন

এই project-এর Python package dependencies:

| Package | ব্যবহার |
|---|---|
| `SpeechRecognition` | Speech audio-কে text-এ রূপান্তর |
| `pyautogui` | Keyboard shortcut দিয়ে text paste |
| `pyperclip` | Clipboard access |
| `numpy` | Audio sample processing এবং UI image generation |
| `sounddevice` | Microphone থেকে audio capture |

সব package একসাথে install করুন:

```bash
python -m pip install --upgrade pip
python -m pip install SpeechRecognition pyautogui pyperclip numpy sounddevice
```

অথবা `requirements.txt` ফাইল তৈরি করে নিচের content রাখুন:

```txt
SpeechRecognition
pyautogui
pyperclip
numpy
sounddevice
```

তারপর install করুন:

```bash
python -m pip install -r requirements.txt
```

## 5. Application run করুন

Project folder-এ থেকে চালান:

```bash
python amar-kotha.py
```

অথবা Python launcher ব্যবহার করলে:

```bash
py amar-kotha.py
```

## 6. Keyboard shortcuts

| Key | কাজ |
|---|---|
| `F11` | Fullscreen চালু / বন্ধ |
| `Esc` | Fullscreen থেকে বের হওয়া |

Window-এর সাধারণ maximize button এবং edge drag করেও window resize করা যায়।

## 7. ব্যবহার করার নিয়ম

1. Microphone PC-তে connect করুন।
2. Application চালু করুন।
3. Language selector থেকে বাংলা অথবা English নির্বাচন করুন।
4. যে application বা text field-এ লিখতে চান সেখানে cursor রাখুন।
5. Voice typing শুরু করতে microphone button চাপুন।
6. স্পষ্টভাবে কথা বলুন। কিছুক্ষণ নীরবতা থাকলে শনাক্ত করা speech text হিসেবে paste হবে।
7. Voice typing বন্ধ করতে আবার microphone button চাপুন।

## 8. Troubleshooting

### Microphone পাওয়া যাচ্ছে না

- Windows-এর Sound settings-এ microphone detect হচ্ছে কি না দেখুন।
- Windows Privacy settings থেকে desktop apps-এর microphone access অনুমোদন করুন।
- অন্য application microphone ব্যবহার করছে কি না পরীক্ষা করুন।
- Microphone connect করার পর application restart করে দেখুন।

### Speech recognize হচ্ছে না

- Internet connection পরীক্ষা করুন।
- Microphone input level বাড়ান।
- স্পষ্টভাবে কথা বলুন এবং background noise কমান।
- সঠিক language নির্বাচন করুন।

এই application-এর `SpeechRecognition` অংশে `recognize_google()` ব্যবহার করা হয়েছে, তাই speech recognition-এর জন্য internet প্রয়োজন।

### `No module named ...` error

Virtual environment active আছে কি না নিশ্চিত করে dependencies আবার install করুন:

```bash
python -m pip install SpeechRecognition pyautogui pyperclip numpy sounddevice
```

### `sounddevice` / PortAudio error

` sounddevice ` microphone audio access-এর জন্য PortAudio backend ব্যবহার করে। Windows-এর audio device এবং driver ঠিক আছে কি না পরীক্ষা করুন। প্রয়োজনে `sounddevice` পুনরায় install করুন:

```bash
python -m pip install --upgrade --force-reinstall sounddevice
```

### Text paste হচ্ছে না

- যে input field-এ text দিতে চান সেখানে cursor focus আছে কি না দেখুন।
- Clipboard access block হচ্ছে কি না পরীক্ষা করুন।
- Target application administrator হিসেবে চালু থাকলে voice typer-কেও একই privilege level-এ চালানোর প্রয়োজন হতে পারে।

## 9. কোন module install করতে হবে না?

নিচের module-গুলো Python standard library বা Windows-এর সঙ্গে সরবরাহ করা হয়; এগুলোর জন্য `pip install` প্রয়োজন নেই:

- `tkinter`
- `base64`
- `ctypes`
- `io`
- `math`
- `os`
- `socket`
- `struct`
- `sys`
- `threading`
- `time`
- `wave`
- `zlib`
- `winreg` (Windows only)

## 10. Project structure

সাধারণভাবে project folder এমন হতে পারে:

```text
your-project/
│
├── amar-kotha.py
├── app_icon.ico       # Optional application icon
├── requirements.txt   # Optional dependency list
└── README.md
```

`app_icon.ico` না থাকলেও মূল application চালু হতে পারে; code-এ icon load ব্যর্থ হলে error ignore করা হয়েছে।

## Quick start

Virtual environment ছাড়া দ্রুত চালাতে চাইলে:

```bash
python -m pip install SpeechRecognition pyautogui pyperclip numpy sounddevice
python amar-kotha.py
```

**Note:** এই quick-start পদ্ধতির বদলে project-এর জন্য virtual environment ব্যবহার করাই ভালো।
"""

path = Path("/mnt/data/README.md")
path.write_text(readme, encoding="utf-8")
print(f"Created: {path}")
