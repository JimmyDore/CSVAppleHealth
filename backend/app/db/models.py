from datetime import date, datetime
from enum import Enum
from uuid import uuid4

from sqlalchemy import (
    UUID,
    Boolean,
    Column,
    Date,
    DateTime,
    Enum as SQLAlchemyEnum,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from .session import Base


class HealthMetric(Base):
    __tablename__ = "health_metrics"
    
    id = Column(UUID, primary_key=True, default=uuid4)
    user_id = Column(UUID, nullable=False)
    metric = Column(String, nullable=False)
    quantity = Column(Float, nullable=False)
    units = Column(String, nullable=False)
    date = Column(Date, nullable=False)
    source = Column(String, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint('date', 'metric', 'user_id', name='uix_user_date_metric'),
    )

