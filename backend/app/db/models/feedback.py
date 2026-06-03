import uuid
from sqlalchemy import Integer, Text, Boolean, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin

class Feedback(Base, TimestampMixin):
    """
    SQLAlchemy model representing user feedback on an agent finding or suggestion.
    """
    __tablename__ = "feedback"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    finding_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("findings.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=True)  # e.g., 1 to 5, or simple scoring
    comment: Mapped[str] = mapped_column(Text, nullable=True)
    is_useful: Mapped[bool] = mapped_column(Boolean, nullable=True)  # Simple thumbs up/down
    
    # Relationships
    finding = relationship("Finding", back_populates="feedback")
    user = relationship("User", back_populates="feedback")
