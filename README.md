### Quick start
[Quick start docs bangla](./docs/quick-start-bn.md)
[Quick start docs English](./docs/quick-start-en.md)

### build command
```bash
pyinstaller --noconfirm --onefile --windowed --name "AmarKotha" --icon "app_icon.ico" --add-data "app_icon.ico;." --collect-all sounddevice --collect-all speech_recognition amar-kotha.py
```

2nd commnad
```bash
pyinstaller --noconfirm --onedir --windowed --name "AmarKotha" --icon "app_icon.ico" --add-data "app_icon.ico;." --collect-all sounddevice --collect-all speech_recognition amar-kotha.py
```

আউটপুট: এটি একটি ফোল্ডার (Directory) তৈরি করবে (যেমন: AmarKotha নামের ফোল্ডার)। এই ফোল্ডারের ভেতরে AmarKotha.exe ফাইলের পাশাপাশি সব সহায়ক লাইব্রেরি, .dll ফাইল, আইকন এবং ডিপেন্ডেন্সিগুলো আলাদা আলাদা ফাইলে ছড়িয়ে থাকবে।