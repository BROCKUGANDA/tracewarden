"""Persistence: remediation plans, replays and verification history.

Uses SQLAlchemy over a local SQLite database (or in-memory for tests). The
plan/replay/verdict payloads are stored as validated JSON documents alongside
indexed columns, so the schema stays simple while the rich pydantic shapes
round-trip losslessly.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, String, create_engine, select, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


class PlanRecord(Base):
    __tablename__ = "plans"

    plan_id: Mapped[str] = mapped_column(String, primary_key=True)
    trace_id: Mapped[str] = mapped_column(String, index=True)
    finding_id: Mapped[str | None] = mapped_column(String, nullable=True)
    target_environment: Mapped[str] = mapped_column(String)
    payload: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class ReplayRecord(Base):
    __tablename__ = "replays"

    replay_id: Mapped[str] = mapped_column(String, primary_key=True)
    plan_id: Mapped[str] = mapped_column(String, index=True)
    trace_id: Mapped[str] = mapped_column(String, index=True)
    passed: Mapped[bool] = mapped_column(default=False)
    payload: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class VerificationRecord(Base):
    __tablename__ = "verifications"

    verification_id: Mapped[str] = mapped_column(String, primary_key=True)
    replay_id: Mapped[str | None] = mapped_column(String, index=True, nullable=True)
    plan_id: Mapped[str | None] = mapped_column(String, index=True, nullable=True)
    status: Mapped[str] = mapped_column(String)
    payload: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class RecordStore:
    def __init__(self, url: str = "sqlite:///./remediation-sandbox.db") -> None:
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine = create_engine(url, connect_args=connect_args)
        Base.metadata.create_all(self.engine)
        self._session = sessionmaker(bind=self.engine, expire_on_commit=False)

    @classmethod
    def memory(cls) -> "RecordStore":
        store = cls.__new__(cls)
        # In-memory SQLite is per-connection: pin one shared connection.
        store.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(store.engine)
        store._session = sessionmaker(bind=store.engine, expire_on_commit=False)
        return store

    def save_plan(self, plan: Any) -> None:
        with self._session() as session:
            session.merge(
                PlanRecord(
                    plan_id=plan.plan_id,
                    trace_id=plan.trace_id,
                    finding_id=plan.finding_id,
                    target_environment=plan.target_environment,
                    payload=plan.model_dump_json(),
                )
            )
            session.commit()

    def get_plan(self, plan_id: str) -> dict[str, Any] | None:
        with self._session() as session:
            record = session.get(PlanRecord, plan_id)
            return json.loads(record.payload) if record else None

    def list_plans(self, trace_id: str | None = None) -> list[dict[str, Any]]:
        with self._session() as session:
            query = select(PlanRecord)
            if trace_id:
                query = query.where(PlanRecord.trace_id == trace_id)
            return [json.loads(r.payload) for r in session.scalars(query.order_by(PlanRecord.created_at)).all()]

    def save_replay(self, replay: Any) -> None:
        with self._session() as session:
            session.merge(
                ReplayRecord(
                    replay_id=replay.replay_id,
                    plan_id=replay.plan_id,
                    trace_id=replay.trace_id,
                    passed=replay.passed,
                    payload=replay.model_dump_json(),
                )
            )
            session.commit()

    def get_replay(self, replay_id: str) -> dict[str, Any] | None:
        with self._session() as session:
            record = session.get(ReplayRecord, replay_id)
            return json.loads(record.payload) if record else None

    def list_replays(self, plan_id: str | None = None) -> list[dict[str, Any]]:
        with self._session() as session:
            query = select(ReplayRecord)
            if plan_id:
                query = query.where(ReplayRecord.plan_id == plan_id)
            return [json.loads(r.payload) for r in session.scalars(query.order_by(ReplayRecord.created_at)).all()]

    def save_verification(self, verification_id: str, *, status: str, payload: Any, replay_id: str | None = None, plan_id: str | None = None) -> None:
        with self._session() as session:
            session.merge(
                VerificationRecord(
                    verification_id=verification_id,
                    replay_id=replay_id,
                    plan_id=plan_id,
                    status=status,
                    payload=json.dumps(payload, default=str),
                )
            )
            session.commit()

    def list_verifications(self, replay_id: str | None = None) -> list[dict[str, Any]]:
        with self._session() as session:
            query = select(VerificationRecord)
            if replay_id:
                query = query.where(VerificationRecord.replay_id == replay_id)
            return [
                {"verification_id": r.verification_id, "status": r.status, "payload": json.loads(r.payload)}
                for r in session.scalars(query.order_by(VerificationRecord.created_at)).all()
            ]

    def count(self, table: str) -> int:
        with Session(self.engine) as session:
            return int(session.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one())
