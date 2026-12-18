"""Stream float PCM from the system tap or the bundled sample into Zipformer."""

import os
from pathlib import Path
import select
import subprocess
import sys
import time
import wave

import numpy as np
import sherpa_onnx

from model import MODEL, ROOT, SAMPLE

if getattr(sys, "frozen", False):
    CAPTURE = ROOT / "hymy-audio"
else:
    CAPTURE = ROOT / "hymy.app" / "Contents" / "MacOS" / "hymy"
HAVE_AUDIO = 0.0003


def load_recognizer():
    return sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=str(MODEL / "tokens.txt"),
        encoder=str(MODEL / "encoder-epoch-99-avg-1.int8.onnx"),
        decoder=str(MODEL / "decoder-epoch-99-avg-1.onnx"),
        joiner=str(MODEL / "joiner-epoch-99-avg-1.int8.onnx"),
        num_threads=2,
        enable_endpoint_detection=True,
        rule2_min_trailing_silence=0.7,
        rule3_min_utterance_length=12.0,
    )


class Decoder:
    def __init__(self, recognizer, sample_rate, emit):
        self.recognizer = recognizer
        self.stream = recognizer.create_stream()
        self.sample_rate = sample_rate
        self.emit = emit
        self.partial = ""

    def _result(self):
        while self.recognizer.is_ready(self.stream):
            self.recognizer.decode_stream(self.stream)
        return self.recognizer.get_result(self.stream).strip()

    def feed(self, samples):
        self.stream.accept_waveform(self.sample_rate, samples)
        result = self._result()
        if self.recognizer.is_endpoint(self.stream):
            if result:
                self.emit("final", result)
            self.recognizer.reset(self.stream)
            self.partial = ""
        elif result != self.partial:
            self.partial = result
            self.emit("partial", result)

    def finish(self):
        self.stream.accept_waveform(
            self.sample_rate, np.zeros(round(self.sample_rate * 0.5), dtype=np.float32)
        )
        self.stream.input_finished()
        result = self._result()
        if result:
            self.emit("final", result)


def run_demo(recognizer, emit, stop, realtime=True):
    with wave.open(str(SAMPLE), "rb") as source:
        sample_rate = source.getframerate()
        if source.getsampwidth() != 2 or source.getnchannels() != 1:
            raise ValueError("体验音频需要单声道 16 位 WAV")
        decoder = Decoder(recognizer, sample_rate, emit)
        emit("ready", "")
        while not stop.is_set():
            block = source.readframes(sample_rate // 10)
            if not block:
                break
            samples = np.frombuffer(block, dtype="<i2").astype(np.float32) / 32768
            decoder.feed(samples)
            if realtime and stop.wait(len(samples) / sample_rate):
                break
        decoder.finish()


def run_capture(recognizer, emit, stop, silent=False):
    command = [os.environ.get("HYMY_CAPTURE", str(CAPTURE)), "--capture"]
    if silent:
        command.append("--silent")
    if not Path(command[0]).is_file():
        raise RuntimeError("缺少音频采集组件，请先运行 ./setup.sh")

    proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    pending = bytearray()
    stderr = bytearray()
    decoder = None
    received_audio = False
    stopping_at = None
    last_bytes = time.monotonic()
    try:
        pipes = {proc.stdout, proc.stderr}
        while pipes:
            now = time.monotonic()
            if stop.is_set() and stopping_at is None:
                stopping_at = now
                proc.stdin.close()
            if stopping_at is not None and now - stopping_at > 2:
                break
            if stopping_at is None and now - last_bytes > 45:
                raise RuntimeError("没有收到系统音频，请检查「系统设置 → 隐私与安全性 → 屏幕与系统音频录制」。")

            readable, _, _ = select.select(list(pipes), [], [], 0.1)
            for pipe in readable:
                data = os.read(pipe.fileno(), 16384)
                if not data:
                    pipes.remove(pipe)
                    continue
                if pipe == proc.stderr:
                    stderr.extend(data)
                    del stderr[:-4096]
                    continue
                last_bytes = now
                pending.extend(data)
                if decoder is None:
                    delimiter = pending.find(b"\n")
                    if delimiter < 0 and len(pending) <= 64:
                        continue
                    if delimiter < 0 or not pending.startswith(b"HYM1 "):
                        raise RuntimeError("无法读取系统音频格式")
                    rate = float(pending[5:delimiter])
                    del pending[:delimiter + 1]
                    decoder = Decoder(recognizer, rate, emit)
                    emit("ready", "")

                size = len(pending) // 4 * 4
                if size:
                    samples = np.frombuffer(bytes(pending[:size]), dtype="<f4")
                    del pending[:size]
                    if not received_audio and np.max(np.abs(samples)) > HAVE_AUDIO:
                        received_audio = True
                        emit("signal", "")
                    decoder.feed(samples)
    finally:
        try:
            proc.stdin.close()
            try:
                proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        finally:
            proc.stdout.close()
            proc.stderr.close()
            if decoder is not None:
                decoder.finish()

    if not stop.is_set():
        detail = stderr.decode(errors="replace").strip().splitlines()
        raise RuntimeError(detail[-1] if detail else "系统音频流已断开，请重新开始。")
