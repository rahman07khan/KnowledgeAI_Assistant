from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from app.config import settings
class Base(DeclarativeBase): pass
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
AsyncSession = async_sessionmaker(engine, expire_on_commit=False)
SyncSession = sessionmaker(create_engine(settings.sync_database_url, pool_pre_ping=True))
async def db():
    async with AsyncSession() as session:
        yield session
