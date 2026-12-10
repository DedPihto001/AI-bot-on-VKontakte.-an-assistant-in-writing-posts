"""Система памяти бота.

Краткосрочная память — история диалога (роли system/user/assistant)
в users/<peer_id>.json. История ограничена и по количеству сообщений,
и по времени жизни (TTL), чтобы не переполнять контекстное окно модели.

Долгосрочная память — файл users/<peer_id>_profile.json: факты о
пользователе (имя, интересы, предпочтения), которые переживают сброс
диалога и добавляются в system-промпт как контекст.
"""

import json
import os
import time
from pathlib import Path

import config

Path(config.USERS_DIR).mkdir(parents=True, exist_ok=True)


def _history_path(peer_id: int) -> Path:
    return Path(config.USERS_DIR) / f"{peer_id}.json"


def _profile_path(peer_id: int) -> Path:
    return Path(config.USERS_DIR) / f"{peer_id}_profile.json"


def _load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return default


def _save_json(path: Path, data) -> None:
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)  # атомарная запись, чтобы не бояться падений


# ------------------------- Краткосрочная память -------------------------

def load_history(peer_id: int) -> list[dict]:
    """Возвращает историю с уже применёнными ограничениями по времени и объёму."""
    data = _load_json(_history_path(peer_id), {"messages": []})
    messages = data.get("messages", [])
    messages = _trim_by_ttl(messages)
    return messages[-config.MAX_HISTORY_MESSAGES:]


def add_message(peer_id: int, role: str, content: str) -> None:
    data = _load_json(_history_path(peer_id), {"messages": []})
    data["messages"].append({"role": role, "content": content, "ts": time.time()})
    _save_json(_history_path(peer_id), data)


def reset_history(peer_id: int) -> None:
    _save_json(_history_path(peer_id), {"messages": []})


def _trim_by_ttl(messages: list[dict]) -> list[dict]:
    """Ограничение истории по времени (фича из варианта 2): сообщения
    старше HISTORY_TTL_HOURS часов выбрасываются из контекста."""
    cutoff = time.time() - config.HISTORY_TTL_HOURS * 3600
    return [m for m in messages if m.get("ts", time.time()) >= cutoff]


# --------------------------- Долгосрочная память ---------------------------

def load_profile(peer_id: int) -> dict:
    return _load_json(_profile_path(peer_id), {"facts": {}, "tokens_total": 0})


def save_profile(peer_id: int, profile: dict) -> None:
    _save_json(_profile_path(peer_id), profile)


def add_token_usage(peer_id: int, tokens: int) -> None:
    profile = load_profile(peer_id)
    profile["tokens_total"] = profile.get("tokens_total", 0) + tokens
    save_profile(peer_id, profile)


def get_token_usage(peer_id: int) -> int:
    return load_profile(peer_id).get("tokens_total", 0)


def profile_prompt_line(peer_id: int) -> str:
    """Строка с долгосрочными фактами для подмешивания в system-промпт."""
    facts = load_profile(peer_id).get("facts", {})
    if not facts:
        return ""
    lines = "; ".join(f"{k}: {v}" for k, v in facts.items())
    return f"\nИзвестные факты о собеседнике: {lines}."


def save_fact(peer_id: int, key: str, value: str) -> None:
    """Сохраняет долгосрочный факт о пользователе (например, имя)."""
    profile = load_profile(peer_id)
    profile.setdefault("facts", {})[key] = value
    save_profile(peer_id, profile)


def parse_fact_command(text: str) -> tuple[str, str] | None:
    """Разбирает команду '/fact ключ=значение' для записи факта о себе."""
    if not text.startswith("/fact"):
        return None
    body = text[len("/fact"):].strip()
    if "=" not in body:
        return None
    key, value = body.split("=", 1)
    return key.strip(), value.strip()
