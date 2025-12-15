"""Schema v2.0 for mapping.yaml - stores both outcomes per venue."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class PolymarketVenue(BaseModel):
    """Polymarket venue with both token IDs."""

    token_id_yes: str = Field(..., description="Token ID for YES outcome")
    token_id_no: str = Field(..., description="Token ID for NO outcome")

    @field_validator("token_id_yes", "token_id_no")
    @classmethod
    def validate_token_id(cls, v: str) -> str:
        """Validate token ID is non-empty."""
        if not v or not v.strip():
            raise ValueError("Token ID cannot be empty")
        return v.strip()


class KalshiVenue(BaseModel):
    """Kalshi venue with ticker."""

    ticker: str = Field(..., description="Kalshi market ticker")
    yes_means: str = Field(
        default="YES",
        description="Sanity check: what YES means (to avoid inversion)",
    )

    @field_validator("ticker")
    @classmethod
    def validate_ticker(cls, v: str) -> str:
        """Validate ticker is non-empty."""
        if not v or not v.strip():
            raise ValueError("Ticker cannot be empty")
        return v.strip()


class OpinionVenue(BaseModel):
    """Opinion.trade venue with both token IDs."""

    token_id_yes: str = Field(..., description="Token ID for YES outcome")
    token_id_no: str = Field(..., description="Token ID for NO outcome")

    @field_validator("token_id_yes", "token_id_no")
    @classmethod
    def validate_token_id(cls, v: str) -> str:
        """Validate token ID is non-empty."""
        if not v or not v.strip():
            raise ValueError("Token ID cannot be empty")
        return v.strip()


class EventVenues(BaseModel):
    """All venues for a single event."""

    polymarket: PolymarketVenue | None = None
    kalshi: KalshiVenue | None = None
    opinion: OpinionVenue | None = None

    def model_post_init(self, __context: object) -> None:
        """Validate at least 2 venues are provided."""
        venue_count = sum(
            [
                self.polymarket is not None,
                self.kalshi is not None,
                self.opinion is not None,
            ]
        )
        if venue_count < 2:
            raise ValueError(
                f"Event must have at least 2 venues for arbitrage. Got {venue_count}"
            )


class EventMappingV2(BaseModel):
    """
    Mapping for a single cross-venue event (v2.0).

    This format stores BOTH outcomes per venue, allowing the engine
    to automatically evaluate both hedge directions:
    - YES(venue1) + NO(venue2)
    - NO(venue1) + YES(venue2)
    """

    event_id: str = Field(..., description="Canonical event identifier")
    description: str = Field(..., description="Human-readable event description")
    venues: EventVenues = Field(..., description="Venue-specific contract details")

    # Optional metadata
    time_to_close_min_minutes: int = Field(
        default=60,
        description="Minimum minutes to close (reject if closer)",
    )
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

    @field_validator("description")
    @classmethod
    def validate_description(cls, v: str) -> str:
        """Validate description is non-empty."""
        if not v or not v.strip():
            raise ValueError("description cannot be empty")
        return v.strip()

    @field_validator("time_to_close_min_minutes")
    @classmethod
    def validate_time_threshold(cls, v: int) -> int:
        """Validate time threshold is reasonable."""
        if v < 0:
            raise ValueError("time_to_close_min_minutes must be >= 0")
        if v > 525600:  # 1 year
            raise ValueError("time_to_close_min_minutes too large (max 1 year)")
        return v


class MappingConfigV2(BaseModel):
    """Root configuration for mapping.yaml v2.0."""

    version: str = Field(default="2.0", description="Schema version")
    mappings: list[EventMappingV2] = Field(..., description="List of event mappings")

    @field_validator("version")
    @classmethod
    def validate_version(cls, v: str) -> str:
        """Ensure version is 2.0."""
        if v != "2.0":
            raise ValueError(f"This schema requires version 2.0, got: {v}")
        return v

    @field_validator("mappings")
    @classmethod
    def validate_unique_event_ids(cls, v: list[EventMappingV2]) -> list[EventMappingV2]:
        """Ensure event_ids are unique."""
        event_ids = [m.event_id for m in v]
        duplicates = [eid for eid in event_ids if event_ids.count(eid) > 1]
        if duplicates:
            raise ValueError(f"Duplicate event_ids found: {set(duplicates)}")
        return v

    @field_validator("mappings")
    @classmethod
    def validate_unique_contracts(cls, v: list[EventMappingV2]) -> list[EventMappingV2]:
        """Ensure no contract is used in multiple mappings."""
        contracts = []
        for mapping in v:
            venues = mapping.venues

            if venues.polymarket:
                contracts.append(("polymarket", venues.polymarket.token_id_yes))
                contracts.append(("polymarket", venues.polymarket.token_id_no))

            if venues.kalshi:
                contracts.append(("kalshi", venues.kalshi.ticker))

            if venues.opinion:
                contracts.append(("opinion", venues.opinion.token_id_yes))
                contracts.append(("opinion", venues.opinion.token_id_no))

        duplicates = [c for c in contracts if contracts.count(c) > 1]
        if duplicates:
            raise ValueError(f"Contract used in multiple mappings: {set(duplicates)}")
        return v
