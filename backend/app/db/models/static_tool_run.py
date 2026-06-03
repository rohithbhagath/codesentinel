import uuid
from sqlalchemy import String, Integer, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin

class StaticToolRun(Base, TimestampMixin):
    """
    SQLAlchemy model representing a static analysis tool execution during a review job.
    """
    __tablename__ = "static_tool_runs"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    review_job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("review_jobs.id", ondelete="CASCADE"), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(100), nullable=False)  # e.g., 'bandit', 'eslint', 'semgrep'
    status: Mapped[str] = mapped_column(String(50), nullable=False)  # 'success', 'failed'
    exit_code: Mapped[int] = mapped_column(Integer, nullable=True)
    stdout: Mapped[str] = mapped_column(Text, nullable=True)
    stderr: Mapped[str] = mapped_column(Text, nullable=True)
    
    # Relationships
    review_job = relationship("ReviewJob", back_populates="static_tool_runs")
