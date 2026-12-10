"""Клавиатуры ВКонтакте: главное меню и голосование (фича из варианта 2)."""

from vkbottle import Keyboard, KeyboardButtonColor, Text

import modes


def main_menu() -> str:
    """Главное меню: кнопки со всеми режимами общения."""
    kb = Keyboard(one_time=True)
    for i, mode in enumerate(modes.MODES.values()):
        kb.add(Text(mode["button"]), color=KeyboardButtonColor.PRIMARY)
        if i < len(modes.MODES) - 1:
            kb.row()
    return kb.get_json()


def vote_keyboard() -> str:
    """Кнопки оценки ответа — голосование прямо в диалоге (вариант 2):
    оценки и голоса пишутся в историю и учитываются ботом."""
    kb = Keyboard(inline=True)
    kb.add(Text("👍 Полезно", payload={"vote": "up"}), color=KeyboardButtonColor.POSITIVE)
    kb.add(Text("👎 Не то", payload={"vote": "down"}), color=KeyboardButtonColor.NEGATIVE)
    kb.row()
    kb.add(Text("✏️ Уточнить ответ", payload={"vote": "redo"}), color=KeyboardButtonColor.SECONDARY)
    return kb.get_json()
