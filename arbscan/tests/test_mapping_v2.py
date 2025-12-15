"""Tests for mapping schema and loader v2.0."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from arbscan.domain.models import Market, Outcome, Platform
from arbscan.matching.loader_v2 import (
    MappingLoadError,
    get_market_pairs,
    load_mapping_v2,
    validate_market_open,
    validate_time_to_close,
)
from arbscan.matching.schema_v2 import (
    EventMappingV2,
    EventVenues,
    KalshiVenue,
    MappingConfigV2,
    PolymarketVenue,
)


class TestPolymarketVenue:
    """Tests for Polymarket venue schema."""

    def test_valid_venue(self):
        """Test valid Polymarket venue."""
        venue = PolymarketVenue(
            token_id_yes="0x1234567890abcdef",
            token_id_no="0xabcdef1234567890",
        )
        assert venue.token_id_yes == "0x1234567890abcdef"
        assert venue.token_id_no == "0xabcdef1234567890"

    def test_empty_token_id(self):
        """Test that empty token IDs are rejected."""
        with pytest.raises(ValueError, match="Token ID cannot be empty"):
            PolymarketVenue(token_id_yes="", token_id_no="0x123")

        with pytest.raises(ValueError, match="Token ID cannot be empty"):
            PolymarketVenue(token_id_yes="0x123", token_id_no="  ")


class TestKalshiVenue:
    """Tests for Kalshi venue schema."""

    def test_valid_venue(self):
        """Test valid Kalshi venue."""
        venue = KalshiVenue(ticker="PRES-2024-TRUMP", yes_means="YES")
        assert venue.ticker == "PRES-2024-TRUMP"
        assert venue.yes_means == "YES"

    def test_default_yes_means(self):
        """Test that yes_means defaults to YES."""
        venue = KalshiVenue(ticker="PRES-2024-TRUMP")
        assert venue.yes_means == "YES"

    def test_empty_ticker(self):
        """Test that empty ticker is rejected."""
        with pytest.raises(ValueError, match="Ticker cannot be empty"):
            KalshiVenue(ticker="")


class TestEventVenues:
    """Tests for EventVenues schema."""

    def test_valid_two_venues(self):
        """Test valid event with 2 venues."""
        venues = EventVenues(
            polymarket=PolymarketVenue(
                token_id_yes="0x111", token_id_no="0x222"
            ),
            kalshi=KalshiVenue(ticker="TEST-TICKER"),
        )
        assert venues.polymarket is not None
        assert venues.kalshi is not None
        assert venues.opinion is None

    def test_valid_three_venues(self):
        """Test valid event with 3 venues."""
        from arbscan.matching.schema_v2 import OpinionVenue

        venues = EventVenues(
            polymarket=PolymarketVenue(
                token_id_yes="0x111", token_id_no="0x222"
            ),
            kalshi=KalshiVenue(ticker="TEST-TICKER"),
            opinion=OpinionVenue(token_id_yes="OP_YES", token_id_no="OP_NO"),
        )
        assert venues.polymarket is not None
        assert venues.kalshi is not None
        assert venues.opinion is not None

    def test_reject_single_venue(self):
        """Test that single venue is rejected."""
        with pytest.raises(ValueError, match="at least 2 venues"):
            EventVenues(
                polymarket=PolymarketVenue(
                    token_id_yes="0x111", token_id_no="0x222"
                )
            )

    def test_reject_no_venues(self):
        """Test that no venues is rejected."""
        with pytest.raises(ValueError, match="at least 2 venues"):
            EventVenues()


class TestEventMappingV2:
    """Tests for EventMappingV2 schema."""

    def test_valid_mapping(self):
        """Test valid event mapping."""
        mapping = EventMappingV2(
            event_id="test_event",
            description="Test event description",
            venues=EventVenues(
                polymarket=PolymarketVenue(
                    token_id_yes="0x111", token_id_no="0x222"
                ),
                kalshi=KalshiVenue(ticker="TEST-TICKER"),
            ),
        )
        assert mapping.event_id == "test_event"
        assert mapping.description == "Test event description"
        assert mapping.time_to_close_min_minutes == 60  # Default

    def test_custom_time_threshold(self):
        """Test custom time threshold."""
        mapping = EventMappingV2(
            event_id="test_event",
            description="Test",
            time_to_close_min_minutes=120,
            venues=EventVenues(
                polymarket=PolymarketVenue(
                    token_id_yes="0x111", token_id_no="0x222"
                ),
                kalshi=KalshiVenue(ticker="TEST-TICKER"),
            ),
        )
        assert mapping.time_to_close_min_minutes == 120

    def test_reject_empty_event_id(self):
        """Test that empty event_id is rejected."""
        with pytest.raises(ValueError, match="event_id cannot be empty"):
            EventMappingV2(
                event_id="",
                description="Test",
                venues=EventVenues(
                    polymarket=PolymarketVenue(
                        token_id_yes="0x111", token_id_no="0x222"
                    ),
                    kalshi=KalshiVenue(ticker="TEST-TICKER"),
                ),
            )

    def test_reject_empty_description(self):
        """Test that empty description is rejected."""
        with pytest.raises(ValueError, match="description cannot be empty"):
            EventMappingV2(
                event_id="test_event",
                description="  ",
                venues=EventVenues(
                    polymarket=PolymarketVenue(
                        token_id_yes="0x111", token_id_no="0x222"
                    ),
                    kalshi=KalshiVenue(ticker="TEST-TICKER"),
                ),
            )


class TestMappingConfigV2:
    """Tests for MappingConfigV2 schema."""

    def test_valid_config(self):
        """Test valid mapping config."""
        config = MappingConfigV2(
            version="2.0",
            mappings=[
                EventMappingV2(
                    event_id="event1",
                    description="Event 1",
                    venues=EventVenues(
                        polymarket=PolymarketVenue(
                            token_id_yes="0x111", token_id_no="0x222"
                        ),
                        kalshi=KalshiVenue(ticker="TICKER1"),
                    ),
                ),
                EventMappingV2(
                    event_id="event2",
                    description="Event 2",
                    venues=EventVenues(
                        polymarket=PolymarketVenue(
                            token_id_yes="0x333", token_id_no="0x444"
                        ),
                        kalshi=KalshiVenue(ticker="TICKER2"),
                    ),
                ),
            ],
        )
        assert config.version == "2.0"
        assert len(config.mappings) == 2

    def test_reject_wrong_version(self):
        """Test that wrong version is rejected."""
        with pytest.raises(ValueError, match="requires version 2.0"):
            MappingConfigV2(
                version="1.0",
                mappings=[
                    EventMappingV2(
                        event_id="event1",
                        description="Event 1",
                        venues=EventVenues(
                            polymarket=PolymarketVenue(
                                token_id_yes="0x111", token_id_no="0x222"
                            ),
                            kalshi=KalshiVenue(ticker="TICKER1"),
                        ),
                    )
                ],
            )

    def test_reject_duplicate_event_ids(self):
        """Test that duplicate event IDs are rejected."""
        with pytest.raises(ValueError, match="Duplicate event_ids"):
            MappingConfigV2(
                version="2.0",
                mappings=[
                    EventMappingV2(
                        event_id="same_id",
                        description="Event 1",
                        venues=EventVenues(
                            polymarket=PolymarketVenue(
                                token_id_yes="0x111", token_id_no="0x222"
                            ),
                            kalshi=KalshiVenue(ticker="TICKER1"),
                        ),
                    ),
                    EventMappingV2(
                        event_id="same_id",  # Duplicate
                        description="Event 2",
                        venues=EventVenues(
                            polymarket=PolymarketVenue(
                                token_id_yes="0x333", token_id_no="0x444"
                            ),
                            kalshi=KalshiVenue(ticker="TICKER2"),
                        ),
                    ),
                ],
            )

    def test_reject_duplicate_contracts(self):
        """Test that duplicate contracts are rejected."""
        with pytest.raises(ValueError, match="Contract used in multiple mappings"):
            MappingConfigV2(
                version="2.0",
                mappings=[
                    EventMappingV2(
                        event_id="event1",
                        description="Event 1",
                        venues=EventVenues(
                            polymarket=PolymarketVenue(
                                token_id_yes="0x111", token_id_no="0x222"
                            ),
                            kalshi=KalshiVenue(ticker="TICKER1"),
                        ),
                    ),
                    EventMappingV2(
                        event_id="event2",
                        description="Event 2",
                        venues=EventVenues(
                            polymarket=PolymarketVenue(
                                token_id_yes="0x111",  # Duplicate token
                                token_id_no="0x444",
                            ),
                            kalshi=KalshiVenue(ticker="TICKER2"),
                        ),
                    ),
                ],
            )


class TestMarketValidation:
    """Tests for market validation functions."""

    def test_validate_market_open(self):
        """Test market open validation."""
        future_time = datetime.now(UTC) + timedelta(hours=2)
        past_time = datetime.now(UTC) - timedelta(hours=1)

        market_open = Market(
            platform=Platform.POLYMARKET,
            market_id="test",
            event_id="event",
            question="Test?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=future_time,
        )

        market_closed = Market(
            platform=Platform.POLYMARKET,
            market_id="test2",
            event_id="event",
            question="Test?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=past_time,
        )

        assert validate_market_open(market_open) is True
        assert validate_market_open(market_closed) is False

    def test_validate_time_to_close(self):
        """Test time-to-close validation."""
        future_2h = datetime.now(UTC) + timedelta(hours=2)
        future_30min = datetime.now(UTC) + timedelta(minutes=30)

        market_2h = Market(
            platform=Platform.POLYMARKET,
            market_id="test",
            event_id="event",
            question="Test?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=future_2h,
        )

        market_30min = Market(
            platform=Platform.POLYMARKET,
            market_id="test2",
            event_id="event",
            question="Test?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=future_30min,
        )

        # 2 hours > 60 minutes
        assert validate_time_to_close(market_2h, 60) is True

        # 30 minutes < 60 minutes
        assert validate_time_to_close(market_30min, 60) is False


class TestGetMarketPairs:
    """Tests for get_market_pairs function."""

    def test_get_pairs_two_venues(self):
        """Test generating pairs from 2 venues."""
        config = MappingConfigV2(
            version="2.0",
            mappings=[
                EventMappingV2(
                    event_id="event1",
                    description="Event 1",
                    time_to_close_min_minutes=0,  # No time restriction
                    venues=EventVenues(
                        polymarket=PolymarketVenue(
                            token_id_yes="PM_YES", token_id_no="PM_NO"
                        ),
                        kalshi=KalshiVenue(ticker="KALSHI_TICKER"),
                    ),
                )
            ],
        )

        # Create mock markets
        future_time = datetime.now(UTC) + timedelta(hours=2)
        markets = {
            "polymarket:PM_YES:YES": Market(
                platform=Platform.POLYMARKET,
                market_id="PM_YES",
                event_id="event1",
                question="Test?",
                outcome=Outcome.YES,
                min_tick=Decimal("0.01"),
                close_time=future_time,
            ),
            "polymarket:PM_NO:NO": Market(
                platform=Platform.POLYMARKET,
                market_id="PM_NO",
                event_id="event1",
                question="Test?",
                outcome=Outcome.NO,
                min_tick=Decimal("0.01"),
                close_time=future_time,
            ),
            "kalshi:KALSHI_TICKER:YES": Market(
                platform=Platform.KALSHI,
                market_id="KALSHI_TICKER:YES",
                event_id="KALSHI_TICKER",
                question="Test?",
                outcome=Outcome.YES,
                min_tick=Decimal("0.01"),
                close_time=future_time,
            ),
            "kalshi:KALSHI_TICKER:NO": Market(
                platform=Platform.KALSHI,
                market_id="KALSHI_TICKER:NO",
                event_id="KALSHI_TICKER",
                question="Test?",
                outcome=Outcome.NO,
                min_tick=Decimal("0.01"),
                close_time=future_time,
            ),
        }

        result = get_market_pairs(config, markets)

        assert len(result) == 1
        event_id, pairs = result[0]
        assert event_id == "event1"
        assert len(pairs) == 2  # 2 directions

        # Check both directions exist
        pair1, pair2 = pairs
        assert pair1[0].outcome == Outcome.YES  # YES(polymarket)
        assert pair1[1].outcome == Outcome.NO  # NO(kalshi)
        assert pair2[0].outcome == Outcome.NO  # NO(polymarket)
        assert pair2[1].outcome == Outcome.YES  # YES(kalshi)
