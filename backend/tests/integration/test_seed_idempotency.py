from sqlalchemy import func, select

from app.cli.seed import InMemorySeedStore, seed_demo_data
from app.core.database import create_engine, create_session_factory
from app.core.security import verify_password
from app.models.v1 import V1Base
from app.models.v1.identity import SysUser
from app.runtime import _seed_demo_data


def test_demo_seed_is_idempotent_and_complete() -> None:
    store = InMemorySeedStore()
    first = seed_demo_data(store)
    second = seed_demo_data(store)

    assert first == second == {"users": 4, "dictionaries": 4}
    assert len({user.identifier for user in store.users.values()}) == 4
    assert all(verify_password("Demo!2026", user.password_hash) for user in store.users.values())
    assert {user.identifier for user in store.users.values()} == {
        "20260001",
        "T20260001",
        "E20260001",
        "admin",
    }
    assert set(store.dictionaries) == {
        ("SYS_ROLE", "STUDENT"),
        ("SYS_ROLE", "MENTOR"),
        ("SYS_ROLE", "EMPLOYMENT_ADMIN"),
        ("SYS_ROLE", "SYSTEM_ADMIN"),
    }


async def test_production_startup_does_not_implicitly_create_demo_admin() -> None:
    engine = create_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(V1Base.metadata.create_all)
    session_factory = create_session_factory(engine)

    assert await _seed_demo_data(session_factory) is True
    async with session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(SysUser)) == 0
    await engine.dispose()
