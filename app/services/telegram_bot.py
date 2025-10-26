import asyncio
import logging
import os
from datetime import datetime
from typing import Optional, List

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.fsm.storage.memory import MemoryStorage

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.crud.notification import create_notification
from app.crud.telegram_user import (
    get_user_by_telegram_id, 
    get_all_active_users, 
    create_user, 
    update_user_activity
)
from app.schemas.notification import NotificationCreate
from app.schemas.telegram_user import TelegramUserCreate
from app.utils.logger import logger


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
        self.dp.callback_query.register(self.process_info, lambda c: c.data == "info")
        self.dp.callback_query.register(self.process_stats, lambda c: c.data == "stats")
        self.dp.callback_query.register(self.process_recent_notifications, lambda c: c.data == "recent_notifications")
        self.dp.callback_query.register(self.process_unsubscribe, lambda c: c.data == "unsubscribe")
        
        # Обработчик всех остальных сообщений
        self.dp.message.register(self.handle_text)

    def get_main_keyboard(self):
        """Главная клавиатура"""
        keyboard = [
            [InlineKeyboardButton(text="ℹ Информация", callback_data="info")],
            [InlineKeyboardButton(text=" Статистика", callback_data="stats")],
            [InlineKeyboardButton(text=" Последние уведомления", callback_data="recent_notifications")],
            [InlineKeyboardButton(text=" Отписаться", callback_data="unsubscribe")]
        ]
        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    async def is_user_registered(self, user_id: int) -> bool:
        """Проверить регистрацию пользователя в нашей БД"""
        async with AsyncSessionLocal() as db:
            user = await get_user_by_telegram_id(db, str(user_id))
            return user is not None and user.is_active

    async def register_user(self, user_id: int, username: str, first_name: str = None, last_name: str = None) -> bool:
        """Зарегистрировать пользователя"""
        try:
            async with AsyncSessionLocal() as db:
                # Проверяем, есть ли уже такой пользователь
                existing_user = await get_user_by_telegram_id(db, str(user_id))
                if existing_user:
                    # Обновляем данные существующего пользователя
                    existing_user.username = username
                    existing_user.first_name = first_name
                    existing_user.last_name = last_name
                    existing_user.is_active = True
                    await db.commit()
                    logger.info(f"User {user_id} ({username}) updated in database")
                    return False  # Уже существовал
                else:
                    # Создаем нового пользователя
                    user_create = TelegramUserCreate(
                        telegram_id=str(user_id),
                        username=username,
                        first_name=first_name,
                        last_name=last_name,
                        is_active=True
                    )
                    await create_user(db, user_create)
                    logger.info(f"User {user_id} ({username}) registered for notifications")
                    return True  # Новый пользователь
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
        """Обработчик команды /start - автоматическая регистрация"""
        user_id = message.from_user.id
        username = message.from_user.username or f"user_{user_id}"
        first_name = message.from_user.first_name
        last_name = message.from_user.last_name
        
        # Автоматически регистрируем пользователя
        is_new_user = await self.register_user(user_id, username, first_name, last_name)
        
        if is_new_user:
            welcome_text = (
                f" Добро пожаловать, {first_name or username}!\n\n"
                " Вы успешно зарегистрированы в системе fraud detection!\n\n"
                " Теперь вы будете автоматически получать уведомления о подозрительных транзакциях.\n\n"
                "Используйте кнопки ниже для управления:"
            )
        else:
            welcome_text = (
                f" Добро пожаловать обратно, {first_name or username}!\n\n"
                " Ваш аккаунт уже активен в системе fraud detection!\n\n"
                " Вы получаете уведомления о подозрительных транзакциях.\n\n"
                "Используйте кнопки ниже для управления:"
            )
        
        await message.answer(welcome_text, reply_markup=self.get_main_keyboard())

    async def cmd_test_notification(self, message: types.Message):
        """Тестовое уведомление"""
        user_id = message.from_user.id
        
        if not await self.is_user_registered(user_id):
            await message.answer(
                " Вы не зарегистрированы! Отправьте команду /start для регистрации.",
                reply_markup=self.get_main_keyboard()
            )
            return

        test_message = """ TEST FRAUD ALERT 

 Transaction: T123456
 Account: ACC123
 Amount: $5,000.00
 Time: 2025-10-26 15:30:00
 Level: HIGH

 Triggered Rules: amount_threshold, velocity_check
 ML Probability: 95.5%

 Details: http://localhost:8000/api/v1/transactions/T123456
"""
        
        await message.answer(test_message, reply_markup=self.get_main_keyboard())
        await self.log_message(user_id, test_message, 'test')

    async def process_unsubscribe(self, callback: types.CallbackQuery):
        """Обработка отписки от уведомлений"""
        user_id = callback.from_user.id
        
        try:
            async with AsyncSessionLocal() as db:
                from app.crud.telegram_user import deactivate_user
                success = await deactivate_user(db, str(user_id))
                
                if success:
                    await callback.message.answer(
                        " Вы успешно отписались от уведомлений.\n\n"
                        "Чтобы снова получать уведомления, отправьте команду /start"
                    )
                else:
                    await callback.message.answer(
                        " Ошибка при отписке. Попробуйте позже.",
                        reply_markup=self.get_main_keyboard()
                    )
        except Exception as e:
            logger.error(f"Failed to unsubscribe user {user_id}: {e}")
            await callback.message.answer(
                " Ошибка при отписке. Попробуйте позже.",
                reply_markup=self.get_main_keyboard()
            )
        
        await callback.answer()

    async def process_info(self, callback: types.CallbackQuery):
        """Информация о боте"""
        info_text = (
            " Бот системы Fraud Detection\n\n"
            "Функции:\n"
            " Получение уведомлений о подозрительных транзакциях\n"
            " Просмотр статистики обнаружений\n"
            " История уведомлений\n"
            " Управление настройками оповещений\n\n"
            "Система работает в режиме 24/7 и анализирует транзакции в реальном времени."
        )
        await callback.message.answer(info_text, reply_markup=self.get_main_keyboard())
        await callback.answer()

    async def process_stats(self, callback: types.CallbackQuery):
        """Статистика пользователя"""
        user_id = callback.from_user.id

        if not await self.is_user_registered(user_id):
            await callback.message.answer(" Вы не зарегистрированы!", reply_markup=self.get_main_keyboard())
            await callback.answer()
            return

        # Здесь можно добавить запрос реальной статистики из БД
        stats_text = f""" Статистика уведомлений:

 Ваш ID: {user_id}
 Получено уведомлений: 0
 Зарегистрирован: Да
 Последнее уведомление: -

 Статус подписки: Активна
"""
        await callback.message.answer(stats_text, reply_markup=self.get_main_keyboard())
        await callback.answer()

    async def process_recent_notifications(self, callback: types.CallbackQuery):
        """Последние уведомления"""
        user_id = callback.from_user.id

        if not await self.is_user_registered(user_id):
            await callback.message.answer(" Вы не зарегистрированы!", reply_markup=self.get_main_keyboard())
            await callback.answer()
            return

        # Здесь можно добавить запрос последних уведомлений из БД
        await callback.message.answer(" У вас пока нет уведомлений", reply_markup=self.get_main_keyboard())
        await callback.answer()

    async def handle_text(self, message: types.Message):
        """Обработчик текстовых сообщений"""
        user_id = message.from_user.id

        if not await self.is_user_registered(user_id):
            await message.answer(
                " Вы не зарегистрированы! Отправьте команду /start для автоматической регистрации.",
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

    async def broadcast_fraud_alert(self, alert_message: str) -> dict:
        """Отправить алерт всем зарегистрированным пользователям"""
        results = {"sent": 0, "failed": 0, "errors": []}
        
        try:
            async with AsyncSessionLocal() as db:
                active_users = await get_all_active_users(db)
                
                for user in active_users:
                    try:
                        success = await self.send_fraud_alert(user.telegram_id, alert_message)
                        if success:
                            results["sent"] += 1
                            # Обновляем время последней активности
                            await update_user_activity(db, user.telegram_id)
                        else:
                            results["failed"] += 1
                    except Exception as e:
                        results["failed"] += 1
                        results["errors"].append(f"User {user.telegram_id}: {str(e)}")
                        logger.error(f"Failed to send alert to user {user.telegram_id}: {e}")
                
                logger.info(f"Broadcast complete: {results['sent']} sent, {results['failed']} failed")
                return results
                
        except Exception as e:
            logger.error(f"Failed to broadcast fraud alert: {e}")
            results["errors"].append(f"Database error: {str(e)}")
            return results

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
        
        # Проверяем доступность DNS и сети перед запуском бота
        try:
            import socket
            import ssl
            
            # Тест DNS резолвинга
            try:
                socket.gethostbyname('api.telegram.org')
                logger.info("DNS resolution for api.telegram.org: OK")
            except socket.gaierror as e:
                logger.error(f"DNS resolution failed for api.telegram.org: {e}")
                telegram_bot_failed = True
                return
            
            # Тест TCP соединения
            try:
                sock = socket.create_connection(('api.telegram.org', 443), timeout=10)
                sock.close()
                logger.info("TCP connection to api.telegram.org:443: OK")
            except Exception as e:
                logger.error(f"TCP connection failed to api.telegram.org:443: {e}")
                telegram_bot_failed = True
                return
                
        except ImportError:
            logger.warning("Socket module not available for network tests")
            
        bot = await get_bot()
        if bot:
            try:
                logger.info("Starting Telegram bot polling...")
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
    """Отправить уведомление через Telegram конкретному пользователю"""
    bot = await get_bot()
    if bot:
        return await bot.send_fraud_alert(chat_id, message)
    return False


async def broadcast_telegram_alert(message: str) -> dict:
    """Отправить уведомление всем зарегистрированным пользователям"""
    bot = await get_bot()
    if bot:
        return await bot.broadcast_fraud_alert(message)
    return {"sent": 0, "failed": 0, "errors": ["Telegram bot not available"]}
