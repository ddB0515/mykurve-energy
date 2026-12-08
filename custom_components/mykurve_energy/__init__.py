"""The MyKurve Energy integration."""

import asyncio
from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_API_TOKEN,
    CONF_PASSWORD,
    CONF_USERNAME,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.httpx_client import get_async_client

from mykurve import MyKurveApi
from .const import CONF_ACC_NUMBER, CONF_MFA_SECRET, CONF_TOKEN_EXPIRY, DOMAIN
from .coordinator import (
    MyKurveConsumptionCoordinator,
    MyKurveDashboardCoordinator,
    MyKurveData,
)
_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]

# Versions up to 1.4.2 saved the access token in the config entry.
_STORED_TOKEN_KEYS = (CONF_API_TOKEN, CONF_TOKEN_EXPIRY, CONF_ACC_NUMBER)

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up MyKurve Energy from a config entry."""

    # The token is kept in memory now, so remove the one an earlier version saved.
    if any(key in entry.data for key in _STORED_TOKEN_KEYS):
        hass.config_entries.async_update_entry(
            entry,
            data={k: v for k, v in entry.data.items() if k not in _STORED_TOKEN_KEYS},
        )

    auth = MyKurveAuth(hass, entry)
    dashboard = MyKurveDashboardCoordinator(hass, entry, auth)
    consumption = MyKurveConsumptionCoordinator(hass, entry, auth)

    # If MyKurve can't be reached, these raise ConfigEntryNotReady and Home Assistant
    # retries the setup later, instead of adding sensors that never update.
    await dashboard.async_config_entry_first_refresh()
    await consumption.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = MyKurveData(auth, dashboard, consumption)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok


class MyKurveAuth:
    """Logs in to MyKurve and keeps the access token in memory.

    The token is not saved: after a restart the integration logs in again.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        # Home Assistant's shared HTTP client. Without it the library opens a new
        # client for every request, which sets up TLS on the event loop.
        self.api = MyKurveApi(client=get_async_client(hass))
        self._entry = entry
        # Both coordinators can ask for a token at the same time; only log in once.
        self._lock = asyncio.Lock()
        self._token: str | None = None
        self._token_expiry: float = 0
        self._account_number: str | None = None

    async def _update_token(self) -> None:
        _LOGGER.debug("_update_token")
        username = self._entry.data[CONF_USERNAME]
        password = self._entry.data[CONF_PASSWORD]
        mfa_secret = self._entry.data.get(CONF_MFA_SECRET) or None
        token = await self.api.get_token(username, password, mfa_secret=mfa_secret)
        account = await self.api.get_accounts(token.access_token)
        expire_time = datetime.now().timestamp() + token.expires_in

        # Set together, and only after both requests worked.
        self._account_number = account.accounts[0].accountNumber
        self._token = token.access_token
        self._token_expiry = expire_time
        _LOGGER.debug("Token refreshed, expires at %s", expire_time)

    async def async_get_token_and_account(self) -> tuple[str, str]:
        """Return a valid access token and the account number it belongs to."""
        async with self._lock:
            # No token yet, or it has expired: log in.
            if self._token is None or self._token_expiry <= datetime.now().timestamp():
                await self._update_token()
            return self._token, self._account_number

    async def async_invalidate_token(self, token: str) -> None:
        """Forget a token Kurve rejected, so the next request logs in again."""
        async with self._lock:
            # The other coordinator may already have replaced it with a new one.
            if self._token != token:
                return
            _LOGGER.debug("MyKurve rejected the access token, logging in again")
            self._token = None
