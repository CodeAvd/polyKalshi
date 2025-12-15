"""Tests for mapping validation (delta-neutral hedge checks)."""

import pytest

from arbscan.matching.loader import MappingLoadError, load_mapping
from arbscan.matching.schema import ContractRef, EventMapping, MappingConfig


class TestDeltaNeutralValidation:
    """Tests for delta-neutral hedge validation."""

    def test_valid_yes_no_hedge(self):
        """Test that YES/NO hedge is valid."""
        mapping = EventMapping(
            event_id="test_event",
            description="Test event",
            leg_a=ContractRef(venue="mock_a", contract_id="contract_1", outcome="YES"),
            leg_b=ContractRef(venue="mock_b", contract_id="contract_1", outcome="NO"),
        )

        # Should not raise
        assert mapping.leg_a.outcome == "YES"
        assert mapping.leg_b.outcome == "NO"

    def test_valid_no_yes_hedge(self):
        """Test that NO/YES hedge is valid."""
        mapping = EventMapping(
            event_id="test_event",
            description="Test event",
            leg_a=ContractRef(venue="mock_a", contract_id="contract_1", outcome="NO"),
            leg_b=ContractRef(venue="mock_b", contract_id="contract_1", outcome="YES"),
        )

        # Should not raise
        assert mapping.leg_a.outcome == "NO"
        assert mapping.leg_b.outcome == "YES"

    def test_invalid_yes_yes_same_outcome(self):
        """Test that YES/YES (same outcome) is rejected."""
        with pytest.raises(ValueError, match="must have opposite outcomes"):
            EventMapping(
                event_id="test_event",
                description="Test event",
                leg_a=ContractRef(
                    venue="mock_a", contract_id="contract_1", outcome="YES"
                ),
                leg_b=ContractRef(
                    venue="mock_b", contract_id="contract_1", outcome="YES"
                ),
            )

    def test_invalid_no_no_same_outcome(self):
        """Test that NO/NO (same outcome) is rejected."""
        with pytest.raises(ValueError, match="must have opposite outcomes"):
            EventMapping(
                event_id="test_event",
                description="Test event",
                leg_a=ContractRef(
                    venue="mock_a", contract_id="contract_1", outcome="NO"
                ),
                leg_b=ContractRef(
                    venue="mock_b", contract_id="contract_1", outcome="NO"
                ),
            )

    def test_invalid_same_venue(self):
        """Test that legs on the same venue are rejected."""
        with pytest.raises(ValueError, match="different venues"):
            EventMapping(
                event_id="test_event",
                description="Test event",
                leg_a=ContractRef(
                    venue="mock_a", contract_id="contract_1", outcome="YES"
                ),
                leg_b=ContractRef(
                    venue="mock_a", contract_id="contract_2", outcome="NO"
                ),
            )

    def test_outcome_case_normalization(self):
        """Test that outcome values are normalized to uppercase."""
        mapping = EventMapping(
            event_id="test_event",
            description="Test event",
            leg_a=ContractRef(venue="mock_a", contract_id="contract_1", outcome="yes"),
            leg_b=ContractRef(venue="mock_b", contract_id="contract_1", outcome="no"),
        )

        # Should be normalized to uppercase
        assert mapping.leg_a.outcome == "YES"
        assert mapping.leg_b.outcome == "NO"

    def test_invalid_outcome_value(self):
        """Test that invalid outcome values are rejected."""
        with pytest.raises(ValueError, match="Outcome must be YES or NO"):
            ContractRef(venue="mock_a", contract_id="contract_1", outcome="MAYBE")


