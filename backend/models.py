"""SQLAlchemy ORM models for DroneGuard AI (Phase 4)."""

from datetime import datetime
from typing import List

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class Frame(Base):
    """Stored simulated drone video frame paired with its telemetry."""

    __tablename__ = "frames"
    __table_args__ = (
        Index("ix_frames_timestamp", "timestamp"),
        Index("ix_frames_location", "location"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    frame_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    frame_description: Mapped[str] = mapped_column(Text, nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    altitude: Mapped[float] = mapped_column(Float, nullable=False)
    location: Mapped[str] = mapped_column(String(128), nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    detections: Mapped[List["Detection"]] = relationship(
        "Detection",
        back_populates="frame",
        cascade="all, delete-orphan",
        order_by="Detection.id",
    )


class Detection(Base):
    """Stored detection and analysis result linked to a Frame."""

    __tablename__ = "detections"
    __table_args__ = (
        Index("ix_detections_frame_id", "frame_id"),
        Index("ix_detections_object_type", "object_type"),
        Index("ix_detections_risk_level", "risk_level"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    frame_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("frames.frame_id", ondelete="CASCADE"),
        nullable=False,
    )
    object_type: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    attributes: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    activity: Mapped[str] = mapped_column(Text, nullable=False, default="")
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    model_used: Mapped[str] = mapped_column(String(64), nullable=True)

    frame: Mapped["Frame"] = relationship("Frame", back_populates="detections")


class Alert(Base):
    """Security alert generated deterministically by the Phase 5 rule engine."""

    __tablename__ = "alerts"
    __table_args__ = (
        Index("ix_alerts_severity", "severity"),
        Index("ix_alerts_status", "status"),
        Index("ix_alerts_alert_type", "alert_type"),
        Index("ix_alerts_location", "location"),
        Index("ix_alerts_triggered_at", "triggered_at"),
        Index("ix_alerts_rule_name", "rule_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    location: Mapped[str] = mapped_column(String(128), nullable=False)
    triggered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    rule_name: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_frame_ids: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")
    dedup_key: Mapped[str] = mapped_column(String(192), unique=True, nullable=False)
