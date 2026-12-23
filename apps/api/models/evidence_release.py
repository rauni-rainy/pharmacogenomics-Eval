from sqlalchemy import Column, DateTime, String, func
from sqlalchemy.dialects.postgresql import JSONB
from db.database import Base


class EvidenceRelease(Base):
    __tablename__ = "evidence_releases"

    release = Column(String(100), primary_key=True)
    digest = Column(String(64), nullable=False)
    payload = Column(JSONB, nullable=False)
    loaded_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
