from __future__ import annotations

import asyncio
import ipaddress
import json
import re
from contextlib import suppress

from fastapi import APIRouter, BackgroundTasks, Depends, Request, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.api.desktop import _check_local_request
from app.core.config import settings
from app.core.security import decode_access_token, get_current_user_id
from app.db import SessionLocal, get_db
from app.models import AIUsage, User
from app.models.life_os import Conversation, ConversationMessage
from app.services.ai_gateway import AIRequest, AIGateway
from app.services.ai_provider import OpenAICompatibleProvider
from app.services.life_os import add_message, auto_archive_message, create_conversation
from app.services.memory_service import retrieve_context
from app.services.runtime_config import load_runtime_config
from app.services.voice_engine import get_asr_recognizer, get_tts_engine
from app.services.voice_models import download_default_models, model_status

router = APIRouter(prefix="/api/voice", tags=["voice"])


@router.get("/models")
def get_models(request: Request, user_id: int = Depends(get_current_user_id)):
    _check_local_request(request)
    return model_status()


@router.post("/models/download")
def start_model_download(
    request: Request,
    background_tasks: BackgroundTasks,
    user_id: int = Depends(get_current_user_id),
):
    _check_local_request(request)
    status = model_status()
    if status["ready"]:
        return status
    if status["download"]["status"] != "downloading":
        background_tasks.add_task(download_default_models)
    return {"status": "started", **model_status()}


def _extract_speakable(buffer: str, final: bool = False) -> tuple[list[str], str]:
    """Split a streamed LLM buffer into short, speakable phrases."""
    output: list[str] = []
    remaining = buffer
    while remaining:
        match = re.search(r"[。！？!?；;\n]", remaining)
        if match:
            boundary = match.end()
        elif len(remaining) > 90:
            candidates = [remaining.rfind(mark, 0, 90) for mark in ("，", ",", " ")]
            boundary = max(candidates)
            if boundary < 45:
                boundary = 90
            else:
                boundary += 1
        else:
            break
        phrase = remaining[:boundary].strip()
        if phrase:
            output.append(phrase)
        remaining = remaining[boundary:]
    if final and remaining.strip():
        output.append(remaining.strip())
        remaining = ""
    return output, remaining


async def _send_audio_sentence(websocket: WebSocket, sentence: str, tts):
    import numpy as np

    audio = await asyncio.to_thread(tts.generate, sentence)
    if len(audio.samples) == 0:
        return
    await websocket.send_json({"type": "audio_start", "sample_rate": int(audio.sample_rate)})
    pcm = np.asarray(audio.samples, dtype="<f4").tobytes()
    chunk_size = 4096 * 4
    for offset in range(0, len(pcm), chunk_size):
        await websocket.send_bytes(pcm[offset:offset + chunk_size])
        await asyncio.sleep(0)


async def _send_assistant_reply(
    websocket: WebSocket, db: Session, user_id: int, text: str, conversation_id: int
) -> None:
    if not text.strip():
        return

    user_message = add_message(db, user_id, conversation_id, "user", text)
    conversation = db.query(Conversation).filter_by(id=conversation_id, user_id=user_id).first()
    risk_alerts = auto_archive_message(db, user_id, conversation, user_message) if conversation else []
    await websocket.send_json({
        "type": "user_message",
        "text": text,
        "risk_alerts": [
            {"category": a.category, "severity": a.severity, "evidence": a.evidence, "advice": a.advice}
            for a in risk_alerts
        ],
    })

    config = load_runtime_config(db)
    gateway = AIGateway()
    if config.ai_api_url and config.ai_api_key and config.ai_model:
        gateway.register(
            OpenAICompatibleProvider(config.ai_api_url, config.ai_api_key, config.ai_model),
            default=True,
        )

    system = (
        "你是用户的个人AI助理。用自然、适合口语播报的中文回答，先给结论，再给必要细节。"
        "保持上下文连续，但绝不虚构用户记忆。个人画像是用户的阶段性自述，可能变化；"
        "使用时应自然核对，不要把推测当事实，也不要给用户贴心理或性格标签。"
        "健康相关内容仅用于健康管理和风险提示，不替代医生诊断。"
    )
    memories = retrieve_context(db, user_id, limit=12, max_chars=6000)
    if memories:
        system += "\n用户相关长期记忆：\n- " + "\n- ".join(memories)

    history = (
        db.query(ConversationMessage)
        .filter(
            ConversationMessage.conversation_id == conversation_id,
            ConversationMessage.role.in_(["user", "assistant"]),
        )
        .order_by(ConversationMessage.id.desc())
        .limit(10)
        .all()
    )
    history.reverse()
    messages = [{"role": "system", "content": system}]
    messages.extend({"role": item.role, "content": item.content[-6000:]} for item in history)
    request = AIRequest(user_id=user_id, messages=messages, max_tokens=1200)

    response_text = ""
    pending_speech = ""
    usage: dict = {}
    tts = None
    tts_failed = False
    saved = False

    async def speak_ready(final: bool = False) -> None:
        nonlocal pending_speech, tts, tts_failed
        phrases, pending_speech = _extract_speakable(pending_speech, final=final)
        for phrase in phrases:
            if tts_failed:
                continue
            try:
                if tts is None:
                    tts = await asyncio.to_thread(get_tts_engine)
                await _send_audio_sentence(websocket, phrase, tts)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                tts_failed = True
                await websocket.send_json({"type": "tts_error", "message": str(exc)})

    try:
        await websocket.send_json({"type": "assistant_start"})
        async for event in gateway.stream_chat(request):
            if event.get("type") == "delta":
                delta = str(event.get("text") or "")
                if not delta:
                    continue
                response_text += delta
                pending_speech += delta
                await websocket.send_json({"type": "assistant_delta", "text": delta})
                await speak_ready()
            elif event.get("type") == "usage":
                usage = event

        await speak_ready(final=True)
        if response_text.strip():
            add_message(db, user_id, conversation_id, "assistant", response_text)
            if usage:
                db.add(AIUsage(
                    user_id=user_id,
                    provider=str(usage.get("provider") or "openai_compatible"),
                    model=str(usage.get("model") or config.ai_model or "unknown"),
                    input_tokens=int(usage.get("input_tokens") or 0),
                    output_tokens=int(usage.get("output_tokens") or 0),
                    request_id=usage.get("request_id"),
                ))
            db.commit()
            saved = True
        await websocket.send_json({"type": "assistant_done", "conversation_id": conversation_id})
    except asyncio.CancelledError:
        if response_text.strip() and not saved:
            add_message(db, user_id, conversation_id, "assistant", response_text)
            db.commit()
        raise
    except Exception as exc:
        if response_text.strip() and not saved:
            add_message(db, user_id, conversation_id, "assistant", response_text)
            db.commit()
        await websocket.send_json({"type": "error", "message": str(exc)})


