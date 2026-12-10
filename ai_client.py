"""Клиент LLM через ProxyAPI (OpenAI-совместимый API).

ProxyAPI — это прокси-сервер ко множеству моделей: программа общается
по знакомому OpenAI-формату (chat/completions), а ProxyAPI маршрутизирует
запрос к выбранной модели и списывает стоимость с баланса ключа.
"""

import logging

from openai import AsyncOpenAI

import config

logger = logging.getLogger("vk-bot.ai")


class AIClient:
    """Асинхронная обёртка над OpenAI SDK с перенаправлением на ProxyAPI."""

    def __init__(self) -> None:
        self._client = AsyncOpenAI(api_key=config.PROXYAPI_KEY, base_url=config.PROXYAPI_BASE_URL)
        self.model = config.MODEL

    async def reply(self, messages: list[dict]) -> tuple[str, int]:
        """Отправляет контекст диалога модели.

        Возвращает (текст ответа, потраченные токены).
        Сообщения передаются с ролями: system (личность бота),
        user (запросы) и assistant (прошлые ответы) — так диалог остаётся связным.
        """
        response = await self._client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=config.TEMPERATURE,
            max_tokens=config.MAX_TOKENS,
        )
        text = response.choices[0].message.content or ""
        tokens = response.usage.total_tokens if response.usage else 0
        logger.info("Запрос к %s: %s токенов", self.model, tokens)
        return text, tokens
