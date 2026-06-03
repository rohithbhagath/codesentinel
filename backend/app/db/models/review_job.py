import uuid
from datetime import datetime
from sqlalchemy import String, ForeignKey, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin

class ReviewJob(Base, TimestampMixin):
    """
    SQLAlchemy model representing an automated code review job.
    """
    __tablename__ = "review_jobs"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    pull_request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pull_requests.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)  # 'pending', 'running', 'completed', 'failed'
    trigger_type: Mapped[str] = mapped_column(String(50), default="webhook", nullable=False)  # 'webhook', 'manual'
    commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    celery_task_id: Mapped[str] = mapped_column(String(255), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    summary: Mapped[str] = mapped_column(String(65535), nullable=True)
    verdict: Mapped[str] = mapped_column(String(50), nullable=True)
    
    # Relationships
    pull_request = relationship("PullRequest", back_populates="review_jobs")
    static_tool_runs = relationship("StaticToolRun", back_populates="review_job", cascade="all, delete-orphan")
    agent_traces = relationship("AgentTrace", back_populates="review_job", cascade="all, delete-orphan")
    findings = relationship("Finding", back_populates="review_job", cascade="all, delete-orphan")
    review_comments = relationship("ReviewComment", back_populates="review_job", cascade="all, delete-orphan")
