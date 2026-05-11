"""
bot.py — Secure Notes Telegram bot
Opens the Secure Notes Mini App. All encryption happens in the TWA.
"""

import asyncio
import logging
import os

from dotenv import load_dotenv
load_dotenv()

from aiogram import Bot, Dispatcher, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

BOT_TOKEN  = os.environ["BOT_TOKEN"]
WEBAPP_URL = os.environ["WEBAPP_URL"]  # e.g. https://your-domain.com/note/

logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")

router = Router()

def _keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="🔒 Create Secure Note",
            web_app=WebAppInfo(url=WEBAPP_URL)
        )
    ]])

@router.message(CommandStart())
async def cmd_start(msg: Message) -> None:
    await msg.answer(
        "🔒 <b>Secure Notes</b>\n\n"
        "Send an encrypted note that self-destructs after one view.\n\n"
        "Encrypted on your device before it leaves. "
        "Even we can't read it. One view — then it's gone forever.",
        reply_markup=_keyboard()
    )

@router.message(Command("note"))
async def cmd_note(msg: Message) -> None:
    await msg.answer("Tap below to create your note:", reply_markup=_keyboard())

async def main() -> None:
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp  = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
