"""Gravity V2 — Unified Async & Sync Lemonade Server Client.
Supports LLM streaming (separating reasoning_content & content), tool calls,
embeddings, Whisper STT, Kokoro TTS, and model lifecycle management.
"""

from __future__ import annotations

import asyncio
import json
import mimetypes
import time
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx

from kernel.config import find_ffmpeg, settings


class LemonadeClient:
    """Clean client for Lemonade Server OpenAI-compatible + control APIs."""

    def __init__(self, base_url: Optional[str] = None, api_key: Optional[str] = None) -> None:
        self.base_url = (base_url or settings.lemonade_url).rstrip("/")
        self.api_url = f"{self.base_url}/api/v1"
        self.api_key = api_key if api_key is not None else settings.lemonade_api_key
        self._caps_cache: Dict[str, tuple[float, Dict[str, Any]]] = {}

    def _headers(self, json_ct: bool = True) -> Dict[str, str]:
        h: Dict[str, str] = {}
        if json_ct:
            h["Content-Type"] = "application/json"
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        return h

    # ── Status & Model Lifecycle ──────────────────────────────────────────────

    async def health(self) -> Dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                r = await client.get(f"{self.api_url}/health")
                if r.status_code == 200:
                    data = r.json()
                    data["healthy"] = data.get("status") == "ok"
                    return data
        except Exception as e:
            return {"healthy": False, "error": str(e)}
        return {"healthy": False}

    async def system_info(self) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{self.api_url}/system-info")
            r.raise_for_status()
            return r.json()

    async def list_models(self, show_all: bool = True) -> List[Dict[str, Any]]:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{self.api_url}/models", params={"show_all": str(show_all).lower()})
            r.raise_for_status()
            return r.json().get("data", [])

    async def load_model(self, model_name: str) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=120.0) as client:
            r = await client.post(
                f"{self.api_url}/load",
                headers=self._headers(),
                json={"model_name": model_name},
            )
            r.raise_for_status()
            return r.json() if r.content else {"ok": True, "model": model_name}

    async def unload_model(self, model_name: Optional[str] = None) -> Dict[str, Any]:
        payload = {"model_name": model_name} if model_name else {}
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.post(
                f"{self.api_url}/unload",
                headers=self._headers(),
                json=payload,
            )
            r.raise_for_status()
            return r.json() if r.content else {"ok": True}

    async def stats(self) -> Dict[str, Any]:
        """Returns live Lemonade inference stats (tok/s, TTFT, cache_tokens)."""
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                r = await client.get(f"{self.api_url}/stats")
                if r.status_code == 200:
                    return r.json()
        except Exception:
            pass
        return {}

    async def pull_model(
        self,
        model_name: str,
        checkpoint: Optional[str] = None,
        recipe: str = "llamacpp",
        **extra: Any,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"model_name": model_name}
        if checkpoint:
            payload["checkpoint"] = checkpoint
            payload["recipe"] = recipe
        payload.update({k: v for k, v in extra.items() if v is not None})
        async with httpx.AsyncClient(timeout=600.0) as client:
            r = await client.post(
                f"{self.api_url}/pull",
                headers=self._headers(),
                json=payload,
            )
            r.raise_for_status()
            return r.json() if r.content else {"ok": True, "model_name": model_name}

    async def get_model_capabilities(self, model_name: str) -> Dict[str, Any]:
        """Returns cached model capabilities (vision, tool_calling, labels, size)."""
        now = time.time()
        cached = self._caps_cache.get(model_name)
        if cached and (now - cached[0]) < 60.0:
            return cached[1]
        try:
            models = await self.list_models(show_all=True)
            for m in models:
                if m.get("id") == model_name:
                    labels = list(m.get("labels") or [])
                    info = {
                        "id": model_name,
                        "vision": "vision" in labels,
                        "tool_calling": "tool-calling" in labels,
                        "labels": labels,
                        "size": m.get("size"),
                        "downloaded": bool(m.get("downloaded")),
                    }
                    self._caps_cache[model_name] = (now, info)
                    return info
        except Exception:
            pass
        return {
            "id": model_name,
            "vision": "vision" in model_name.lower() or "vl" in model_name.lower() or "gemma-4" in model_name.lower(),
            "tool_calling": True,
            "labels": [],
            "size": None,
            "downloaded": False,
        }

    # ── Chat & Streaming (Reasoning + Content + Tool Calls) ───────────────────

    def _build_chat_payload(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        stream: bool = True,
        temperature: float = 0.6,
        max_tokens: Optional[int] = None,
        enable_thinking: Optional[bool] = None,
    ) -> Dict[str, Any]:
        chosen = model or settings.default_model
        payload: Dict[str, Any] = {
            "model": chosen,
            "messages": messages,
            "stream": stream,
            "temperature": temperature,
        }
        if max_tokens:
            payload["max_tokens"] = max_tokens
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        if enable_thinking is not None:
            payload["chat_template_kwargs"] = {"enable_thinking": bool(enable_thinking)}
        return payload

    async def chat_stream(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.6,
        max_tokens: Optional[int] = None,
        enable_thinking: Optional[bool] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Streams normalized chunks:
          {"type": "reasoning_delta", "content": "..."}
          {"type": "token_delta", "content": "..."}
          {"type": "tool_calls_complete", "tool_calls": [...], "content": "...", "reasoning": "..."}
        """
        payload = self._build_chat_payload(
            messages, model, tools, stream=True, temperature=temperature, max_tokens=max_tokens, enable_thinking=enable_thinking
        )
        accumulated_content: List[str] = []
        accumulated_reasoning: List[str] = []
        tool_calls_acc: Dict[int, Dict[str, Any]] = {}

        async with httpx.AsyncClient(timeout=180.0) as client:
            async with client.stream(
                "POST",
                f"{self.api_url}/chat/completions",
                headers=self._headers(),
                json=payload,
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        break
                    try:
                        chunk = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}

                    r_delta = delta.get("reasoning_content")
                    if r_delta:
                        accumulated_reasoning.append(r_delta)
                        yield {"type": "reasoning_delta", "content": r_delta}

                    c_delta = delta.get("content")
                    if c_delta:
                        accumulated_content.append(c_delta)
                        yield {"type": "token_delta", "content": c_delta}

                    for tc in delta.get("tool_calls") or []:
                        idx = int(tc.get("index", 0))
                        entry = tool_calls_acc.setdefault(
                            idx,
                            {"id": tc.get("id") or f"call_{idx}", "type": "function", "function": {"name": "", "arguments": ""}},
                        )
                        if tc.get("id"):
                            entry["id"] = tc["id"]
                        fn = tc.get("function") or {}
                        if fn.get("name"):
                            entry["function"]["name"] += fn["name"]
                        if fn.get("arguments"):
                            entry["function"]["arguments"] += fn["arguments"]

        ordered_tcs = [tool_calls_acc[k] for k in sorted(tool_calls_acc.keys())]
        yield {
            "type": "turn_complete",
            "content": "".join(accumulated_content),
            "reasoning": "".join(accumulated_reasoning),
            "tool_calls": ordered_tcs,
        }

    async def chat_complete(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.6,
        max_tokens: Optional[int] = None,
        enable_thinking: Optional[bool] = None,
    ) -> Dict[str, Any]:
        payload = self._build_chat_payload(
            messages, model, tools, stream=False, temperature=temperature, max_tokens=max_tokens, enable_thinking=enable_thinking
        )
        async with httpx.AsyncClient(timeout=180.0) as client:
            r = await client.post(
                f"{self.api_url}/chat/completions",
                headers=self._headers(),
                json=payload,
            )
            r.raise_for_status()
            return r.json()

    async def vision_ask(
        self,
        prompt: str,
        images_b64: List[str],
        model: Optional[str] = None,
        system: Optional[str] = None,
        max_tokens: int = 1800,
        temperature: float = 0.2,
    ) -> Dict[str, Any]:
        """Sends one or more base64 PNG/JPEG images to a Lemonade vision-capable model."""
        if not images_b64:
            return {"ok": False, "error": "Se requiere al menos una imagen para inspección visual."}
        chosen = (model or "").strip() or settings.vision_model
        parts: List[Dict[str, Any]] = [{"type": "text", "text": prompt}]
        for img in images_b64:
            url = img if img.startswith("data:") else f"data:image/png;base64,{img}"
            parts.append({"type": "image_url", "image_url": {"url": url}})
        msgs: List[Dict[str, Any]] = []
        if system:
            msgs.append({"role": "system", "content": system})
        msgs.append({"role": "user", "content": parts})
        try:
            res = await self.chat_complete(
                messages=msgs,
                model=chosen,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            choice = (res.get("choices") or [{}])[0]
            msg = choice.get("message") or {}
            answer = (msg.get("content") or "").strip()
            if not answer:
                return {
                    "ok": False,
                    "model": chosen,
                    "error": f"El modelo visual devolvió contenido vacío (finish_reason={choice.get('finish_reason')}).",
                }
            return {"ok": True, "model": chosen, "answer": answer, "usage": res.get("usage", {})}
        except Exception as e:
            return {"ok": False, "model": chosen, "error": str(e)}

    # ── Embeddings, Whisper STT, Kokoro TTS ───────────────────────────────────

    async def embed(self, texts: List[str], model: Optional[str] = None) -> List[List[float]]:
        chosen = model or settings.embed_model
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.post(
                f"{self.api_url}/embeddings",
                headers=self._headers(),
                json={"model": chosen, "input": texts},
            )
            r.raise_for_status()
            data = r.json().get("data", [])
            return [item["embedding"] for item in data]

    def embed_sync(self, texts: List[str], model: Optional[str] = None) -> List[List[float]]:
        chosen = model or settings.embed_model
        with httpx.Client(timeout=6.0) as client:
            r = client.post(
                f"{self.api_url}/embeddings",
                headers=self._headers(),
                json={"model": chosen, "input": texts},
            )
            r.raise_for_status()
            data = r.json().get("data", [])
            return [item["embedding"] for item in data]

    async def _maybe_transcode_to_wav(self, audio_bytes: bytes, filename: str) -> tuple[bytes, str, str]:
        suffix = Path(filename or "audio.wav").suffix.lower()
        if suffix in {".webm", ".ogg", ".opus", ".m4a"}:
            ffmpeg_bin = find_ffmpeg()
            if ffmpeg_bin:
                try:
                    proc = await asyncio.create_subprocess_exec(
                        ffmpeg_bin, "-y", "-i", "pipe:0", "-ar", "16000", "-ac", "1", "-f", "wav", "pipe:1",
                        stdin=asyncio.subprocess.PIPE,
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.PIPE,
                    )
                    out_b, _ = await asyncio.wait_for(proc.communicate(input=audio_bytes), timeout=30.0)
                    if proc.returncode == 0 and out_b:
                        return out_b, "audio.wav", "audio/wav"
                except Exception:
                    pass
        mime = mimetypes.guess_type(filename)[0] or "audio/wav"
        return audio_bytes, filename or "audio.wav", mime

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "audio.wav",
        model: Optional[str] = None,
        language: Optional[str] = None,
    ) -> Dict[str, Any]:
        chosen = model or settings.stt_model
        payload_bytes, clean_name, mime = await self._maybe_transcode_to_wav(audio_bytes, filename)
        form_data: Dict[str, Any] = {"model": chosen}
        if language:
            form_data["language"] = language
        files = {"file": (clean_name, payload_bytes, mime)}
        async with httpx.AsyncClient(timeout=120.0) as client:
            r = await client.post(
                f"{self.api_url}/audio/transcriptions",
                headers=self._headers(json_ct=False),
                data=form_data,
                files=files,
            )
            r.raise_for_status()
            return r.json()

    async def speak(
        self,
        text: str,
        voice: Optional[str] = None,
        model: Optional[str] = None,
        response_format: str = "wav",
    ) -> bytes:
        chosen_model = model or settings.tts_model
        chosen_voice = voice or settings.tts_voice
        async with httpx.AsyncClient(timeout=120.0) as client:
            r = await client.post(
                f"{self.api_url}/audio/speech",
                headers=self._headers(),
                json={
                    "model": chosen_model,
                    "input": text,
                    "voice": chosen_voice,
                    "response_format": response_format,
                },
            )
            r.raise_for_status()
            return r.content


lemonade_client = LemonadeClient()
