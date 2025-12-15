"""Schema for mapping.yaml with strict validation."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class ContractRef(BaseModel):
    """Reference to a specific contract on a venue."""

    venue: str = Field(..., description="Platform/venue identifier (e.g., 'mock_a', 'polymarket')")
    contract_id: str = Field(..., description="Stable contract identifier on the venue")
    outcome: str = Field(..., description="Outcome side (YES/NO)")

    @field_validator("venue")
    @classmethod
    def validate_venue(cls, v: str) -> str:
        """Validate venue is known."""
        valid_venues = {"mock_a", "mock_b", "polymarket", "kalshi"}
        if v not in valid_venues:
            raise ValueError(f"Unknown venue: {v}. Valid venues: {valid_venues}")
        return v

    @field_validator("outcome")
    @classmethod
    def validate_outcome(cls, v: str) -> str:
        """Validate and normalize outcome to YES or NO."""
        v_upper = v.upper()
        if v_upper not in {"YES", "NO"}:
            raise ValueError(f"Outcome must be YES or NO, got: {v}")
        return v_upper


class EventMapping(BaseModel):
    """Mapping for a single cross-venue event."""

    event_id: str = Field(..., description="Canonical event identifier")
    leg_a: ContractRef = Field(..., description="First leg of the arbitrage")
    leg_b: ContractRef = Field(..., description="Second leg of the arbitrage")

    # Optional metadata
    description: str | None = Field(None, description="Human-readable event description")
    league: str | None = Field(None, description="League/category (e.g., 'NFL', 'Politics')")
    start_time: datetime | None = Field(None, description="Event start time")
    rule_fingerprint: str | None = Field(
        None, description="Hash of resolution rules to detect mismatches"
    )

    @field_validator("event_id")
    @classmethod
    def validate_event_id(cls, v: str) -> str:
        """Validate event_id is non-empty and reasonable."""
        if not v or not v.strip():
            raise ValueError("event_id cannot be empty")
        if len(v) > 255:
            raise ValueError("event_id too long (max 255 chars)")
        return v.strip()

    def model_post_init(self, __context: object) -> None:
        """Validate cross-leg consistency for delta-neutral hedges."""
        # Check that legs are on different venues
        if self.leg_a.venue == self.leg_b.venue:
            raise ValueError(
                f"Legs must be on different venues: {self.leg_a.venue} == {self.leg_b.venue}"
            )

        # For delta-neutral hedges, legs must have OPPOSITE outcomes
        # (YES on venue A + NO on venue B, or vice versa)
        # This ensures fixed payout regardless of which outcome occurs
        if self.leg_a.outcome == self.leg_b.outcome:
            raise ValueError(
                f"Legs must have opposite outcomes for delta-neutral hedge. "
                f"Got: {self.leg_a.outcome} on both legs. "
                f"Use YES/NO or NO/YES to create a hedge."
            )


class MappingConfig(BaseModel):
    """Root configuration for mapping.yaml."""

    version: str = Field(
        default="1.0", description="Schema version for forward compatibility"
    )
    mappings: list[EventMapping] = Field(..., description="List of event mappings")

    @field_validator("mappings")
    @classmethod
    def validate_unique_event_ids(cls, v: list[EventMapping]) -> list[EventMapping]:
        """Ensure event_ids are unique."""
        event_ids = [m.event_id for m in v]
        duplicates = [eid for eid in event_ids if event_ids.count(eid) > 1]
        if duplicates:
            raise ValueError(f"Duplicate event_ids found: {set(duplicates)}")
        return v

    @field_validator("mappings")
    @classmethod
    def validate_unique_contracts(cls, v: list[EventMapping]) -> list[EventMapping]:
        """Ensure no contract is used in multiple mappings."""
        contracts = []
        for mapping in v:
            contracts.append((mapping.leg_a.venue, mapping.leg_a.contract_id))
            contracts.append((mapping.leg_b.venue, mapping.leg_b.contract_id))

        duplicates = [c for c in contracts if contracts.count(c) > 1]
        if duplicates:
            raise ValueError(
                f"Contract used in multiple mappings: {set(duplicates)}"
            )
        return v
