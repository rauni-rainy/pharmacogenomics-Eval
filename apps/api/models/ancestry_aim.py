import uuid
from sqlalchemy import Column, String, BigInteger, Float, UniqueConstraint, Integer
from sqlalchemy.dialects.postgresql import UUID
from db.database import Base


class AncestryAim(Base):
    """
    Ancestry-Informative Markers (AIMs) used to estimate South Asian ancestry.
    Seeded from 1000 Genomes / Ensembl via fetch_all_reference_data.py.
    
    Columns are ordered by discriminating power (fst_sas_eur DESC) in queries.
    """
    __tablename__ = "ancestry_aims"
    __table_args__ = (
        UniqueConstraint("rsid", name="uq_ancestry_aim_rsid"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)

    # Variant identity
    rsid       = Column(String(50),  nullable=False, index=True)
    chromosome = Column(String(5),   nullable=False)
    position   = Column(BigInteger,  nullable=False)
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
