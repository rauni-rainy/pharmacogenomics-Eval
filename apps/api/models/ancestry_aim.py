from sqlalchemy import Column, String, Float, Integer
from db.database import Base


class AncestryAim(Base):
    """Historical schema only. The evidence explorer never infers ancestry."""
    __tablename__ = "ancestry_aims"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)

    # Variant identity
    rsid       = Column(String(50),  nullable=False, index=True)
    chromosome = Column(String(5),   nullable=False)
    position   = Column(Integer, nullable=False)
    ref        = Column(String(255), nullable=False)
    alt        = Column(String(255), nullable=False)
    gene_region = Column(String(100), nullable=True)

    # Population allele frequencies (alternate allele)
    sas_af = Column(Float, nullable=True)   # South Asian
    eur_af = Column(Float, nullable=True)   # European
    afr_af = Column(Float, nullable=True)   # African
    eas_af = Column(Float, nullable=True)   # East Asian

    # Fixation Index — higher means more discriminating between SAS and EUR
    fst_sas_eur = Column(Float, nullable=True)

    data_source = Column(String(100), nullable=True)
