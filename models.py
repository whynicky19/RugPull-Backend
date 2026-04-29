from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, Float, ForeignKey
from datetime import datetime
from db import Base

class User(Base):
    __tablename__ = "users"

    id         = Column(Integer, primary_key=True)
    full_name  = Column(String, nullable=False)
    email      = Column(String, unique=True, index=True, nullable=False)
    password   = Column(String, nullable=False)  # bcrypt hash
    is_admin   = Column(Boolean, default=False)
    tokens_used = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

class Analysis(Base):
    __tablename__ = "analyses"

    id             = Column(Integer, primary_key=True)
    token_address  = Column(String, index=True)
    token_name     = Column(String, nullable=True)
    risk_score     = Column(Integer)
    contract_score = Column(Integer)
    onchain_score  = Column(Integer)
    social_score   = Column(Integer)
    verdict        = Column(Text)
    flags          = Column(Text)
    similar_scam   = Column(String, nullable=True)
    user_id        = Column(Integer, ForeignKey("users.id"), nullable=True)
    tokens_spent   = Column(Integer, default=0)
    created_at     = Column(DateTime, default=datetime.utcnow)

class AmlAnalysis(Base):
    __tablename__ = "aml_analyses"

    id            = Column(Integer, primary_key=True)
    wallet_address = Column(String, index=True)
    risk_score    = Column(Integer)
    risk_level    = Column(String)  # LOW / MEDIUM / HIGH / CRITICAL
    verdict       = Column(Text)
    flags         = Column(Text)
    total_volume  = Column(Float, nullable=True)
    tx_count      = Column(Integer, nullable=True)
    user_id       = Column(Integer, ForeignKey("users.id"), nullable=True)
    tokens_spent  = Column(Integer, default=0)
    created_at    = Column(DateTime, default=datetime.utcnow)

class ScamHistory(Base):
    __tablename__ = "scam_history"

    id           = Column(Integer, primary_key=True)
    address      = Column(String, unique=True)
    name         = Column(String, nullable=True)
    risk_score   = Column(Integer)
    flags        = Column(Text)
    rugpulled    = Column(Boolean, default=False)
    created_at   = Column(DateTime, default=datetime.utcnow)