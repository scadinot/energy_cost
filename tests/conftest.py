"""Fixtures communes de la suite de tests Energy Cost."""
from __future__ import annotations

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energy_cost.const import DOMAIN


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Autorise le chargement des extensions personnalisées dans les tests."""
    yield


@pytest.fixture
def mock_entry() -> MockConfigEntry:
    """Entrée unique, sans sous-entrée ni option."""
    return MockConfigEntry(domain=DOMAIN, data={}, options={}, unique_id=DOMAIN)
