from __future__ import annotations

import aiohttp

from .logger import logger


class OllamaChat:
    def __init__(
        self,
        base_url: str,
        model: str,
        system_prompt: str,
        *,
        max_history=12,
        timeout_s=60.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.system_prompt = system_prompt
        self.max_history = max_history
        self.timeout_s = timeout_s
        self._history = []

    async def ask(self, user_text: str) -> str | None:
        text = (user_text or "").strip()
        if not text:
            return None

        messages = [
            {"role": "system", "content": self.system_prompt},
            *self._history,
            {"role": "user", "content": text},
        ]
        try:
            timeout = aiohttp.ClientTimeout(total=self.timeout_s)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": self.model,
                        "messages": messages,
                        "stream": False,
                    },
                ) as response:
                    if response.status >= 400:
                        logger.warning(f"Ollama HTTP {response.status}")
                        return None
                    data = await response.json()

            reply = (data.get("message") or {}).get("content") or ""
            reply = reply.strip()
            if not reply:
                return None

            self._history.append({"role": "user", "content": text})
            self._history.append({"role": "assistant", "content": reply})
            if len(self._history) > self.max_history:
                self._history = self._history[-self.max_history :]
            return reply
        except Exception as exc:
            logger.warning(f"Ollama request failed: {exc}")
            return None
