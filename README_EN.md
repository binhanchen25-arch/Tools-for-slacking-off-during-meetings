<p align="center">
  <img alt="macOS" src="https://img.shields.io/badge/macOS-14.2%2B-000000?logo=apple&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="Git LFS" src="https://img.shields.io/badge/Git-LFS-F64935?logo=gitlfs&logoColor=white">
  <img alt="GitHub stars" src="https://img.shields.io/github/stars/binhanchen25-arch/Tools-for-slacking-off-during-meetings">
  <img alt="GitHub forks" src="https://img.shields.io/github/forks/binhanchen25-arch/Tools-for-slacking-off-during-meetings">
</p>

# hymy · Live Captions for macOS

Capture the audio currently playing on your Mac and transcribe it offline with a built-in Zipformer model, displayed as live captions in a floating window. Enable "mute capture" during meetings to read what is being played without making a sound. Transcript history is stored locally.

> The repository is named after "tools for slacking off during meetings"; the app itself is called **hymy**.

## Features

- 🎙️ **System audio capture**: taps Mac audio via the Core Audio Process Tap — no microphone needed
- 📝 **Live captions**: offline transcription shown in real time in a caption overlay
- 🔇 **Mute capture**: pauses speaker output while capturing, restores it when stopped
- 🕘 **Transcript history**: records stored in a local SQLite database (`~/Library/Application Support/hymy/history.sqlite3`)
- 🎬 **Try a demo**: ships with a bundled sample clip, no permissions required
- 🔒 **Fully offline**: models are bundled, transcription needs no network

## Requirements

- macOS 14.2 or later
- Xcode Command Line Tools (`xcode-select --install`)
- Python 3.11 or later (`model.py` relies on `hashlib.file_digest`)
- Git LFS (large model files are hosted via LFS)

```bash
# Install Git LFS (Homebrew)
brew install git-lfs
git lfs install
```

## Install (development)

```bash
# 1. Clone the repository
git clone https://github.com/binhanchen25-arch/Tools-for-slacking-off-during-meetings.git
cd Tools-for-slacking-off-during-meetings

# 2. Fetch the large model files (clones only get pointer files without LFS)
git lfs pull

# 3. Install dependencies, compile the audio tap, verify the models
./setup.sh
```

`setup.sh` creates a `.venv` virtual environment, installs dependencies, compiles `native/tap.swift` with Swift, generates `hymy.app`, and verifies/downloads the models.

> If the default Python is older than 3.11, specify an interpreter: `PYTHON=/path/to/python3 ./setup.sh`

Run:

```bash
open ./hymy.app
```

## Package (distribution)

```bash
./release/package.sh
```

The script detects the current machine architecture (Apple Silicon / Intel) and uses PyInstaller to bundle the Python runtime and models into a self-contained `.app`, producing one of these in `dist/`:

- `hymy-0.1-macOS-Apple-Silicon.zip`
- `hymy-0.1-macOS-Intel.zip`

> Packaging must run on a Mac of the matching architecture — no cross-architecture builds. The packaging step also requires network access to download third-party license texts.

## Usage

1. Unzip the archive and drag `hymy.app` into Applications, then open it.
2. Click **Start capture**, allow **system audio recording** when prompted, then play some speech.
3. Tick **Mute capture** to stay silent while capturing; the transcript history is shown in the main window.
4. Click **Try captions** to play the bundled sample without granting permissions.
5. Click **Show overlay** to float the captions on screen.

**First launch note**: this build is not notarized by Apple yet, so macOS may block the first launch when downloaded from another Mac. Verify the source first. If you trust it, see Apple's guidance: <https://support.apple.com/zh-cn/102445>

## Project layout

```
.
├── hymy.py               # Main program: macOS windows, session controls, caption UI
├── model.py              # Model verification and download (sha256 checksums)
├── recognition.py        # Audio stream integration + Zipformer recognition
├── history.py            # Local SQLite transcript history
├── native/
│   ├── tap.swift         # Core Audio system capture (Swift)
│   └── Info.plist        # App metadata
├── models/               # Zipformer models (onnx files via Git LFS)
│   └── zipformer-zh-en/
├── release/
│   ├── package.sh        # Distribution packaging script
│   ├── hymy.spec         # PyInstaller configuration
│   ├── 使用说明.txt       # Shipped user guide (Chinese)
│   └── Model-notice.txt  # Model provenance notice
├── setup.sh              # Development setup script
└── requirements.txt      # Python dependencies
```

## Models & licenses

The bundled model is sherpa-onnx's bilingual (Chinese–English) streaming Zipformer; see `release/Model-notice.txt` for provenance. It is distributed under the Apache License 2.0. Licenses for third-party components (ONNX Runtime, PyObjC, Python, etc.) ship with the app under `hymy.app/Contents/Resources/Licenses`.
