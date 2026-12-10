"""Загрузка конфигурации бота из переменных окружения (.env)."""

import os

from dotenv import load_dotenv

load_dotenv()

# --- Ключи (храним только в .env, никогда не публикуем в коде!) ---
VK_TOKEN: str = os.getenv("VK_TOKEN", "")  # токен сообщества ВКонтакте
PROXYAPI_KEY: str = os.getenv("PROXYAPI_KEY", "")  # API-ключ ProxyAPI

# --- Модель ---
# Модель выбирается под задачу: качество ответов, скорость, стоимость за токен.
# Пояснение выбора — в README.md («Пояснение к сдаче»).
MODEL: str = os.getenv("MODEL", "openai/gpt-4o-mini")

# --- Память ---
USERS_DIR: str = os.getenv("USERS_DIR", "users")  # папка с JSON-историями диалогов
MAX_HISTORY_MESSAGES: int = int(os.getenv("MAX_HISTORY_MESSAGES", "20"))  # лимит сообщений
HISTORY_TTL_HOURS: int = int(os.getenv("HISTORY_TTL_HOURS", "24"))  # лимит по времени

# --- Поведение модели ---
TEMPERATURE: float = float(os.getenv("TEMPERATURE", "0.7"))
MAX_TOKENS: int = int(os.getenv("MAX_TOKENS", "1000"))

PROXYAPI_BASE_URL: str = os.getenv("PROXYAPI_BASE_URL", "https://api.proxyapi.ru/openai/v1")

if not VK_TOKEN:
    raise RuntimeError("Не задан VK_TOKEN — создайте .env по образцу .env.example")
if not PROXYAPI_KEY:
    raise RuntimeError("Не задан PROXYAPI_KEY — создайте .env по образцу .env.example")
