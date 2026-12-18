#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"

if [[ ! -x .venv/bin/python ]]; then
    interpreter="${PYTHON:-python3}"
    if ! "$interpreter" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
        if [[ -z "${PYTHON:-}" && -x /opt/anaconda3/bin/python3.12 ]]; then
            interpreter=/opt/anaconda3/bin/python3.12
        else
            echo '需要 Python 3.11 或更新版本。可用 PYTHON=/路径/python3 ./setup.sh 指定。' >&2
            exit 1
        fi
    fi
    "$interpreter" -m venv .venv
fi
.venv/bin/python -m pip install -r requirements.txt

app=hymy.app
mkdir -p "$app/Contents/MacOS"
cp native/Info.plist "$app/Contents/Info.plist"
xcrun --sdk macosx swiftc -O -target "$(uname -m)-apple-macosx14.2" native/tap.swift -o "$app/Contents/MacOS/hymy"
codesign --force --sign - "$app"
.venv/bin/python model.py
echo "安装完成。双击 $app 或运行 open ./hymy.app。"
