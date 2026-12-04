"""Gravity V2 — Unified Model Router (Lemonade Local + LiteLLM Cloud)."""

from __future__ import annotations

from typing import Any, AsyncGenerator, Dict, List, Optional

import litellm

from kernel.config import settings
from kernel.lemonade_client import lemonade_client

# Prefix conventions for cloud models routed via LiteLLM
CLOUD_PREFIXES = ("openai/", "anthropic/", "groq/", "nvidia_nim/", "openrouter/", "gemini/", "deepseek/")


class ModelRouter:
    """Routes local inference to LemonadeClient and cloud models to LiteLLM."""

    def is_cloud_model(self, model: str) -> bool:
        return any((model or "").startswith(p) for p in CLOUD_PREFIXES)

    @staticmethod
    def messages_have_images(messages: List[Dict[str, Any]]) -> bool:
        for msg in messages:
            content = msg.get("content")
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "image_url":
                        return True
        return False

    def resolve_model(
        self,
        requested: Optional[str] = None,
        profile: str = "default",
        has_images: bool = False,
    ) -> str:
        req = (requested or "").strip()
        if req:
            if has_images and not self.is_cloud_model(req):
                low = req.lower()
                # Known text-only custom/local models route automatically to vision_model
                if "minicpm5" in low or "gpt-oss" in low or "text-only" in low:
                    return settings.vision_model
            return req
        prof = (profile or "default").strip().lower()
        if has_images or prof == "vision":
            return settings.vision_model
        if prof == "fast":
            return settings.fast_model
        if prof in ("strict", "reasoning"):
            return settings.reasoning_model
        return settings.default_model

    async def stream_turn(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.6,
        max_tokens: Optional[int] = None,
        profile: str = "default",
        enable_thinking: Optional[bool] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        has_images = self.messages_have_images(messages)
        chosen = self.resolve_model(requested=model, profile=profile, has_images=has_images)
        if has_images and not self.is_cloud_model(chosen) and chosen != settings.vision_model:
            caps = await lemonade_client.get_model_capabilities(chosen)
            if caps.get("labels") and not caps.get("vision"):
                chosen = settings.vision_model
        if not self.is_cloud_model(chosen):
            async for ev in lemonade_client.chat_stream(
                messages=messages,
                model=chosen,
                tools=tools,
                temperature=temperature,
                max_tokens=max_tokens,
                enable_thinking=enable_thinking,
            ):
                yield ev
            return

        # Cloud path via LiteLLM
        kwargs: Dict[str, Any] = {
            "model": chosen,
            "messages": messages,
            "stream": True,
            "temperature": temperature,
        }
        if max_tokens:
            kwargs["max_tokens"] = max_tokens
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        accumulated_content: List[str] = []
        accumulated_reasoning: List[str] = []
        tool_calls_acc: Dict[int, Dict[str, Any]] = {}

        response = await litellm.acompletion(**kwargs)
        async for chunk in response:
            choices = getattr(chunk, "choices", None) or []
            if not choices:
                continue
            delta = choices[0].delta
            r_delta = getattr(delta, "reasoning_content", None)
            if r_delta:
                accumulated_reasoning.append(r_delta)
                yield {"type": "reasoning_delta", "content": r_delta}

            c_delta = getattr(delta, "content", None)
            if c_delta:
                accumulated_content.append(c_delta)
                yield {"type": "token_delta", "content": c_delta}

            for tc in getattr(delta, "tool_calls", None) or []:
                idx = int(getattr(tc, "index", 0))
                entry = tool_calls_acc.setdefault(
                    idx,
                    {"id": getattr(tc, "id", None) or f"call_{idx}", "type": "function", "function": {"name": "", "arguments": ""}},
                )
                if getattr(tc, "id", None):
                    entry["id"] = tc.id
                fn = getattr(tc, "function", None)
                if fn:
                    if getattr(fn, "name", None):
                        entry["function"]["name"] += fn.name
                    if getattr(fn, "arguments", None):
                        entry["function"]["arguments"] += fn.arguments

        ordered_tcs = [tool_calls_acc[k] for k in sorted(tool_calls_acc.keys())]
        yield {
            "type": "turn_complete",
            "content": "".join(accumulated_content),
            "reasoning": "".join(accumulated_reasoning),
            "tool_calls": ordered_tcs,
        }


model_router = ModelRouter()