class TestMappingConfigValidation:
    """Tests for full mapping configuration validation."""

    def test_valid_config(self):
        """Test that valid config is accepted."""
        config = MappingConfig(
            version="1.0",
            mappings=[
                EventMapping(
                    event_id="event_1",
                    leg_a=ContractRef(
                        venue="mock_a", contract_id="contract_1", outcome="YES"
                    ),
                    leg_b=ContractRef(
                        venue="mock_b", contract_id="contract_1", outcome="NO"
                    ),
                ),
                EventMapping(
                    event_id="event_2",
                    leg_a=ContractRef(
                        venue="mock_a", contract_id="contract_2", outcome="NO"
                    ),
                    leg_b=ContractRef(
                        venue="mock_b", contract_id="contract_2", outcome="YES"
                    ),
                ),
            ],
        )

        assert len(config.mappings) == 2

    def test_duplicate_event_ids_rejected(self):
        """Test that duplicate event IDs are rejected."""
        with pytest.raises(ValueError, match="Duplicate event_ids"):
            MappingConfig(
                version="1.0",
                mappings=[
                    EventMapping(
                        event_id="same_event",
                        leg_a=ContractRef(
                            venue="mock_a", contract_id="contract_1", outcome="YES"
                        ),
                        leg_b=ContractRef(
                            venue="mock_b", contract_id="contract_1", outcome="NO"
                        ),
                    ),
                    EventMapping(
                        event_id="same_event",  # Duplicate!
                        leg_a=ContractRef(
                            venue="mock_a", contract_id="contract_2", outcome="NO"
                        ),
                        leg_b=ContractRef(
                            venue="mock_b", contract_id="contract_2", outcome="YES"
                        ),
                    ),
                ],
            )

    def test_duplicate_contracts_rejected(self):
        """Test that reusing the same contract in multiple mappings is rejected."""
        with pytest.raises(ValueError, match="Contract used in multiple mappings"):
            MappingConfig(
                version="1.0",
                mappings=[
                    EventMapping(
                        event_id="event_1",
                        leg_a=ContractRef(
                            venue="mock_a", contract_id="contract_1", outcome="YES"
                        ),
                        leg_b=ContractRef(
                            venue="mock_b", contract_id="contract_2", outcome="NO"
                        ),
                    ),
                    EventMapping(
                        event_id="event_2",
                        leg_a=ContractRef(
                            venue="mock_a", contract_id="contract_1", outcome="NO"
                        ),  # Reused!
                        leg_b=ContractRef(
                            venue="mock_b", contract_id="contract_3", outcome="YES"
                        ),
                    ),
                ],
            )

    def test_polymarket_kalshi_mapping(self):
        """Test realistic Polymarket ↔ Kalshi mapping."""
        config = MappingConfig(
            version="1.0",
            mappings=[
                EventMapping(
                    event_id="sp500_yesP_noK",
                    description="S&P 500 close (YES on Polymarket, NO on Kalshi)",
                    leg_a=ContractRef(
                        venue="polymarket",
                        contract_id="0x1234567890abcdef",
                        outcome="YES",
                    ),
                    leg_b=ContractRef(
                        venue="kalshi", contract_id="INXD-24JAN01", outcome="NO"
                    ),
                ),
                EventMapping(
                    event_id="sp500_noP_yesK",
                    description="S&P 500 close (NO on Polymarket, YES on Kalshi)",
                    leg_a=ContractRef(
                        venue="polymarket",
                        contract_id="0xfedcba0987654321",
                        outcome="NO",
                    ),
                    leg_b=ContractRef(
                        venue="kalshi", contract_id="INXD-24JAN02", outcome="YES"
                    ),
                ),
            ],
        )

        assert len(config.mappings) == 2
        assert config.mappings[0].leg_a.venue == "polymarket"
        assert config.mappings[0].leg_b.venue == "kalshi"


class TestMappingLoader:
    """Tests for mapping file loader."""

    def test_load_valid_mapping_file(self, tmp_path):
        """Test loading a valid mapping file."""
        mapping_file = tmp_path / "test_mapping.yaml"
        mapping_file.write_text(
            """
version: "1.0"
mappings:
  - event_id: "test_event"
    description: "Test event"
    leg_a:
      venue: "mock_a"
      contract_id: "contract_1"
      outcome: "YES"
    leg_b:
      venue: "mock_b"
      contract_id: "contract_1"
      outcome: "NO"
"""
        )

        config = load_mapping(mapping_file)
        assert len(config.mappings) == 1
        assert config.mappings[0].event_id == "test_event"

    def test_load_invalid_same_outcome_rejected(self, tmp_path):
        """Test that loading a file with same-outcome legs fails."""
        mapping_file = tmp_path / "invalid_mapping.yaml"
        mapping_file.write_text(
            """
version: "1.0"
mappings:
  - event_id: "bad_event"
    leg_a:
      venue: "mock_a"
      contract_id: "contract_1"
      outcome: "YES"
    leg_b:
      venue: "mock_b"
      contract_id: "contract_1"
      outcome: "YES"
"""
        )

        with pytest.raises(MappingLoadError, match="validation failed"):
            load_mapping(mapping_file)

    def test_load_nonexistent_file(self):
        """Test that loading nonexistent file raises error."""
        with pytest.raises(MappingLoadError, match="not found"):
            load_mapping("nonexistent.yaml")