@router.websocket("/ws")
async def voice_websocket(websocket: WebSocket):
    if not settings.desktop_mode:
        await websocket.close(code=4404, reason="Desktop voice is not enabled")
        return

    origin = websocket.headers.get("origin", "")
    if settings.desktop_origin and origin != settings.desktop_origin:
        await websocket.close(code=4403, reason="Invalid desktop origin")
        return
    client_host = websocket.client.host if websocket.client else ""
    try:
        if not ipaddress.ip_address(client_host).is_loopback:
            await websocket.close(code=4403, reason="Local desktop access only")
            return
    except ValueError:
        await websocket.close(code=4403, reason="Local desktop access only")
        return

    try:
        user_id = decode_access_token(websocket.query_params.get("token", ""))
    except Exception:
        await websocket.close(code=4401, reason="Authentication required")
        return

    db: Session = SessionLocal()
    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user:
        db.close()
        await websocket.close(code=4401, reason="User not found")
        return

    try:
        recognizer = await asyncio.to_thread(get_asr_recognizer)
    except Exception as exc:
        db.close()
        await websocket.accept()
        await websocket.send_json({"type": "error", "message": str(exc)})
        await websocket.close(code=4409, reason="Speech model is not ready")
        return

    await websocket.accept()
    stream = recognizer.create_stream()
    conversation_id: int | None = None
    assistant_task: asyncio.Task | None = None
    partial_text = ""
    loud_frames = 0

    async def cancel_assistant() -> None:
        nonlocal assistant_task
        if assistant_task and not assistant_task.done():
            assistant_task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await assistant_task
        assistant_task = None

    async def start_reply(message_text: str) -> None:
        nonlocal assistant_task, conversation_id
        had_active_reply = assistant_task is not None and not assistant_task.done()
        await cancel_assistant()
        if had_active_reply:
            await websocket.send_json({"type": "interrupted", "reason": "new_turn"})
        if conversation_id is None:
            conversation = create_conversation(db, user_id, kind="voice")
            conversation_id = conversation.id

        async def guarded_reply() -> None:
            try:
                await _send_assistant_reply(
                    websocket, db, user_id, message_text, conversation_id
                )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                with suppress(Exception):
                    await websocket.send_json({"type": "error", "message": str(exc)})

        assistant_task = asyncio.create_task(guarded_reply())

    try:
        await websocket.send_json({
            "type": "ready",
            "message": "本机语音通道已连接。可以直接说话，也可以在文字框输入。",
        })
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break

            if message.get("text"):
                try:
                    command = json.loads(message["text"])
                except json.JSONDecodeError:
                    continue
                if command.get("type") == "interrupt":
                    await cancel_assistant()
                    await websocket.send_json({"type": "interrupted"})
                elif command.get("type") == "text":
                    message_text = str(command.get("text", "")).strip()
                    if message_text:
                        await start_reply(message_text)
                elif command.get("type") == "end":
                    break
                continue

            audio_bytes = message.get("bytes")
            if not audio_bytes:
                continue
            import numpy as np
            samples = np.frombuffer(audio_bytes, dtype="<f4")
            if samples.size == 0:
                continue

            rms = float(np.sqrt(np.mean(np.square(samples))))
            if assistant_task and not assistant_task.done() and rms > 0.022:
                loud_frames += 1
                if loud_frames >= 3:
                    await cancel_assistant()
                    loud_frames = 0
                    await websocket.send_json({"type": "interrupted", "reason": "barge_in"})
            else:
                loud_frames = 0

            stream.accept_waveform(16000, samples)
            while recognizer.is_ready(stream):
                recognizer.decode_stream(stream)

            transcript = recognizer.get_result(stream).strip()
            if transcript and transcript != partial_text:
                partial_text = transcript
                await websocket.send_json({
                    "type": "transcript",
                    "text": transcript,
                    "final": False,
                })

            if recognizer.is_endpoint(stream):
                final_text = transcript or partial_text
                recognizer.reset(stream)
                partial_text = ""
                if final_text:
                    await websocket.send_json({
                        "type": "transcript",
                        "text": final_text,
                        "final": True,
                    })
                    await start_reply(final_text)

    except WebSocketDisconnect:
        pass
    finally:
        await cancel_assistant()
        db.close()
