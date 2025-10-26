from sqlalchemy.orm import Session
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List, Optional
from ..models.telegram_user import TelegramUser
from ..schemas.telegram_user import TelegramUserCreate, TelegramUserUpdate

async def get_user_by_telegram_id(db: AsyncSession, telegram_id: str) -> Optional[TelegramUser]:
    """Получить пользователя по Telegram ID"""
    result = await db.execute(select(TelegramUser).where(TelegramUser.telegram_id == telegram_id))
    return result.scalar_one_or_none()

async def get_all_active_users(db: AsyncSession) -> List[TelegramUser]:
    """Получить всех активных пользователей"""
    result = await db.execute(select(TelegramUser).where(TelegramUser.is_active == True))
    return result.scalars().all()

async def create_user(db: AsyncSession, user: TelegramUserCreate) -> TelegramUser:
    """Создать нового пользователя"""
    db_user = TelegramUser(
        telegram_id=user.telegram_id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
        is_active=user.is_active
    )
    db.add(db_user)
    await db.commit()
    await db.refresh(db_user)
    return db_user

async def update_user_activity(db: AsyncSession, telegram_id: str) -> Optional[TelegramUser]:
    """Обновить время последней активности пользователя"""
    user = await get_user_by_telegram_id(db, telegram_id)
    if user:
        from sqlalchemy import func
        user.last_seen_at = func.now()
        await db.commit()
        await db.refresh(user)
    return user

async def deactivate_user(db: AsyncSession, telegram_id: str) -> bool:
    """Деактивировать пользователя"""
    user = await get_user_by_telegram_id(db, telegram_id)
    if user:
        user.is_active = False
        await db.commit()
        return True
    return False

async def activate_user(db: AsyncSession, telegram_id: str) -> bool:
    """Активировать пользователя"""
    user = await get_user_by_telegram_id(db, telegram_id)
    if user:
        user.is_active = True
        await db.commit()
        return True
    return False