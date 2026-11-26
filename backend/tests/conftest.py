import os

os.environ["APP_ENV"] = "test"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["EMBEDDING_PROVIDER"] = "mock"
os.environ["RERANKER_PROVIDER"] = "mock"

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.db import get_db
from app.main import app
from app.models import Base


@pytest.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    import app.core.db as core_db

    async def _override_get_db():
        async with factory() as session:
            yield session

    orig_factory = core_db._session_factory
    core_db._session_factory = factory
    app.dependency_overrides[get_db] = _override_get_db
    async with factory() as session:
        yield session
    app.dependency_overrides.clear()
    core_db._session_factory = orig_factory
    await engine.dispose()
