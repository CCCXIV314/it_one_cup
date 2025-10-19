# app/api/deps.py
from fastapi import Depends
from app.core.database import get_db
from sqlalchemy.ext.asyncio import AsyncSession

async def get_async_db() -> AsyncSession:
    async for s in get_db():
        yield s
