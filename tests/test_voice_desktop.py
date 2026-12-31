from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect

from app.api.desktop import _check_local_request
from app.api.voice import _extract_speakable
from app.core.config import settings
from app.services.voice_models import model_status
from app.models import Base
import app.models.admin  # noqa: F401


def test_streamed_speech_splits_at_sentence_boundaries():
    phrases, remaining = _extract_speakable("你好。What next?继续！")
    assert phrases == ["你好。", "What next?", "继续！"]
    assert remaining == ""


def test_streamed_speech_keeps_partial_sentence_until_more_tokens_arrive():
    phrases, remaining = _extract_speakable("这是一个")
    assert phrases == []
    assert remaining == "这是一个"
    phrases, remaining = _extract_speakable(remaining + "完整句子。")
    assert phrases == ["这是一个完整句子。"]
    assert remaining == ""


def test_voice_models_are_not_ready_until_both_asr_and_tts_exist(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "voice_model_dir", str(tmp_path))
    status = model_status()
    assert status["asr_ready"] is False
    assert status["tts_ready"] is False
    assert status["ready"] is False

    asr = Path(status["model_dir"]) / "asr" / "sherpa-onnx-streaming-zipformer-bilingual-zh-en-2023-02-20"
    tts = Path(status["model_dir"]) / "tts" / "sherpa-onnx-vits-zh-ll"
    asr.mkdir(parents=True)
    tts.mkdir(parents=True)
    for name in (
        "encoder-epoch-99-avg-1.int8.onnx",
        "decoder-epoch-99-avg-1.onnx",
        "joiner-epoch-99-avg-1.int8.onnx",
        "tokens.txt",
    ):
        (asr / name).touch()
    for name in ("model.onnx", "lexicon.txt", "tokens.txt"):
        (tts / name).touch()

    status = model_status()
    assert status["asr_ready"] is True
    assert status["tts_ready"] is True
    assert status["ready"] is True


def test_desktop_api_is_disabled_outside_desktop_mode(monkeypatch):
    class Client:
        host = "127.0.0.1"

    class Request:
        client = Client()
        headers = {}

    monkeypatch.setattr(settings, "desktop_mode", False)
    with pytest.raises(HTTPException) as exc:
        _check_local_request(Request())
    assert exc.value.status_code == 404


def test_desktop_api_rejects_non_loopback_request(monkeypatch):
    class Client:
        host = "192.0.2.10"

    class Request:
        client = Client()
        headers = {}

    monkeypatch.setattr(settings, "desktop_mode", True)
    with pytest.raises(HTTPException) as exc:
        _check_local_request(Request())
    assert exc.value.status_code == 403


def test_all_current_tables_can_be_created_in_local_sqlite():
    engine = create_engine("sqlite:///:memory:")
    try:
        Base.metadata.create_all(bind=engine)
        tables = set(inspect(engine).get_table_names())
        assert {"users", "memories", "conversations", "profile_facts", "system_settings"} <= tables
    finally:
        engine.dispose()
