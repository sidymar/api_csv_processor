from sqlalchemy import Column, DateTime
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime

Base = declarative_base()

class TimestampMixin:
    """Mixin to add created_at and updated_at timestamps

    Args:
        created_at (DateTime): The timestamp of when the model was created.
        updated_at (DateTime): The timestamp of when the model was last updated.
    """
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

class BaseModel(Base, TimestampMixin):
    """Base model class that includes timestamp fields

    Args:
        Base (Base): The base model class.
        TimestampMixin (TimestampMixin): The timestamp mixin.
    """
    __abstract__ = True