import asyncio
import logging
import os
from datetime import datetime
from typing import Optional, List

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.crud.notification import create_notification
from app.schemas.notification import NotificationCreate
from app.utils.logger import logger

# Состояния для FSM
class Registration(StatesGroup):
    waiting_for_username = State()

class TelegramBot:
    def __init__(self, token: str):
        self.bot = Bot(token=token)
        self.storage = MemoryStorage()
        self.dp = Dispatcher(storage=self.storage)
        self.user_notification_messages = {}
        self._setup_handlers()
        
    def _setup_handlers(self):
        """Настройка обработчиков"""
        # Команды
        self.dp.message.register(self.cmd_start, Command("start"))
        self.dp.message.register(self.cmd_test_notification, Command("test_notification"))
        
        # Callback queries
        self.dp.callback_query.register(self.process_register, lambda c: c.data == "register")
        self.dp.callback_query.register(self.process_info, lambda c: c.data == "info")
        self.dp.callback_query.register(self.process_stats, lambda c: c.data == "stats")
        self.dp.callback_query.register(self.process_recent_notifications, lambda c: c.data == "recent_notifications")
        
        # FSM handlers
        self.dp.message.register(self.process_username, Registration.waiting_for_username)
        
        # Обработчик всех остальных сообщений
        self.dp.message.register(self.handle_text)

    def get_main_keyboard(self):
        """Главная клавиатура"""
        keyboard = [
            [InlineKeyboardButton(text="📝 Регистрация", callback_data="register")],
            [InlineKeyboardButton(text="ℹ️ Информация", callback_data="info")],
            [InlineKeyboardButton(text="� Статистика", callback_data="stats")],
            [InlineKeyboardButton(text="📨 Последние уведомления", callback_data="recent_notifications")]
        ]
        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    async def is_user_registered(self, user_id: int) -> bool:
        """Проверить регистрацию пользователя в нашей БД"""
        async with AsyncSessionLocal() as db:
            # Здесь можно добавить запрос к БД для проверки регистрации
            # Пока просто возвращаем True для всех пользователей
            return True

    async def register_user(self, user_id: int, username: str) -> bool:
        """Зарегистрировать пользователя"""
        try:
            async with AsyncSessionLocal() as db:
                # Здесь можно добавить логику сохранения пользователя в БД
                logger.info(f"User {user_id} ({username}) registered for notifications")
                return True
        except Exception as e:
            logger.error(f"Failed to register user {user_id}: {e}")
            return False

    async def log_message(self, user_id: int, message_text: str, message_type: str = 'notification'):
        """Логировать сообщение"""
        try:
            async with AsyncSessionLocal() as db:
                # Создаем уведомление в нашей системе
                notif = NotificationCreate(
                    tx_id=f"system_{datetime.now().timestamp()}",
                    channel="telegram",
                    target=str(user_id),
                    payload={"message": message_text, "type": message_type}
                )
                await create_notification(db, notif)
        except Exception as e:
            logger.error(f"Failed to log message for user {user_id}: {e}")

    async def cmd_start(self, message: types.Message):
        """Обработчик команды /start"""
        welcome_text = (
            "🤖 Добро пожаловать в бот системы fraud detection!\n\n"
            "Я буду отправлять вам уведомления о подозрительных транзакциях.\n"
            "Используйте кнопки ниже для взаимодействия:"
        )
        await message.answer(welcome_text, reply_markup=self.get_main_keyboard())

    async def cmd_test_notification(self, message: types.Message):
        """Тестовое уведомление"""
        user_id = message.from_user.id
        
        if not await self.is_user_registered(user_id):
            await message.answer(
                "❌ Вы не зарегистрированы! Нажмите кнопку 'Регистрация' для продолжения.",
                reply_markup=self.get_main_keyboard()
            )
            return

        test_message = """🚨 TEST FRAUD ALERT 🚨

🆔 Transaction: T123456
💰 Account: ACC123
💵 Amount: $5,000.00
⏰ Time: 2025-10-25 15:30:00
🚩 Level: HIGH

📋 Triggered Rules: amount_threshold, velocity_check
🤖 ML Probability: 95.5%

🔗 Details: http://localhost:8000/api/v1/transactions/T123456
"""
        
        await message.answer(test_message, reply_markup=self.get_main_keyboard())
        await self.log_message(user_id, test_message, 'test')

    async def process_register(self, callback: types.CallbackQuery, state: FSMContext):
        """Обработка регистрации"""
        user_id = callback.from_user.id

        if await self.is_user_registered(user_id):
            await callback.message.answer(
                "✅ Вы уже зарегистрированы в системе!",
                reply_markup=self.get_main_keyboard()
            )
            await callback.answer()
            return

        registration_msg = await callback.message.answer("Введите ваш логин для регистрации:")
        await state.set_state(Registration.waiting_for_username)
        await state.update_data(registration_msg_id=registration_msg.message_id)
        await callback.answer()

    async def process_info(self, callback: types.CallbackQuery):
        """Информация о боте"""
        info_text = (
            "🤖 Бот системы Fraud Detection\n\n"
            "Функции:\n"
            "• Получение уведомлений о подозрительных транзакциях\n"
            "• Просмотр статистики обнаружений\n"
            "• История уведомлений\n"
            "• Управление настройками оповещений\n\n"
            "Система работает в режиме 24/7 и анализирует транзакции в реальном времени."
        )
        await callback.message.answer(info_text, reply_markup=self.get_main_keyboard())
        await callback.answer()

    async def process_stats(self, callback: types.CallbackQuery):
        """Статистика пользователя"""
        user_id = callback.from_user.id

        if not await self.is_user_registered(user_id):
            await callback.message.answer("❌ Вы не зарегистрированы!", reply_markup=self.get_main_keyboard())
            await callback.answer()
            return

        # Здесь можно добавить запрос реальной статистики из БД
        stats_text = f"""� Статистика уведомлений:

• Ваш ID: {user_id}
• Получено уведомлений: 0
• Зарегистрирован: Да
• Последнее уведомление: -

🔔 Статус подписки: Активна
"""
        await callback.message.answer(stats_text, reply_markup=self.get_main_keyboard())
        await callback.answer()

    async def process_recent_notifications(self, callback: types.CallbackQuery):
        """Последние уведомления"""
        user_id = callback.from_user.id

        if not await self.is_user_registered(user_id):
            await callback.message.answer("❌ Вы не зарегистрированы!", reply_markup=self.get_main_keyboard())
            await callback.answer()
            return

        # Здесь можно добавить запрос последних уведомлений из БД
        await callback.message.answer("📭 У вас пока нет уведомлений", reply_markup=self.get_main_keyboard())
        await callback.answer()

    async def process_username(self, message: types.Message, state: FSMContext):
        """Обработка ввода имени пользователя"""
        username = message.text.strip()
        user_id = message.from_user.id

        if not username:
            await message.answer("❌ Логин не может быть пустым. Попробуйте снова:")
            return

        if await self.register_user(user_id, username):
            await message.answer(
                f"✅ Регистрация завершена!\n"
                f"Ваш логин: {username}\n\n"
                f"Теперь вы будете получать уведомления от системы fraud detection.",
                reply_markup=self.get_main_keyboard()
            )
        else:
            await message.answer(
                "❌ Ошибка регистрации. Попробуйте позже.",
                reply_markup=self.get_main_keyboard()
            )

        await state.clear()

    async def handle_text(self, message: types.Message):
        """Обработчик текстовых сообщений"""
        user_id = message.from_user.id

        if not await self.is_user_registered(user_id):
            await message.answer(
                "❌ Вы не зарегистрированы! Нажмите кнопку 'Регистрация' для продолжения.",
                reply_markup=self.get_main_keyboard()
            )
            return

        await message.answer(
            "Выберите действие из меню:",
            reply_markup=self.get_main_keyboard()
        )

    async def send_fraud_alert(self, chat_id: str, alert_message: str) -> bool:
        """Отправить алерт о мошенничестве"""
        try:
            await self.bot.send_message(
                chat_id=chat_id,
                text=alert_message,
                parse_mode="HTML"
            )
            logger.info(f"Fraud alert sent to {chat_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to send fraud alert to {chat_id}: {e}")
            return False

    async def start_polling(self):
        """Запустить бота"""
        await self.bot.delete_webhook(drop_pending_updates=True)
        logger.info("Telegram bot started polling")
        await self.dp.start_polling(self.bot)

    async def stop(self):
        """Остановить бота"""
        await self.bot.session.close()
        logger.info("Telegram bot stopped")

