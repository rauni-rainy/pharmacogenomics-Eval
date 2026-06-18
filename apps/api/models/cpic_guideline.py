import uuid
from sqlalchemy import Column, String, Integer, Text, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from db.database import Base

class CpicGuideline(Base):
    __tablename__ = "cpic_guidelines"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    gene = Column(String(30), index=True, nullable=False)
    drug = Column(String(255), index=True, nullable=False)
    phenotype = Column(String(100), nullable=False)
    cpic_level = Column(String(50), nullable=False)
    recommendation_summary = Column(Text, nullable=False)
    recommendation_full = Column(Text, nullable=False)
    implications_for_phenotype = Column(Text, nullable=True)
    actionability_india_score = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
