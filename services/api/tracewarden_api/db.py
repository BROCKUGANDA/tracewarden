"""Database engine, session factory and SQLAlchemy conventions."""

from __future__ import annotations

from sqlalchemy import MetaData, create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker, with_loader_criteria
from sqlalchemy.pool import StaticPool

from tracewarden_api.config import Settings, get_settings

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _sqlite_foreign_keys(dbapi_connection, _record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_db_engine(settings: Settings | None = None) -> Engine:
    settings = settings or get_settings()
    url = settings.database_url
    kwargs: dict = {}
    if url.startswith("sqlite"):
        # Needed for FastAPI threads and for in-memory test databases.
        kwargs["connect_args"] = {"check_same_thread": False}
        if url in ("sqlite://", "sqlite:///:memory:") or ":memory:" in url:
            kwargs["poolclass"] = StaticPool
    engine = create_engine(url, future=True, **kwargs)
    if engine.dialect.name == "sqlite":
        event.listen(engine, "connect", _sqlite_foreign_keys)
    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    @event.listens_for(factory, "do_orm_execute")
    def _tenant_filter(execute_state) -> None:
        if not execute_state.is_select or execute_state.execution_options.get("skip_tenant_filter"):
            return
        tenant_id = execute_state.session.info.get("tenant_id")
        if tenant_id is None:
            return
        from tracewarden_api.models.base import TenantScopedMixin

        execute_state.statement = execute_state.statement.options(
            with_loader_criteria(
                TenantScopedMixin,
                lambda model: model.tenant_id == tenant_id,
                include_aliases=True,
            )
        )

    @event.listens_for(factory, "before_flush")
    def _tenant_write_guard(session: Session, _flush_context, _instances) -> None:
        tenant_id = session.info.get("tenant_id")
        if tenant_id is None:
            return
        from tracewarden_api.models.base import TenantScopedMixin

        for instance in session.new.union(session.dirty):
            if isinstance(instance, TenantScopedMixin) and instance.tenant_id != tenant_id:
                raise ValueError("tenant-scoped ORM writes must match the authenticated session tenant")

    return factory


def init_db(engine: Engine) -> None:
    """Create all tables. Used for dev/test; production uses Alembic."""
    import tracewarden_api.models  # noqa: F401  (register mappers)

    Base.metadata.create_all(engine)
