"""Data update coordinators for MyKurve Energy.

One coordinator per API call, shared by all sensors that read from it. If an update
fails, the sensors show as unavailable and come back on the next successful poll.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import timedelta
import logging
from typing import TYPE_CHECKING, TypeVar

import httpx

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from mykurve.data_classes import ConsumptionGraph, Dashboard, TimeRange
from mykurve.exceptions import (
    AuthenticationFailed,
    MfaCodeRequired,
    MyKurveApiException,
    NotAuthenticated,
)

from .const import DOMAIN

if TYPE_CHECKING:
    from . import MyKurveAuth

_LOGGER = logging.getLogger(__name__)

UPDATE_INTERVAL = timedelta(minutes=5)
# Safety limit for one update, well inside the 5 minute interval. A token refresh
# (login, a second login for 2FA, account lookup) plus the data request can each be
# retried once by the mykurve library, so a slow but working API can take minutes.
UPDATE_TIMEOUT = 240

_DataT = TypeVar("_DataT")


class MyKurveCoordinator(DataUpdateCoordinator[_DataT]):
    """Base coordinator: gets a valid token, then fetches one kind of data."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        auth: MyKurveAuth,
        name: str,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {name}",
            update_interval=UPDATE_INTERVAL,
        )
        self._auth = auth
        self._api = auth.api

    async def _fetch(self, token: str, account_number: str) -> _DataT:
        raise NotImplementedError

    async def _async_update_data(self) -> _DataT:
        try:
            async with asyncio.timeout(UPDATE_TIMEOUT):
                token, account_number = await self._auth.async_get_token_and_account()
                try:
                    return await self._fetch(token, account_number)
                except NotAuthenticated:
                    # Kurve can reject a token before its expiry (e.g. after a
                    # password change). Log in again and retry once; a second
                    # rejection is reported as a failed update below.
                    await self._auth.async_invalidate_token(token)
                    token, account_number = await self._auth.async_get_token_and_account()
                    return await self._fetch(token, account_number)
        except (AuthenticationFailed, MfaCodeRequired) as err:
            raise UpdateFailed(f"MyKurve login failed, check your credentials: {err}") from err
        except TimeoutError as err:
            raise UpdateFailed("Timed out waiting for MyKurve") from err
        except (httpx.HTTPError, MyKurveApiException) as err:
            # The mykurve library raises ApiException for unexpected HTTP status codes
            # and for a failed login request. The data requests let httpx's own
            # connection and timeout errors through.
            raise UpdateFailed(f"Error talking to MyKurve: {err}") from err


class MyKurveDashboardCoordinator(MyKurveCoordinator[Dashboard]):
    """Fetches the account dashboard (meter reading, balance, today's usage)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, auth: MyKurveAuth) -> None:
        super().__init__(hass, entry, auth, "dashboard")

    async def _fetch(self, token: str, account_number: str) -> Dashboard:
        return await self._api.get_dashboard(token, account_number)


class MyKurveConsumptionCoordinator(MyKurveCoordinator[ConsumptionGraph]):
    """Fetches this month's consumption graph."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, auth: MyKurveAuth) -> None:
        super().__init__(hass, entry, auth, "monthly consumption")

    async def _fetch(self, token: str, account_number: str) -> ConsumptionGraph:
        return await self._api.get_consumption_graph(
            token, account_number, TimeRange.MONTH, 0
        )


@dataclass
class MyKurveData:
    """Everything stored per config entry."""

    auth: MyKurveAuth
    dashboard: MyKurveDashboardCoordinator
    consumption: MyKurveConsumptionCoordinator
