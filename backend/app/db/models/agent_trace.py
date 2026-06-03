import uuid
from sqlalchemy import String, Integer, Numeric, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin

class AgentTrace(Base, TimestampMixin):
    """
    SQLAlchemy model representing LangGraph execution nodes and logs.
    """
    __tablename__ = "agent_traces"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    review_job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("review_jobs.id", ondelete="CASCADE"), nullable=False)
    node_name: Mapped[str] = mapped_column(String(100), nullable=False)  # Name of the node in LangGraph
    input: Mapped[dict] = mapped_column(JSONB, nullable=True)  # Node inputs
    output: Mapped[dict] = mapped_column(JSONB, nullable=True)  # Node outputs
    tokens_used: Mapped[int] = mapped_column(Integer, nullable=True)
    cost: Mapped[float] = mapped_column(Numeric(10, 5), nullable=True)  # LLM cost tracking
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=True)
    
    # Relationships
    review_job = relationship("ReviewJob", back_populates="agent_traces")
