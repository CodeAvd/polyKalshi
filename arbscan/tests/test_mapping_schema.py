"""Tests for mapping schema validation."""

import pytest
from pydantic import ValidationError

from arbscan.matching.schema import ContractRef, EventMapping, MappingConfig


class TestContractRef:
    """Tests for ContractRef validation."""

    def test_valid_contract_ref(self):
        """Valid contract reference should pass."""
        ref = ContractRef(venue="mock_a", contract_id="contract_123", outcome="YES")
        assert ref.venue == "mock_a"
        assert ref.contract_id == "contract_123"
        assert ref.outcome == "YES"

    def test_unknown_venue(self):
        """Unknown venue should raise error."""
        with pytest.raises(ValidationError, match="Unknown venue"):
            ContractRef(venue="unknown_venue", contract_id="123", outcome="YES")

    def test_invalid_outcome(self):
        """Invalid outcome should raise error."""
        with pytest.raises(ValidationError, match="Outcome must be YES or NO"):
            ContractRef(venue="mock_a", contract_id="123", outcome="MAYBE")

    def test_outcome_case_normalization(self):
        """Outcome should be normalized to uppercase."""
        ref = ContractRef(venue="mock_a", contract_id="123", outcome="yes")
        assert ref.outcome == "YES"


class TestEventMapping:
    """Tests for EventMapping validation."""

    def test_valid_mapping(self):
        """Valid event mapping should pass with opposite outcomes."""
        mapping = EventMapping(
            event_id="event_1",
            leg_a=ContractRef(venue="mock_a", contract_id="c1", outcome="YES"),
            leg_b=ContractRef(venue="mock_b", contract_id="c2", outcome="NO"),
            description="Test event",
        )
        assert mapping.event_id == "event_1"
        assert mapping.description == "Test event"

    def test_empty_event_id(self):
        """Empty event_id should raise error."""
        with pytest.raises(ValidationError, match="event_id cannot be empty"):
            EventMapping(
                event_id="",
                leg_a=ContractRef(venue="mock_a", contract_id="c1", outcome="YES"),
                leg_b=ContractRef(venue="mock_b", contract_id="c2", outcome="NO"),
            )

    def test_same_venue_legs(self):
        """Legs on same venue should raise error."""
        with pytest.raises(ValidationError, match="Legs must be on different venues"):
            EventMapping(
                event_id="event_1",
                leg_a=ContractRef(venue="mock_a", contract_id="c1", outcome="YES"),
                leg_b=ContractRef(venue="mock_a", contract_id="c2", outcome="NO"),
            )

    def test_same_outcome_legs(self):
        """Legs with same outcome should raise error (need opposite for hedge)."""
        with pytest.raises(ValidationError, match="opposite outcomes"):
            EventMapping(
                event_id="event_1",
                leg_a=ContractRef(venue="mock_a", contract_id="c1", outcome="YES"),
                leg_b=ContractRef(venue="mock_b", contract_id="c2", outcome="YES"),
            )


class TestMappingConfig:
    """Tests for MappingConfig validation."""

    def test_valid_config(self):
        """Valid mapping config should pass with opposite outcomes."""
        config = MappingConfig(
            mappings=[
                EventMapping(
                    event_id="event_1",
                    leg_a=ContractRef(venue="mock_a", contract_id="c1", outcome="YES"),
                    leg_b=ContractRef(venue="mock_b", contract_id="c2", outcome="NO"),
                ),
                EventMapping(
                    event_id="event_2",
                    leg_a=ContractRef(venue="mock_a", contract_id="c3", outcome="NO"),
                    leg_b=ContractRef(venue="mock_b", contract_id="c4", outcome="YES"),
                ),
            ]
        )
        assert len(config.mappings) == 2

    def test_duplicate_event_ids(self):
        """Duplicate event_ids should raise error."""
        with pytest.raises(ValidationError, match="Duplicate event_ids"):
            MappingConfig(
                mappings=[
                    EventMapping(
                        event_id="event_1",
                        leg_a=ContractRef(venue="mock_a", contract_id="c1", outcome="YES"),
                        leg_b=ContractRef(venue="mock_b", contract_id="c2", outcome="NO"),
                    ),
                    EventMapping(
                        event_id="event_1",  # Duplicate!
                        leg_a=ContractRef(venue="mock_a", contract_id="c3", outcome="NO"),
                        leg_b=ContractRef(venue="mock_b", contract_id="c4", outcome="YES"),
                    ),
                ]
            )

    def test_duplicate_contracts(self):
        """Same contract in multiple mappings should raise error."""
        with pytest.raises(ValidationError, match="Contract used in multiple mappings"):
            MappingConfig(
                mappings=[
                    EventMapping(
                        event_id="event_1",
                        leg_a=ContractRef(venue="mock_a", contract_id="c1", outcome="YES"),
                        leg_b=ContractRef(venue="mock_b", contract_id="c2", outcome="NO"),
                    ),
                    EventMapping(
                        event_id="event_2",
                        leg_a=ContractRef(venue="mock_a", contract_id="c1", outcome="NO"),  # Reused!
                        leg_b=ContractRef(venue="mock_b", contract_id="c4", outcome="YES"),
                    ),
                ]
            )
