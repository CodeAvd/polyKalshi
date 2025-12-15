"""SQLite database for storing opportunities and positions."""

import json
from pathlib import Path
from typing import Any

from sqlalchemy import Column, DateTime, Float, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from arbscan.domain.models import Opportunity


class Base(DeclarativeBase):
    """Base class for all ORM models."""

    pass


class OpportunityRecord(Base):
    """Database record for an arbitrage opportunity."""

    __tablename__ = "opportunities"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_id = Column(String(255), nullable=False, index=True)
    timestamp = Column(DateTime, nullable=False, index=True)

    # Leg A
    leg_a_platform = Column(String(50), nullable=False)
    leg_a_market_id = Column(String(255), nullable=False)
    leg_a_side = Column(String(10), nullable=False)
    leg_a_price = Column(Float, nullable=False)
    leg_a_shares = Column(Float, nullable=False)
    leg_a_cost = Column(Float, nullable=False)

    # Leg B
    leg_b_platform = Column(String(50), nullable=False)
    leg_b_market_id = Column(String(255), nullable=False)
    leg_b_side = Column(String(10), nullable=False)
    leg_b_price = Column(Float, nullable=False)
    leg_b_shares = Column(Float, nullable=False)
    leg_b_cost = Column(Float, nullable=False)

    # Edge calculations
    gross_edge = Column(Float, nullable=False)
    total_fees = Column(Float, nullable=False)
    total_slippage = Column(Float, nullable=False)
    net_edge = Column(Float, nullable=False)
    net_edge_pct = Column(Float, nullable=False)
    capital_required = Column(Float, nullable=False)

    # Full data as JSON for reference
    data_json = Column(Text, nullable=True)

    @classmethod
    def from_opportunity(cls, opp: Opportunity) -> "OpportunityRecord":
        """Create a database record from an Opportunity domain object."""
        return cls(
            event_id=opp.event_id,
            timestamp=opp.timestamp,
            leg_a_platform=opp.leg_a.market.platform.value,
            leg_a_market_id=opp.leg_a.market.market_id,
            leg_a_side=opp.leg_a.side,
            leg_a_price=float(opp.leg_a.price),
            leg_a_shares=float(opp.leg_a.shares),
            leg_a_cost=float(opp.leg_a.cost),
            leg_b_platform=opp.leg_b.market.platform.value,
            leg_b_market_id=opp.leg_b.market.market_id,
            leg_b_side=opp.leg_b.side,
            leg_b_price=float(opp.leg_b.price),
            leg_b_shares=float(opp.leg_b.shares),
            leg_b_cost=float(opp.leg_b.cost),
            gross_edge=float(opp.gross_edge),
            total_fees=float(opp.total_fees),
            total_slippage=float(opp.total_slippage),
            net_edge=float(opp.net_edge),
            net_edge_pct=float(opp.net_edge_pct),
            capital_required=float(opp.capital_required),
            data_json=json.dumps({
                "event_id": opp.event_id,
                "timestamp": opp.timestamp.isoformat(),
                "leg_a": {
                    "platform": opp.leg_a.market.platform.value,
                    "market_id": opp.leg_a.market.market_id,
                    "question": opp.leg_a.market.question,
                    "outcome": opp.leg_a.market.outcome.value,
                    "side": opp.leg_a.side,
                    "price": str(opp.leg_a.price),
                    "shares": str(opp.leg_a.shares),
                    "cost": str(opp.leg_a.cost),
                },
                "leg_b": {
                    "platform": opp.leg_b.market.platform.value,
                    "market_id": opp.leg_b.market.market_id,
                    "question": opp.leg_b.market.question,
                    "outcome": opp.leg_b.market.outcome.value,
                    "side": opp.leg_b.side,
                    "price": str(opp.leg_b.price),
                    "shares": str(opp.leg_b.shares),
                    "cost": str(opp.leg_b.cost),
                },
                "gross_edge": str(opp.gross_edge),
                "total_fees": str(opp.total_fees),
                "total_slippage": str(opp.total_slippage),
                "net_edge": str(opp.net_edge),
                "net_edge_pct": str(opp.net_edge_pct),
                "capital_required": str(opp.capital_required),
            }),
        )


class Database:
    """
    Database manager for persisting opportunities.

    Uses SQLite for simplicity in MVP.
    """

    def __init__(self, db_path: str | Path) -> None:
        """
        Initialize database connection.

        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self.engine = create_engine(f"sqlite:///{self.db_path}")
        self.SessionLocal = sessionmaker(bind=self.engine)

        # Create tables
        Base.metadata.create_all(self.engine)

    def save_opportunity(self, opportunity: Opportunity) -> None:
        """
        Save an opportunity to the database.

        Args:
            opportunity: Opportunity to save
        """
        record = OpportunityRecord.from_opportunity(opportunity)
        with self.SessionLocal() as session:
            session.add(record)
            session.commit()

    def save_opportunities(self, opportunities: list[Opportunity]) -> None:
        """
        Save multiple opportunities in a batch.

        Args:
            opportunities: List of opportunities to save
        """
        records = [OpportunityRecord.from_opportunity(opp) for opp in opportunities]
        with self.SessionLocal() as session:
            session.add_all(records)
            session.commit()

    def get_recent_opportunities(
        self, limit: int = 100, min_edge: float | None = None
    ) -> list[dict[str, Any]]:
        """
        Retrieve recent opportunities from the database.

        Args:
            limit: Maximum number of records to return
            min_edge: Minimum net edge filter (optional)

        Returns:
            List of opportunity records as dicts
        """
        with self.SessionLocal() as session:
            query = session.query(OpportunityRecord).order_by(
                OpportunityRecord.timestamp.desc()
            )

            if min_edge is not None:
                query = query.filter(OpportunityRecord.net_edge >= min_edge)

            records = query.limit(limit).all()

            return [
                {
                    "id": r.id,
                    "event_id": r.event_id,
                    "timestamp": r.timestamp.isoformat(),
                    "net_edge": r.net_edge,
                    "net_edge_pct": r.net_edge_pct,
                    "capital_required": r.capital_required,
                    "leg_a": f"{r.leg_a_platform}:{r.leg_a_market_id}",
                    "leg_b": f"{r.leg_b_platform}:{r.leg_b_market_id}",
                }
                for r in records
            ]
