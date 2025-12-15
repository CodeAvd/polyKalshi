"""Cross-market matching logic."""

from arbscan.matching.loader import MappingLoadError, load_mapping, mapping_to_dict
from arbscan.matching.manual_map import ManualMatcher
from arbscan.matching.schema import ContractRef, EventMapping, MappingConfig

__all__ = [
    "ManualMatcher",
    "MappingConfig",
    "EventMapping",
    "ContractRef",
    "load_mapping",
    "mapping_to_dict",
    "MappingLoadError",
]
