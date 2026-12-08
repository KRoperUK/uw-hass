"""Tests for the Utility Warehouse binary sensors."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

import custom_components.utility_warehouse as uw_integration
from custom_components.utility_warehouse.binary_sensor import (
    BINARY_SENSOR_TYPES,
    UWBinarySensor,
)

from .conftest import make_uw_data

_COMPONENT_DIR = Path(uw_integration.__file__).parent


def _coordinator(data: Any, available: bool = True, failed: set[str] | None = None) -> MagicMock:
    coordinator = MagicMock()
    coordinator.data = data
    coordinator.available = available
    failed_resources = failed or set()
    coordinator.resource_available = lambda *keys: not failed_resources.intersection(keys)
    return coordinator


def _build(
    entry: Any,
    sensor_id: str,
    data: Any,
    available: bool = True,
    failed: set[str] | None = None,
) -> UWBinarySensor:
    return UWBinarySensor(
        _coordinator(data, available, failed),
        entry,
        sensor_id,
        BINARY_SENSOR_TYPES[sensor_id],
    )


def test_bill_overdue_is_on_when_overdue(mock_entry):
    assert _build(mock_entry, "bill_overdue", make_uw_data()).is_on is True


def test_bill_overdue_is_off_when_not_overdue(mock_entry):
    data = make_uw_data()
    data["bills"][0].status = SimpleNamespace(value="paid")

    assert _build(mock_entry, "bill_overdue", data).is_on is False


def test_bill_overdue_is_none_without_bills(mock_entry):
    data = make_uw_data()
    data["bills"] = []

    assert _build(mock_entry, "bill_overdue", data).is_on is None


def test_bill_overdue_uses_the_newest_bill(mock_entry):
    """Ordering in the API payload must not decide which bill is current."""
    data = make_uw_data()
    data["bills"] = [
        SimpleNamespace(bill_date=date(2026, 2, 1), status=SimpleNamespace(value="overdue")),
        SimpleNamespace(bill_date=date(2025, 12, 1), status=SimpleNamespace(value="paid")),
    ]

    assert _build(mock_entry, "bill_overdue", data).is_on is True


def test_smart_meter_is_on_when_any_meter_is_smart(mock_entry):
    assert _build(mock_entry, "smart_meter", make_uw_data()).is_on is True


def test_smart_meter_is_off_when_no_meter_is_smart(mock_entry):
    data = make_uw_data()
    for meter in data["meters"]:
        meter.is_smart = False

    assert _build(mock_entry, "smart_meter", data).is_on is False


def test_smart_meter_is_none_without_meters(mock_entry):
    data = make_uw_data()
    data["meters"] = []

    assert _build(mock_entry, "smart_meter", data).is_on is None


def test_is_on_is_none_without_data(mock_entry):
    for sensor_id in BINARY_SENSOR_TYPES:
        assert _build(mock_entry, sensor_id, None).is_on is None


def test_unknown_sensor_id_returns_none(mock_entry):
    sensor = UWBinarySensor(_coordinator(make_uw_data()), mock_entry, "unknown", {})

    assert sensor.is_on is None


def test_available_delegates_to_coordinator(mock_entry):
    assert _build(mock_entry, "bill_overdue", make_uw_data(), available=False).available is False
    assert _build(mock_entry, "bill_overdue", make_uw_data(), available=True).available is True


def test_binary_sensor_unavailable_when_its_resource_failed(mock_entry):
    assert _build(mock_entry, "bill_overdue", make_uw_data(), failed={"bills"}).available is False
    assert _build(mock_entry, "bill_overdue", make_uw_data(), failed={"tariff"}).available is True


def test_binary_sensor_available_without_resource_tracking(mock_entry):
    """Old coordinator doubles without resource_available still work."""
    coordinator = MagicMock()
    coordinator.data = make_uw_data()
    coordinator.available = True
    del coordinator.resource_available
    sensor = UWBinarySensor(
        coordinator, mock_entry, "bill_overdue", BINARY_SENSOR_TYPES["bill_overdue"]
    )
    assert sensor.available is True


def test_unique_id_and_device_class(mock_entry):
    sensor = _build(mock_entry, "bill_overdue", make_uw_data())

    assert sensor.unique_id == f"{mock_entry.unique_id}_bill_overdue"
    assert sensor.device_class is not None
    assert sensor.device_info is not None


@pytest.mark.parametrize("sensor_id", sorted(BINARY_SENSOR_TYPES))
def test_binary_sensor_has_distinct_translation_key(mock_entry, sensor_id):
    """Each binary sensor names itself via its own translation key (issue #49)."""
    sensor = _build(mock_entry, sensor_id, make_uw_data())

    assert sensor.has_entity_name is True
    assert sensor.translation_key == sensor_id


@pytest.mark.parametrize("translation_file", ["strings.json", "translations/en.json"])
def test_every_binary_sensor_has_a_translated_name(translation_file):
    """Every binary sensor id must have a name, in strings.json and en.json."""
    data = json.loads((_COMPONENT_DIR / translation_file).read_text())
    names = data["entity"]["binary_sensor"]

    assert set(names) == set(BINARY_SENSOR_TYPES)
    assert all(names[sensor_id].get("name") for sensor_id in BINARY_SENSOR_TYPES)
