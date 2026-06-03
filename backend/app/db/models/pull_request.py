import uuid
from sqlalchemy import String, Integer, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin

class PullRequest(Base, TimestampMixin):
    """
    SQLAlchemy model representing a pull request or merge request.
    """
    __tablename__ = "pull_requests"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    repository_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="open", nullable=False)  # 'open', 'closed', 'merged'
    source_branch: Mapped[str] = mapped_column(String(255), nullable=False)
    target_branch: Mapped[str] = mapped_column(String(255), nullable=False)
    author_username: Mapped[str] = mapped_column(String(255), nullable=False)
    
    # Relationships
    repository = relationship("Repository", back_populates="pull_requests")
    review_jobs = relationship("ReviewJob", back_populates="pull_request", cascade="all, delete-orphan")
    
    # Enforce uniqueness of PR number per repository
    __table_args__ = (
        UniqueConstraint("repository_id", "number", name="uq_repository_pr_number"),
    )
