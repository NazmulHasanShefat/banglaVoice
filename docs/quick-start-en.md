from pathlib import Path

readme = r"""# Bangla / English Voice Typer (Windows)

A Windows desktop voice-typing application that captures speech in Bengali or English through a microphone, converts it into text using Google Speech Recognition, and pastes the text at the active cursor position.

## Features

- Bengali (`bn-BD`) and English (`en-US`) voice typing
- Microphone status and internet connection indicators
- Voice Activity Detection (VAD)
- Microphone unplug / reconnect detection
- Resizable window and fullscreen mode
- Glass-style user interface
- Paste recognized text at the active cursor position

## Requirements

- Windows 10 / 11
- Python 3 installed
- A working microphone
- An active internet connection for speech recognition

> **Note:** This project uses `winreg` and Windows APIs, so it is designed for Windows. You do not need to install `tkinter`, `winreg`, or other Python standard-library modules separately using `pip`.

## 1. Install and Verify Python

If Python is not installed, download and install Python 3 from [python.org](https://www.python.org/downloads/windows/). During installation, make sure to select **Add Python to PATH**.

Open Command Prompt or PowerShell and check the installed versions:

```bash
python --version
pip --version
```

If the `python` command does not work, try using the Windows Python launcher:

```bash
py --version
```

## 2. Navigate to the Project Folder

Open a terminal and navigate to your project directory. For example:

```bash
cd path\to\your\project
```

Make sure the `amar-kotha.py` file is inside this folder.

## 3. Create a Virtual Environment (Recommended)

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it:

**Windows Command Prompt:**

```bat
.venv\Scripts\activate
```

**PowerShell:**

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation because of its execution policy, run the following commands for the current terminal session:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## 4. Install the Required Packages

This project requires the following Python packages:

| Package | Purpose |
|---|---|
| `SpeechRecognition` | Converts speech audio into text |
| `pyautogui` | Pastes text using keyboard automation |
| `pyperclip` | Provides clipboard access |
| `numpy` | Processes audio samples and generates UI images |
| `sounddevice` | Captures audio from the microphone |

Install all required packages with these commands:

```bash
python -m pip install --upgrade pip
python -m pip install SpeechRecognition pyautogui pyperclip numpy sounddevice
```

Alternatively, create a `requirements.txt` file and add the following content:

```txt
SpeechRecognition
pyautogui
pyperclip
numpy
sounddevice
```

Then install the dependencies using:

```bash
python -m pip install -r requirements.txt
```

## 5. Run the Application

From the project folder, run:

```bash
python amar-kotha.py
```

Alternatively, if you use the Python launcher:

```bash
py amar-kotha.py
```

## 6. Keyboard Shortcuts

| Key | Action |
|---|---|
| `F11` | Toggle fullscreen mode |
| `Esc` | Exit fullscreen mode |

You can also resize the window using the standard maximize button or by dragging its edges.

## 7. How to Use

1. Connect a microphone to your PC.
2. Launch the application.
3. Select Bengali or English from the language selector.
4. Place the cursor in the application or text field where you want to type.
5. Click the microphone button to start voice typing.
6. Speak clearly. When a short period of silence is detected, the recognized speech will be pasted as text.
7. Click the microphone button again to stop voice typing.

## 8. Troubleshooting

### Microphone Not Detected

- Check whether Windows Sound Settings can detect your microphone.
- Allow microphone access for desktop apps in Windows Privacy Settings.
- Check whether another application is currently using the microphone.
- Restart the application after connecting the microphone.

### Speech Is Not Being Recognized

- Check your internet connection.
- Increase the microphone input volume.
- Speak clearly and reduce background noise.
- Make sure the correct language is selected.

This application uses `recognize_google()` from the `SpeechRecognition` package, so an internet connection is required for speech recognition.

### `No module named ...` Error

Make sure your virtual environment is activated, then reinstall the dependencies:

```bash
python -m pip install SpeechRecognition pyautogui pyperclip numpy sounddevice
```

### `sounddevice` / PortAudio Error

The `sounddevice` package uses the PortAudio backend to access microphone audio. Check that your Windows audio device and drivers are working correctly. If necessary, reinstall `sounddevice`:

```bash
python -m pip install --upgrade --force-reinstall sounddevice
```

### Text Is Not Being Pasted

- Make sure the target input field has focus and the cursor is in the correct position.
- Check whether clipboard access is being blocked.
- If the target application is running as an administrator, you may need to run the voice typer with the same privilege level.

## 9. Which Modules Do Not Need to Be Installed?

The following modules are included in Python's standard library or provided by Windows. You do not need to install them using `pip`:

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

## 10. Project Structure

Your project folder may look like this:

```text
your-project/
│
├── amar-kotha.py
├── app_icon.ico       # Optional application icon
├── requirements.txt   # Optional dependency list
└── README.md
```

The application can run without `app_icon.ico`. The code ignores errors if it cannot load the icon.

## Quick Start

If you want to run the application without creating a virtual environment, use:

```bash
python -m pip install SpeechRecognition pyautogui pyperclip numpy sounddevice
python amar-kotha.py
```

**Note:** Using a virtual environment is recommended instead of installing packages globally.
"""

path = Path("/mnt/data/README.md")
path.write_text(readme, encoding="utf-8")
print(f"Created English README: {path}")
