import uuid
from sqlalchemy import String, Integer, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin

class Finding(Base, TimestampMixin):
    """
    SQLAlchemy model representing a specific vulnerability, bug, or style violation found during code review.
    """
    __tablename__ = "findings"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    review_job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("review_jobs.id", ondelete="CASCADE"), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    line_number: Mapped[int] = mapped_column(Integer, nullable=True)
    severity: Mapped[str] = mapped_column(String(50), nullable=False)  # 'info', 'warning', 'error', 'critical'
    category: Mapped[str] = mapped_column(String(50), nullable=False)  # 'security', 'style', 'bug', 'complexity'
    message: Mapped[str] = mapped_column(Text, nullable=False)
    code_snippet: Mapped[str] = mapped_column(Text, nullable=True)
    suggestion: Mapped[str] = mapped_column(Text, nullable=True)
    rule_id: Mapped[str] = mapped_column(String(100), nullable=True)  # Associated tool rule ID, if applicable
    
    # Relationships
    review_job = relationship("ReviewJob", back_populates="findings")
    review_comments = relationship("ReviewComment", back_populates="finding", cascade="all, delete-orphan")
    feedback = relationship("Feedback", back_populates="finding", cascade="all, delete-orphan")
