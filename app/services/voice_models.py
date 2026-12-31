from __future__ import annotations

import tarfile
import threading
import urllib.request
from pathlib import Path

from app.core.config import settings

ASR_ARCHIVE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-streaming-zipformer-bilingual-zh-en-2023-02-20.tar.bz2"
TTS_ARCHIVE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/sherpa-onnx-vits-zh-ll.tar.bz2"
ASR_DIR_NAME = "sherpa-onnx-streaming-zipformer-bilingual-zh-en-2023-02-20"
TTS_DIR_NAME = "sherpa-onnx-vits-zh-ll"

_state_lock = threading.Lock()
_state = {"status": "not_started", "stage": "", "downloaded": 0, "total": 0, "error": ""}


def model_paths() -> dict[str, Path]:
    root = Path(settings.voice_model_dir).expanduser()
    asr = root / "asr" / ASR_DIR_NAME
    tts = root / "tts" / TTS_DIR_NAME
    return {
        "root": root,
        "asr_dir": asr,
        "encoder": asr / "encoder-epoch-99-avg-1.int8.onnx",
        "decoder": asr / "decoder-epoch-99-avg-1.onnx",
        "joiner": asr / "joiner-epoch-99-avg-1.int8.onnx",
        "tokens": asr / "tokens.txt",
        "tts_dir": tts,
        "tts_model": tts / "model.onnx",
        "tts_lexicon": tts / "lexicon.txt",
        "tts_tokens": tts / "tokens.txt",
    }


def model_status() -> dict:
    paths = model_paths()
    asr_ready = all(paths[k].is_file() for k in ("encoder", "decoder", "joiner", "tokens"))
    tts_ready = all(paths[k].is_file() for k in ("tts_model", "tts_lexicon", "tts_tokens"))
    with _state_lock:
        state = dict(_state)
    return {
        "asr_ready": asr_ready,
        "tts_ready": tts_ready,
        "ready": asr_ready and tts_ready,
        "download": state,
        "model_dir": str(paths["root"]),
        "first_run_download_required": not (asr_ready and tts_ready),
    }


def _download_and_extract(url: str, destination: Path, stage: str) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / "model-download.tar.bz2"
    request = urllib.request.Request(url, headers={"User-Agent": "PersonalAILifeOS/1.0"})
    downloaded = 0
    with urllib.request.urlopen(request, timeout=60) as response, archive.open("wb") as output:
        total = int(response.headers.get("Content-Length", "0") or 0)
        with _state_lock:
            _state.update({"stage": stage, "downloaded": 0, "total": total})
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            output.write(chunk)
            downloaded += len(chunk)
            with _state_lock:
                _state["downloaded"] = downloaded
                _state["total"] = total
    with tarfile.open(archive, "r:bz2") as bundle:
        bundle.extractall(destination, filter="data")
    archive.unlink(missing_ok=True)


def download_default_models() -> None:
    paths = model_paths()
    if model_status()["ready"]:
        return
    with _state_lock:
        if _state["status"] == "downloading":
            return
        _state.update({"status": "downloading", "stage": "准备下载", "downloaded": 0, "total": 0, "error": ""})
    try:
        if not all(paths[k].is_file() for k in ("encoder", "decoder", "joiner", "tokens")):
            _download_and_extract(ASR_ARCHIVE, paths["root"] / "asr", "下载中英文流式语音识别模型")
        if not all(paths[k].is_file() for k in ("tts_model", "tts_lexicon", "tts_tokens")):
            _download_and_extract(TTS_ARCHIVE, paths["root"] / "tts", "下载中文离线语音合成模型")
        if not model_status()["ready"]:
            raise RuntimeError("模型压缩包已下载，但缺少预期模型文件；请检查模型目录后重试")
        with _state_lock:
            _state.update({"status": "ready", "stage": "模型已就绪", "downloaded": 0, "total": 0, "error": ""})
    except Exception as exc:
        with _state_lock:
            _state.update({"status": "error", "stage": "模型下载失败", "error": str(exc), "downloaded": 0, "total": 0})
        raise
