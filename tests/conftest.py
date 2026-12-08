"""Fixtures for MyKurve Energy tests."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from mykurve import MyKurveApi


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load custom_components/ in every test."""
    yield


def make_dashboard(balance: float = 12.34, todays_cost: float = 1.05):
    """A dashboard with just the fields the sensors read."""
    return SimpleNamespace(
        lastMeterReading=1500.5,
        tariffHistory=SimpleNamespace(
            tariffInForceNow=SimpleNamespace(rate=0.25, standingCharge=0.782)
        ),
        combinedBalance=balance,
        todaysUsage=4.2,
        todaysUsageCost=todays_cost,
        valveStatus="Connected",
        emergencyCreditIsActive=False,
        isEmergencyCreditAvailable=True,
        emergencyCreditRemaining=5.0,
        emergencyCreditAllowance=5.0,
        creditThreshold=0.0,
        # Kurve's format, passed through as a string by the library.
        lastMeterReadingDate="2026-12-02T18:32:55+00:00",
        lastPayAmount=None,
        agedDebtAmount=0,
        paymentPlan=None,
    )


def make_consumption(cost: float = 22.0):
    """A consumption graph with just the fields the sensors read."""
    return SimpleNamespace(
        consumptionMeter=SimpleNamespace(
            totalPagedConsumptionValue=88.0,
            totalPagedConsumptionCost=cost,
        )
    )


@pytest.fixture
def mock_api():
    """Replace every MyKurve API call with a mock."""
    logins = 0

    async def get_token(*args, **kwargs):
        # A new token on every login, so tests can tell which one a request used.
        nonlocal logins
        logins += 1
        return SimpleNamespace(access_token=f"token-{logins}", expires_in=3600)

    with (
        patch.object(MyKurveApi, "get_token", AsyncMock(side_effect=get_token)) as get_token_mock,
        patch.object(
            MyKurveApi,
            "get_accounts",
            AsyncMock(
                return_value=SimpleNamespace(accounts=[SimpleNamespace(accountNumber="12345")])
            ),
        ),
        patch.object(
            MyKurveApi, "get_dashboard", AsyncMock(return_value=make_dashboard())
        ) as get_dashboard,
        patch.object(
            MyKurveApi,
            "get_consumption_graph",
            AsyncMock(return_value=make_consumption()),
        ) as get_consumption_graph,
    ):
        yield SimpleNamespace(
            get_token=get_token_mock,
            # A token to return once a test has replaced get_token's side effect.
            token=SimpleNamespace(access_token="token-retry", expires_in=3600),
            get_dashboard=get_dashboard,
            get_consumption_graph=get_consumption_graph,
        )
