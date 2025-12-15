"""Quote snapshot storage for research and analysis."""

import json
from datetime import datetime
from pathlib import Path

from sqlalchemy import Column, DateTime, Float, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from arbscan.domain.models import OrderBook


class Base(DeclarativeBase):
    """Base class for snapshot ORM models."""

    pass


class QuoteSnapshot(Base):
    """
    Raw order book snapshot for research.

    Stores top N levels of bids/asks for later analysis:
    - How often do edges appear?
    - How long do they last?
    - What causes them to disappear?
    """

    __tablename__ = "quote_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    platform = Column(String(50), nullable=False, index=True)
    market_id = Column(String(255), nullable=False, index=True)
    event_id = Column(String(255), nullable=True, index=True)
    outcome = Column(String(10), nullable=False)

    # Best prices
    best_bid_price = Column(Float, nullable=True)
    best_bid_size = Column(Float, nullable=True)
    best_ask_price = Column(Float, nullable=True)
    best_ask_size = Column(Float, nullable=True)
    mid_price = Column(Float, nullable=True)
    spread = Column(Float, nullable=True)

    # Full depth (top N levels) as JSON
    bids_json = Column(Text, nullable=True)
    asks_json = Column(Text, nullable=True)

    @classmethod
    def from_order_book(cls, order_book: OrderBook, top_n_levels: int = 5) -> "QuoteSnapshot":
        """
        Create snapshot from order book.

        Args:
            order_book: OrderBook to snapshot
            top_n_levels: Number of levels to store (default: 5)

        Returns:
            QuoteSnapshot record
        """
        # Best prices
        best_bid = order_book.best_bid
        best_ask = order_book.best_ask

        # Serialize top N levels
        bids_list = [
            {"price": float(order.price), "size": float(order.size)}
            for order in order_book.bids[:top_n_levels]
        ]
        asks_list = [
            {"price": float(order.price), "size": float(order.size)}
            for order in order_book.asks[:top_n_levels]
        ]

        return cls(
            timestamp=order_book.timestamp,
            platform=order_book.market.platform.value,
            market_id=order_book.market.market_id,
            event_id=order_book.market.event_id,
            outcome=order_book.market.outcome.value,
            best_bid_price=float(best_bid.price) if best_bid else None,
            best_bid_size=float(best_bid.size) if best_bid else None,
            best_ask_price=float(best_ask.price) if best_ask else None,
            best_ask_size=float(best_ask.size) if best_ask else None,
            mid_price=float(order_book.mid_price) if order_book.mid_price else None,
            spread=float(order_book.spread) if order_book.spread else None,
            bids_json=json.dumps(bids_list),
            asks_json=json.dumps(asks_list),
        )


class SnapshotDatabase:
    """
    Database for quote snapshots and research queries.

    Enables answering questions like:
    - How often do edges appear?
    - How long do they last?
    - What's the typical spread over time?
    """

    def __init__(self, db_path: str | Path) -> None:
        """
        Initialize snapshot database.

        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self.engine = create_engine(f"sqlite:///{self.db_path}")
        self.SessionLocal = sessionmaker(bind=self.engine)

        # Create tables
        Base.metadata.create_all(self.engine)

    def save_snapshots(self, order_books: list[OrderBook], top_n_levels: int = 5) -> None:
        """
        Save multiple order book snapshots.

        Args:
            order_books: List of order books to snapshot
            top_n_levels: Number of levels to store per book
        """
        snapshots = [
            QuoteSnapshot.from_order_book(book, top_n_levels) for book in order_books
        ]

        with self.SessionLocal() as session:
            session.add_all(snapshots)
            session.commit()

    def get_spread_history(
        self,
        market_id: str | None = None,
        platform: str | None = None,
        hours: int = 24,
        limit: int = 1000,
    ) -> list[dict]:
        """
        Get historical spread data for analysis.

        Args:
            market_id: Filter by market ID (optional)
            platform: Filter by platform (optional)
            hours: Look back N hours
            limit: Max records to return

        Returns:
            List of spread records with timestamps
        """
        from datetime import UTC, timedelta

        cutoff = datetime.now(UTC) - timedelta(hours=hours)

        with self.SessionLocal() as session:
            query = session.query(QuoteSnapshot).filter(QuoteSnapshot.timestamp >= cutoff)

            if market_id:
                query = query.filter(QuoteSnapshot.market_id == market_id)
            if platform:
                query = query.filter(QuoteSnapshot.platform == platform)

            query = query.order_by(QuoteSnapshot.timestamp.desc()).limit(limit)

            records = query.all()

            return [
                {
                    "timestamp": r.timestamp.isoformat(),
                    "platform": r.platform,
                    "market_id": r.market_id,
                    "mid_price": r.mid_price,
                    "spread": r.spread,
                    "bid": r.best_bid_price,
                    "ask": r.best_ask_price,
                }
                for r in records
            ]

    def get_snapshot_count(self, hours: int = 24) -> dict[str, int]:
        """
        Get count of snapshots by platform.

        Args:
            hours: Look back N hours

        Returns:
            Dict mapping platform -> count
        """
        from datetime import UTC, timedelta

        cutoff = datetime.now(UTC) - timedelta(hours=hours)

        with self.SessionLocal() as session:
            from sqlalchemy import func

            results = (
                session.query(QuoteSnapshot.platform, func.count(QuoteSnapshot.id))
                .filter(QuoteSnapshot.timestamp >= cutoff)
                .group_by(QuoteSnapshot.platform)
                .all()
            )

            return {platform: count for platform, count in results}
