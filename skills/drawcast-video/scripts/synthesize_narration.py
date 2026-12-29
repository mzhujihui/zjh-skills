#!/usr/bin/env python3
"""
Drawcast 2.0.0 双轨本地配音合成器（支持免费 edge-tts 与高品质 gemini-api tts）。
读取 `drawcast narration export` 产出的 request.json，按句内容哈希缓存，
输出标准 result.json 与经 ffmpeg 降噪/防爆音处理的 48kHz 单声道 WAV 文件。
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


CACHE_DIR = Path.home() / ".drawcast" / "cache"


def run_cmd(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=check, capture_output=True, text=True)


def normalize_to_wav(src_audio: Path, dst_wav: Path) -> None:
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src_audio),
        "-ar",
        "48000",
        "-ac",
        "1",
        "-af",
        "afade=t=in:st=0:d=0.015,alimiter=limit=0.92:attack=5:release=50",
        "-c:a",
        "pcm_s16le",
        str(dst_wav),
    ]
    res = run_cmd(cmd, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg normalize failed: {res.stderr.strip()}")


def synth_edge(text: str, voice: str, rate: str, dst_wav: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        raw_mp3 = Path(tmp) / "raw.mp3"
        cmd = [
            "uvx",
            "--from",
            "edge-tts",
            "edge-tts",
            "--voice",
            voice,
            f"--rate={rate}",
            "--text",
            text,
            "--write-media",
            str(raw_mp3),
        ]
        res = run_cmd(cmd, check=False)
        if res.returncode != 0 or not raw_mp3.is_file() or raw_mp3.stat().st_size == 0:
            raise RuntimeError(f"edge-tts failed: {res.stderr.strip() or res.stdout.strip()}")
        normalize_to_wav(raw_mp3, dst_wav)


def synth_gemini(text: str, voice: str, dst_wav: Path) -> None:
    gemini_bin = shutil.which("gemini-api") or str(Path.home() / ".local" / "bin" / "gemini-api")
    with tempfile.TemporaryDirectory() as tmp:
        raw_out = Path(tmp) / "raw.wav"
        cmd = [gemini_bin, "tts", text, "-o", str(raw_out)]
        if voice and voice != "default":
            cmd.extend(["--voice", voice])
        res = run_cmd(cmd, check=False)
        if res.returncode != 0 or not raw_out.is_file() or raw_out.stat().st_size == 0:
            raise RuntimeError(f"gemini-api tts failed: {res.stderr.strip() or res.stdout.strip()}")
        normalize_to_wav(raw_out, dst_wav)


def main() -> int:
    parser = argparse.ArgumentParser(description="Synthesize Drawcast 2.0.0 narration audio")
    parser.add_argument("--request", required=True, help="Path to request.json from `drawcast narration export`")
    parser.add_argument("--out-dir", required=True, help="Directory to write result.json and WAV files")
    parser.add_argument("--provider", choices=["edge", "gemini"], default="edge", help="TTS provider (default: edge)")
    parser.add_argument("--voice", default="", help="Voice name (edge default: zh-CN-YunxiNeural; gemini default: default)")
    parser.add_argument("--rate", default="+6%", help="Speaking rate for edge-tts (default: +6%%)")
    args = parser.parse_args()

    req_path = Path(args.request).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    voice = args.voice or ("zh-CN-YunxiNeural" if args.provider == "edge" else "default")
    req = json.loads(req_path.read_text(encoding="utf-8"))

    tasks = []
    for step in req.get("steps", []):
        for sent in step.get("sentences", []):
            sid = sent["id"]
            text = sent["text"].strip()
            key = hashlib.sha256(f"{args.provider}|{voice}|{args.rate}|{text}".encode("utf-8")).hexdigest()[:20]
            cached_wav = CACHE_DIR / f"{key}.wav"
            target_wav = out_dir / f"{sid}.wav"
            tasks.append((sid, text, cached_wav, target_wav))

    def process_one(item: tuple[str, str, Path, Path]) -> tuple[str, str, bool]:
        sid, text, cached_wav, target_wav = item
        if cached_wav.is_file() and cached_wav.stat().st_size > 1000:
            shutil.copy2(cached_wav, target_wav)
            return sid, target_wav.name, True
        if args.provider == "edge":
            synth_edge(text, voice, args.rate, cached_wav)
        else:
            synth_gemini(text, voice, cached_wav)
        shutil.copy2(cached_wav, target_wav)
        return sid, target_wav.name, False

    sentences_out = []
    cache_hits = 0
    synthesized = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for sid, fname, hit in pool.map(process_one, tasks):
            if hit:
                cache_hits += 1
            else:
                synthesized += 1
            sentences_out.append({"id": sid, "audio": fname})

    result = {
        "version": req.get("version", 1),
        "fingerprint": req["fingerprint"],
        "sentences": sentences_out,
    }
    result_path = out_dir / "result.json"
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OK: {len(sentences_out)} sentences ({synthesized} synthesized, {cache_hits} cached) -> {result_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