# Глобальный экземпляр бота
telegram_bot: Optional[TelegramBot] = None
telegram_bot_failed: bool = False

async def get_bot() -> Optional[TelegramBot]:
    """Получить экземпляр бота"""
    global telegram_bot, telegram_bot_failed
    if telegram_bot_failed:
        return None
    if not telegram_bot and settings.TELEGRAM_BOT_TOKEN:
        telegram_bot = TelegramBot(settings.TELEGRAM_BOT_TOKEN)
    return telegram_bot

async def start_telegram_bot():
    """Запустить Telegram бота"""
    global telegram_bot_failed
    
    if telegram_bot_failed:
        return  # Уже пытались, не работает
    
    # Проверяем, не запущен ли уже другой экземпляр
    lock_file = "/tmp/telegram_bot.lock"
    if os.path.exists(lock_file):
        logger.info("Telegram bot already running in another process")
        return
    
    try:
        # Создаем lock файл
        with open(lock_file, "w") as f:
            f.write(str(os.getpid()))
        
        if not settings.TELEGRAM_BOT_TOKEN:
            logger.warning("TELEGRAM_BOT_TOKEN not configured, bot disabled")
            return
            
        bot = await get_bot()
        if bot:
            try:
                await bot.start_polling()
            except Exception as e:
                # Логируем ошибку только один раз, чтобы не засорять логи
                if "Cannot connect to host api.telegram.org" in str(e) or "Temporary failure in name resolution" in str(e):
                    logger.warning("Telegram bot disabled due to network connectivity issues (DNS/firewall)")
                elif "Conflict: terminated by other getUpdates request" in str(e):
                    logger.warning("Telegram bot conflict - another instance is running")
                else:
                    logger.error(f"Telegram bot failed: {e}")
                # Отключаем бота глобально при сетевых проблемах
                telegram_bot_failed = True
                telegram_bot = None
    finally:
        # Удаляем lock файл
        if os.path.exists(lock_file):
            os.remove(lock_file)

async def send_telegram_alert(chat_id: str, message: str) -> bool:
    """Отправить уведомление через Telegram"""
    bot = await get_bot()
    if bot:
        return await bot.send_fraud_alert(chat_id, message)
    return False