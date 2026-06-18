import uuid
from sqlalchemy import Column, String, Float, Integer, Text
from sqlalchemy.dialects.postgresql import UUID
from db.database import Base

class SasFrequency(Base):
    __tablename__ = "sas_frequencies"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    rsid = Column(String(20), index=True, nullable=False)
    gene = Column(String(30), nullable=False)
    allele = Column(String(10), nullable=False)
    sas_allele_frequency = Column(Float, nullable=True)
    global_allele_frequency = Column(Float, nullable=True)
    sas_sample_count = Column(Integer, nullable=True)
    source = Column(String(50), nullable=False)
    notes = Column(Text, nullable=True)
