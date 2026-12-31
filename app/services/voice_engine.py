from __future__ import annotations

import os
from functools import lru_cache

from app.services.voice_models import model_paths


@lru_cache(maxsize=1)
def get_asr_recognizer():
    try:
        import sherpa_onnx
    except ImportError as exc:
        raise RuntimeError("本地语音引擎未安装。请安装 requirements-voice.txt 后重启桌面程序。") from exc

    paths = model_paths()
    required = ("encoder", "decoder", "joiner", "tokens")
    missing = [str(paths[name]) for name in required if not paths[name].is_file()]
    if missing:
        raise RuntimeError("流式语音识别模型未安装。请先在语音页面下载本地语音模型。")
    return sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=str(paths["tokens"]),
        encoder=str(paths["encoder"]),
        decoder=str(paths["decoder"]),
        joiner=str(paths["joiner"]),
        num_threads=max(1, min(4, os.cpu_count() or 1)),
        sample_rate=16000,
        feature_dim=80,
        enable_endpoint_detection=True,
        rule1_min_trailing_silence=1.5,
        rule2_min_trailing_silence=0.65,
        rule3_min_utterance_length=300,
        decoding_method="greedy_search",
        provider="cpu",
    )


@lru_cache(maxsize=1)
def get_tts_engine():
    try:
        import sherpa_onnx
    except ImportError as exc:
        raise RuntimeError("本地语音引擎未安装。请安装 requirements-voice.txt 后重启桌面程序。") from exc

    paths = model_paths()
    required = ("tts_model", "tts_lexicon", "tts_tokens")
    missing = [str(paths[name]) for name in required if not paths[name].is_file()]
    if missing:
        raise RuntimeError("中文语音合成模型未安装。请先在语音页面下载本地语音模型。")

    rule_fsts = [paths["tts_dir"] / name for name in ("phone.fst", "date.fst", "number.fst")]
    rule_fsts_value = ",".join(str(path) for path in rule_fsts if path.is_file())
    config = sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                model=str(paths["tts_model"]),
                lexicon=str(paths["tts_lexicon"]),
                tokens=str(paths["tts_tokens"]),
            ),
            provider="cpu",
            num_threads=max(1, min(4, os.cpu_count() or 1)),
        ),
        rule_fsts=rule_fsts_value,
        max_num_sentences=1,
    )
    if not config.validate():
        raise RuntimeError("中文语音合成模型配置无效，请重新下载模型")
    return sherpa_onnx.OfflineTts(config)
