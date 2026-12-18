"""Prepare the pinned model and public sample used by the offline demo."""

import hashlib
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "models" / "zipformer-zh-en"
SAMPLE = MODEL / "test_wavs" / "0.wav"
BASE_URL = (
    "https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-bilingual-zh-en-2023-02-20"
    "/resolve/98590b7ed6443e77b714204da2757d75e1a642f4/"
)
FILES = {
    "tokens.txt": (56317, None),
    "encoder-epoch-99-avg-1.int8.onnx": (
        181895032, "8fa764187a261844f859d7143ebaa563af5d10adfece4c18a8f414c88cba2a9b"
    ),
    "decoder-epoch-99-avg-1.onnx": (
        13876452, "2e3b5ec371f8899ee6acd829fd753ba45772df57a91bdf37cde3136354e7db7d"
    ),
    "joiner-epoch-99-avg-1.int8.onnx": (
        3228404, "1ed689c5ed19dbaa725d9d191bb4822b5f4855a39e1ffd28cbc1f340d25b2ee0"
    ),
    "test_wavs/0.wav": (321744, None),
}


def valid(path, size, checksum):
    if not path.is_file() or path.stat().st_size != size:
        return False
    if checksum is None:
        return True
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest() == checksum


def prepare_model():
    for name, (size, checksum) in FILES.items():
        destination = MODEL / name
        if valid(destination, size, checksum):
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        print(f"下载 {name}（{size / 1_000_000:.1f} MB）", flush=True)
        with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as file:
            temporary = Path(file.name)
        try:
            subprocess.run(
                ["/usr/bin/curl", "-fsSL", "--retry", "2", "--connect-timeout", "15",
                 "--output", str(temporary), BASE_URL + name],
                check=True,
            )
            if not valid(temporary, size, checksum):
                raise RuntimeError(f"下载文件校验失败：{name}")
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    prepare_model()
