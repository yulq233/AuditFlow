from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

engine = create_async_engine(settings.database_url, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_migrate_schema)


def _migrate_schema(conn) -> None:
    """Add missing columns for schema upgrades without data loss."""
    from sqlalchemy import inspect, text

    inspector = inspect(conn)
    dialect = inspector.dialect.name

    # voucher_document_match: add voucher_instance_id, voucher_line_id
    if "voucher_document_match" in inspector.get_table_names():
        existing = {c["name"] for c in inspector.get_columns("voucher_document_match")}
        if "voucher_instance_id" not in existing:
            conn.execute(text("ALTER TABLE voucher_document_match ADD COLUMN voucher_instance_id VARCHAR(32)"))
        if "voucher_line_id" not in existing:
            conn.execute(text("ALTER TABLE voucher_document_match ADD COLUMN voucher_line_id VARCHAR(32)"))
        if "voucher_extraction_id" not in existing:
            conn.execute(text("ALTER TABLE voucher_document_match ADD COLUMN voucher_extraction_id VARCHAR(32)"))

    # task: add deleted_at for soft delete
    if "task" in inspector.get_table_names():
        existing = {c["name"] for c in inspector.get_columns("task")}
        if "deleted_at" not in existing:
            conn.execute(text("ALTER TABLE task ADD COLUMN deleted_at VARCHAR(50)"))
