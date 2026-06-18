import uuid
from sqlalchemy import Column, String, BigInteger, Text, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from db.database import Base

class PgxVariant(Base):
    __tablename__ = "pgx_variants"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    rsid = Column(String(20), unique=True, index=True, nullable=False)
    gene = Column(String(30), nullable=False)
    allele_name = Column(String(20), nullable=False)
    chromosome = Column(String(5), nullable=False)
    position = Column(BigInteger, nullable=False)
    reference_allele = Column(String(10), nullable=False)
    alternate_allele = Column(String(10), nullable=False)
    functional_status = Column(String(50), nullable=False)
    population_notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
