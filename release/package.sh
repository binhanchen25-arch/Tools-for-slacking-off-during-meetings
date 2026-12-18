#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

interpreter="${PYTHON:-$PWD/.venv/bin/python}"
arch="$("$interpreter" -c 'import platform; print(platform.machine())')"
case "$arch" in
    arm64) label=Apple-Silicon ;;
    x86_64) label=Intel ;;
    *) echo "不支持的架构：$arch" >&2; exit 1 ;;
esac

build="$PWD/.build-release/$arch"
mkdir -p "$build"
if [[ ! -x "$build/venv/bin/python" ]]; then
    "$interpreter" -m venv "$build/venv"
fi
python="$build/venv/bin/python"
"$python" -m pip --disable-pip-version-check install -r requirements.txt numpy==2.5.5 pyinstaller==6.22.3
"$python" model.py

stage="$(mktemp -d "$build/stage.XXXXXX")"
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/licenses/ONNX-Runtime" "$stage/licenses/PyObjC"
curl -fsSL --retry 2 -o "$stage/licenses/PyObjC/License.txt" \
    https://raw.githubusercontent.com/ronaldoussoren/pyobjc/v13.1/pyobjc-core/License.txt
for notice in LICENSE ThirdPartyNotices.txt; do
    curl -fsSL --retry 2 -o "$stage/licenses/ONNX-Runtime/$notice" \
        "https://cdn.jsdelivr.net/gh/microsoft/onnxruntime@v1.28.2/$notice"
done

xcrun --sdk macosx swiftc -O -target "${arch}-apple-macosx14.2" native/tap.swift -o "$stage/hymy-audio"
HYMY_RELEASE_BUILD="$stage" HYMY_RELEASE_ARCH="$arch" PYINSTALLER_CONFIG_DIR="$build/cache" \
    "$python" -m PyInstaller --noconfirm --distpath "$stage/output" --workpath "$stage/work" release/hymy.spec

app="$stage/output/hymy.app"
codesign --verify --deep --strict "$app"
mkdir -p "$stage/share"
mv "$app" "$stage/share/"
cp release/使用说明.txt "$stage/share/README.txt"
archive="hymy-0.1-macOS-$label.zip"
ditto -c -k --norsrc "$stage/share" "$stage/$archive"
mkdir -p dist
mv -f "$stage/$archive" "dist/$archive"
echo "分发包：$PWD/dist/$archive"
