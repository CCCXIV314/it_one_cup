from datetime import datetime
import logging
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.fsm.storage.memory import MemoryStorage
from app.core.config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Инициализация бота
bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    """
    Обработчик команды /start
    """
    await message.answer(
        "👋 Привет! Я бот для уведомлений о подозрительных транзакциях.\n"
        "Я буду отправлять вам уведомления, когда система обнаружит подозрительную активность."
    )

async def send_alert_notification(chat_id: str, transaction_data: dict):
    """
    Отправляет уведомление о подозрительной транзакции
    """
    try:
        message = (
            f"🚨 *Обнаружена подозрительная транзакция!*\n\n"
            f"📝 *ID транзакции:* `{transaction_data.get('tx_id')}`\n"
            f"💰 *Сумма:* {transaction_data.get('amount')}\n"
            f"🏦 *Отправитель:* `{transaction_data.get('source')}`\n"
            f"👤 *Получатель:* `{transaction_data.get('destination')}`\n"
            f"⚠️ *Причина:* {transaction_data.get('alert_reason', 'Не указана')}"
        )
        
        await bot.send_message(
            chat_id=chat_id,
            text=message,
            parse_mode="Markdown"
        )
        logger.info(f"Alert notification sent to chat {chat_id}")
        return True
    except Exception as e:
        logger.error(f"Failed to send telegram notification: {str(e)}")
        return False

async def run_bot():
    """
    Запускает бота
    """
    try:
        logger.info("Starting telegram bot...")
        await dp.start_polling(bot)
    except Exception as e:
        logger.error(f"Failed to start telegram bot: {str(e)}")
        raise