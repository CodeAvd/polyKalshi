"""Loader for mapping.yaml with validation."""

from pathlib import Path

import yaml
from pydantic import ValidationError

from arbscan.matching.schema import MappingConfig
from arbscan.observability.log import get_logger

logger = get_logger(__name__)


class MappingLoadError(Exception):
    """Error loading or validating mapping file."""

    pass


def load_mapping(path: str | Path) -> MappingConfig:
    """
    Load and validate mapping.yaml.

    Args:
        path: Path to mapping.yaml file

    Returns:
        Validated MappingConfig

    Raises:
        MappingLoadError: If file cannot be loaded or validation fails
    """
    path = Path(path)

    if not path.exists():
        raise MappingLoadError(f"Mapping file not found: {path}")

    try:
        with open(path) as f:
            data = yaml.safe_load(f)
    except Exception as e:
        raise MappingLoadError(f"Failed to parse YAML: {e}") from e

    if not data:
        raise MappingLoadError("Mapping file is empty")

    try:
        config = MappingConfig.model_validate(data)
        logger.info("mapping_loaded", path=str(path), count=len(config.mappings))
        return config
    except ValidationError as e:
        # Format validation errors nicely
        errors = []
        for error in e.errors():
            loc = " -> ".join(str(x) for x in error["loc"])
            msg = error["msg"]
            errors.append(f"{loc}: {msg}")

        error_msg = "Mapping validation failed:\n" + "\n".join(f"  - {e}" for e in errors)
        raise MappingLoadError(error_msg) from e


def mapping_to_dict(config: MappingConfig) -> dict[str, list[str]]:
    """
    Convert MappingConfig to simple dict format for ManualMatcher.

    This bridges the new schema to the existing matcher implementation.

    Args:
        config: Validated mapping configuration

    Returns:
        Dict mapping event_id -> list of market_ids
    """
    result: dict[str, list[str]] = {}

    for mapping in config.mappings:
        # Build market IDs in format: "venue:contract_id:outcome"
        market_id_a = f"{mapping.leg_a.venue}:{mapping.leg_a.contract_id}:{mapping.leg_a.outcome}"
        market_id_b = f"{mapping.leg_b.venue}:{mapping.leg_b.contract_id}:{mapping.leg_b.outcome}"

        result[mapping.event_id] = [market_id_a, market_id_b]

    return result
