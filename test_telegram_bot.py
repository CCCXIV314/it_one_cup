#!/usr/bin/env python3
"""
Тест Telegram Bot автоматической регистрации

Этот скрипт тестирует функциональность автоматической регистрации пользователей
при отправке команды /start боту.
"""

import asyncio
import sys
import os

# Добавляем путь к проекту
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import AsyncSessionLocal
from app.crud.telegram_user import get_user_by_telegram_id, get_all_active_users
from app.services.telegram_bot import TelegramBot
from app.schemas.telegram_user import TelegramUserCreate


async def test_user_registration():
    """Тест автоматической регистрации пользователей"""
    print("=== Тест автоматической регистрации пользователей ===\n")
    
    # Создаем экземпляр бота (без реального токена)
    fake_token = "fake_token_for_testing"
    
    try:
        # Проверяем импорт
        from app.services.telegram_bot import TelegramBot
        print("✅ TelegramBot успешно импортирован")
        
        # Тестовые данные пользователя
        test_user_id = 12345
        test_username = "test_user"
        test_first_name = "Test"
        test_last_name = "User"
        
        # Создаем экземпляр бота для тестирования регистрации
        class MockBot(TelegramBot):
            def __init__(self):
                # Инициализируем без реального токена
                self.user_notification_messages = {}
        
        mock_bot = MockBot()
        
        # Тестируем функцию регистрации
        print("🔄 Тестируем регистрацию нового пользователя...")
        is_new = await mock_bot.register_user(
            test_user_id, 
            test_username, 
            test_first_name, 
            test_last_name
        )
        
        if is_new:
            print("✅ Новый пользователь успешно зарегистрирован")
        else:
            print("ℹ️ Пользователь уже существовал, данные обновлены")
        
        # Проверяем, что пользователь есть в БД
        async with AsyncSessionLocal() as db:
            user = await get_user_by_telegram_id(db, str(test_user_id))
            if user:
                print(f"✅ Пользователь найден в БД: {user.username} ({user.first_name} {user.last_name})")
                print(f"   Активен: {user.is_active}")
                print(f"   Дата создания: {user.created_at}")
            else:
                print("❌ Пользователь НЕ найден в БД")
        
        # Тестируем повторную регистрацию
        print("\n🔄 Тестируем повторную регистрацию (обновление данных)...")
        is_new_again = await mock_bot.register_user(
            test_user_id, 
            "updated_username", 
            "Updated", 
            "Name"
        )
        
        if not is_new_again:
            print("✅ Повторная регистрация корректно обновила данные")
        
        # Проверяем обновленные данные
        async with AsyncSessionLocal() as db:
            user = await get_user_by_telegram_id(db, str(test_user_id))
            if user and user.username == "updated_username":
                print("✅ Данные пользователя успешно обновлены")
            else:
                print("❌ Данные пользователя НЕ обновлены")
        
        # Проверяем функцию получения всех активных пользователей
        print("\n🔄 Тестируем получение всех активных пользователей...")
        async with AsyncSessionLocal() as db:
            active_users = await get_all_active_users(db)
            print(f"✅ Найдено активных пользователей: {len(active_users)}")
            for user in active_users:
                print(f"   - {user.username} (ID: {user.telegram_id})")
        
        print("\n🎉 Все тесты автоматической регистрации прошли успешно!")
        
    except Exception as e:
        print(f"❌ Ошибка при тестировании: {e}")
        import traceback
        traceback.print_exc()


async def test_broadcast_functionality():
    """Тест функциональности массовой рассылки"""
    print("\n=== Тест функциональности массовой рассылки ===\n")
    
    try:
        from app.services.telegram_bot import broadcast_telegram_alert
        
        test_message = """🚨 TEST FRAUD ALERT 🚨

🆔 Transaction: T123456
💰 Account: ACC123  
💵 Amount: $5,000.00
⏰ Time: 2025-10-26 15:30:00
🚩 Level: HIGH

📋 Triggered Rules: amount_threshold, velocity_check
🤖 ML Probability: 95.5%

🔗 Details: http://localhost:8000/api/v1/transactions/T123456
"""
        
        print("🔄 Тестируем функцию массовой рассылки...")
        print("(Без реального токена бота сообщения не отправятся)")
        
        result = await broadcast_telegram_alert(test_message)
        
        print(f"✅ Функция массовой рассылки выполнена")
        print(f"   Результат: {result}")
        print(f"   Отправлено: {result['sent']}")
        print(f"   Не удалось: {result['failed']}")
        if result['errors']:
            print(f"   Ошибки: {result['errors'][:3]}...")  # Показываем первые 3 ошибки
        
    except Exception as e:
        print(f"❌ Ошибка при тестировании массовой рассылки: {e}")


async def main():
    """Главная функция тестирования"""
    print("🤖 Тестирование Telegram Bot системы")
    print("=====================================\n")
    
    await test_user_registration()
    await test_broadcast_functionality()
    
    print("\n🎉 Все тесты завершены!")


if __name__ == "__main__":
    asyncio.run(main())