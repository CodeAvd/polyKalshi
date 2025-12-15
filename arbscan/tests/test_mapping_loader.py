"""Tests for mapping loader."""

import tempfile
from pathlib import Path

import pytest

from arbscan.matching.loader import MappingLoadError, load_mapping, mapping_to_dict


class TestMappingLoader:
    """Tests for mapping file loading."""

    def test_load_valid_mapping(self):
        """Load valid mapping file."""
        yaml_content = """
version: "1.0"
mappings:
  - event_id: "event_1"
    leg_a:
      venue: "mock_a"
      contract_id: "contract_1"
      outcome: "YES"
    leg_b:
      venue: "mock_b"
      contract_id: "contract_2"
      outcome: "YES"
    description: "Test event 1"
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            f.write(yaml_content)
            f.flush()
            path = Path(f.name)

        try:
            config = load_mapping(path)
            assert len(config.mappings) == 1
            assert config.mappings[0].event_id == "event_1"
            assert config.mappings[0].description == "Test event 1"
        finally:
            path.unlink()

    def test_file_not_found(self):
        """Non-existent file should raise error."""
        with pytest.raises(MappingLoadError, match="not found"):
            load_mapping("nonexistent.yaml")

    def test_invalid_yaml(self):
        """Invalid YAML should raise error."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            f.write("this is not: valid: yaml: :")
            f.flush()
            path = Path(f.name)

        try:
            with pytest.raises(MappingLoadError, match="Failed to parse YAML"):
                load_mapping(path)
        finally:
            path.unlink()

    def test_missing_required_field(self):
        """Missing required field should raise error."""
        yaml_content = """
version: "1.0"
mappings:
  - event_id: "event_1"
    leg_a:
      venue: "mock_a"
      contract_id: "contract_1"
      outcome: "YES"
    # Missing leg_b!
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            f.write(yaml_content)
            f.flush()
            path = Path(f.name)

        try:
            with pytest.raises(MappingLoadError, match="validation failed"):
                load_mapping(path)
        finally:
            path.unlink()

    def test_mapping_to_dict(self):
        """Convert MappingConfig to dict format."""
        yaml_content = """
version: "1.0"
mappings:
  - event_id: "event_1"
    leg_a:
      venue: "mock_a"
      contract_id: "c1"
      outcome: "YES"
    leg_b:
      venue: "mock_b"
      contract_id: "c2"
      outcome: "YES"
  - event_id: "event_2"
    leg_a:
      venue: "mock_a"
      contract_id: "c3"
      outcome: "NO"
    leg_b:
      venue: "mock_b"
      contract_id: "c4"
      outcome: "NO"
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            f.write(yaml_content)
            f.flush()
            path = Path(f.name)

        try:
            config = load_mapping(path)
            mapping_dict = mapping_to_dict(config)

            assert len(mapping_dict) == 2
            assert "event_1" in mapping_dict
            assert "event_2" in mapping_dict
            assert "mock_a:c1:YES" in mapping_dict["event_1"]
            assert "mock_b:c2:YES" in mapping_dict["event_1"]
        finally:
            path.unlink()
