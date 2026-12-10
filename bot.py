"""AI-бот ВКонтакте: VKBottle (Long Poll API) + LLM через ProxyAPI.

Архитектура (по конспекту урока):
• Интерфейс общения — ВКонтакте (кнопки, текстовое поле);
• Серверная логика — этот скрипт на Python (фреймворк VKBottle);
• LLM API — ProxyAPI (OpenAI-совместимый интерфейс);
• Система памяти — история диалогов в users/*.json (краткосрочная)
  и профиль пользователя (долгосрочная).

Запуск: python bot.py (предварительно заполнив .env)
"""

import json
import logging

from vkbottle import Bot
from vkbottle.bot import Message

import config
import keyboards
import memory
import modes
from ai_client import AIClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("vk-bot")

bot = Bot(token=config.VK_TOKEN)
ai = AIClient()

BUTTON_TO_MODE = {mode["button"]: key for key, mode in modes.MODES.items()}


# ------------------------------- Состояние -------------------------------

def get_mode(peer_id: int) -> str | None:
    return memory.load_profile(peer_id).get("mode")


def set_mode(peer_id: int, mode_key: str | None) -> None:
    profile = memory.load_profile(peer_id)
    if mode_key is None:
        profile.pop("mode", None)
    else:
        profile["mode"] = mode_key
    memory.save_profile(peer_id, profile)


def build_context(peer_id: int, user_text: str) -> list[dict]:
    """Собирает контекст для модели: system (личность режима + факты
    о пользователе) + история (user/assistant) + текущее сообщение."""
    mode = modes.MODES[get_mode(peer_id)]
    system = mode["system"] + memory.profile_prompt_line(peer_id)
    messages = [{"role": "system", "content": system}]
    for m in memory.load_history(peer_id):
        messages.append({"role": m["role"], "content": m["content"]})
    messages.append({"role": "user", "content": user_text})
    return messages


async def show_menu(message: Message) -> None:
    await message.answer(
        modes.HELP_TEXT,
        keyboard=keyboards.main_menu(),
    )


# ------------------------------ Обработчики ------------------------------

@bot.on.private_message(text=["/start", "Начать", "start"])
async def start_handler(message: Message) -> None:
    set_mode(message.peer_id, None)
    memory.reset_history(message.peer_id)
    await show_menu(message)


@bot.on.private_message(text=["/mode", "/menu"])
async def menu_handler(message: Message) -> None:
    set_mode(message.peer_id, None)
    await show_menu(message)


@bot.on.private_message(text="/new")
async def new_dialog_handler(message: Message) -> None:
    """Сброс контекста: история очищается, режим сохраняется."""
    memory.reset_history(message.peer_id)
    mode_key = get_mode(message.peer_id)
    if mode_key:
        await message.answer(f"Начинаем диалог заново в режиме «{modes.MODES[mode_key]['title']}». "
                             f"Долгосрочные факты о тебе сохранены.")
    else:
        await show_menu(message)


@bot.on.private_message(text="/stop")
async def stop_handler(message: Message) -> None:
    set_mode(message.peer_id, None)
    memory.reset_history(message.peer_id)
    await message.answer("Вышли в главное меню. Контекст диалога очищен.")
    await show_menu(message)


@bot.on.private_message(text="/stats")
async def stats_handler(message: Message) -> None:
    tokens = memory.get_token_usage(message.peer_id)
    await message.answer(f"За нашу переписку потрачено примерно {tokens} токенов.")


@bot.on.private_message()
async def all_messages_handler(message: Message) -> None:
    text = message.text or ""

    # --- Пустое сообщение: стикер, фото, голосовое без текста ---
    if not text.strip():
        if message.attachments:
            await message.answer(
                "Я пока умею работать только с текстом 🤖 "
                "Напиши сообщение текстом — продолжим!"
            )
        else:
            logger.info("Пустое сообщение от peer_id=%s — игнорируем", message.peer_id)
        return

    # --- Команда записи долгосрочного факта: /fact ключ=значение ---
    fact = memory.parse_fact_command(text)
    if fact:
        memory.save_fact(message.peer_id, fact[0], fact[1])
        await message.answer(f"Запомнил: {fact[0]} = {fact[1]} ✔ "
                             f"(буду учитывать в наших диалогах)")
        return

    # --- Голосование кнопками (фича из варианта 2) ---
    payload = _parse_payload(message.payload)
    if payload.get("vote") in {"up", "down", "redo"}:
        await _handle_vote(message, payload["vote"])
        return

    # --- Выбор режима по кнопке главного меню ---
    mode_key = BUTTON_TO_MODE.get(text)
    if mode_key:
        set_mode(message.peer_id, mode_key)
        memory.reset_history(message.peer_id)
        title = modes.MODES[mode_key]["title"]
        hint = "\n\nХочешь, чтобы я что-то запомнил о тебе надолго? " \
               "Напиши: /fact имя=Максим" if mode_key == "post_helper" else ""
        await message.answer(f"Режим «{title}» включён. Пиши сообщение — продолжим диалог.{hint}")
        return

    # --- Обычное сообщение в рамках режима ---
    if not get_mode(message.peer_id):
        await message.answer("Сначала выбери режим общения кнопкой ниже 👇")
        await show_menu(message)
        return

    await _answer_in_mode(message, text)


async def _answer_in_mode(message: Message, user_text: str) -> None:
    """Основной сценарий: контекст → LLM → ответ + кнопки голосования."""
    peer_id = message.peer_id
    try:
        context = build_context(peer_id, user_text)
        answer, tokens = await ai.reply(context)
    except Exception as exc:  # сетевые ошибки / лимиты ProxyAPI
        logger.exception("Ошибка запроса к LLM (peer_id=%s)", peer_id)
        await message.answer(f"Не смог получить ответ от модели 😔 ({exc}). Попробуй ещё раз.")
        return

    memory.add_message(peer_id, "user", user_text)
    memory.add_message(peer_id, "assistant", answer)
    memory.add_token_usage(peer_id, tokens)
    await message.answer(answer, keyboard=keyboards.vote_keyboard())


async def _handle_vote(message: Message, vote: str) -> None:
    """Голоса через кнопки ВК сохраняются в истории, бот их учитывает."""
    if not get_mode(message.peer_id):
        await message.answer("Голосовать можно внутри режима общения.")
        return
    if vote == "up":
        await message.answer("Спасибо! Рад, что ответ пригодился 👍")
    elif vote == "down":
        await message.answer("Понял, извини 👎 Напиши, что именно не так — попробую иначе.")
    else:  # redo — просим модель переформулировать последний ответ
        await _answer_in_mode(message, "Переформулируй свой предыдущий ответ подробнее и иначе.")


def _parse_payload(payload: str | dict | None) -> dict:
    if not payload:
        return {}
    if isinstance(payload, str):
        try:
            return json.loads(payload)
        except json.JSONDecodeError:
            return {}
    if isinstance(payload, dict):
        return payload
    return {}


if __name__ == "__main__":
    logger.info("Бот запущен. Модель: %s (ProxyAPI). Память: %s/", ai.model, config.USERS_DIR)
    bot.run_forever()
