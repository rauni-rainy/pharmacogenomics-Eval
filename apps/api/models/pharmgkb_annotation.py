from sqlalchemy import Column, String, Integer, Text
from db.database import Base

class PharmGKBAnnotation(Base):
    __tablename__ = "pharmgkb_annotations"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    gene = Column(String(50), nullable=False, index=True)
    drug = Column(Text, nullable=False)
    level_of_evidence = Column(String(50), nullable=True)
    genotype = Column(Text, nullable=True)
    annotation_text = Column(Text, nullable=True)
    variant_haplotypes = Column(Text, nullable=True)
