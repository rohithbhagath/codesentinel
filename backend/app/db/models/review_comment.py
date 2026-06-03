import uuid
from sqlalchemy import String, Integer, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin

class ReviewComment(Base, TimestampMixin):
    """
    SQLAlchemy model representing a comment posted (or to be posted) to GitHub/GitLab.
    """
    __tablename__ = "review_comments"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    finding_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("findings.id", ondelete="SET NULL"), nullable=True)
    review_job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("review_jobs.id", ondelete="CASCADE"), nullable=False)
    provider_comment_id: Mapped[str] = mapped_column(String(255), nullable=True)  # ID in GitHub/GitLab API
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    line_number: Mapped[int] = mapped_column(Integer, nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="pending_post", nullable=False)  # 'pending_post', 'posted', 'failed'
    
    # Relationships
    finding = relationship("Finding", back_populates="review_comments")
    review_job = relationship("ReviewJob", back_populates="review_comments")
