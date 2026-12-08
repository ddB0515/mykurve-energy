"""Tests for the setup form."""

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.mykurve_energy.const import CONF_MFA_SECRET, DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.translation import async_get_translations

from mykurve.exceptions import ApiException, AuthenticationFailed, MfaCodeRequired

USER_INPUT = {CONF_USERNAME: "user@example.com", CONF_PASSWORD: "secret"}


async def _submit(hass: HomeAssistant, user_input: dict):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {}
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input
    )


async def test_login_creates_entry(hass: HomeAssistant, mock_api) -> None:
    """A working login creates the entry with only what the user typed."""
    user_input = {**USER_INPUT, CONF_MFA_SECRET: "JBSWY3DPEHPK3PXP"}
    result = await _submit(hass, user_input)
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "MyKurve Energy: user@example.com"
    assert result["data"] == user_input
    assert mock_api.get_token.await_args_list[0].args == ("user@example.com", "secret")
    assert mock_api.get_token.await_args_list[0].kwargs == {
        "mfa_secret": "JBSWY3DPEHPK3PXP"
    }


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        # Wrong user name, password or 2FA code.
        (AuthenticationFailed("Login rejected: invalid_grant"), "invalid_auth"),
        # 2FA is on and no secret was entered.
        (MfaCodeRequired("Account requires a 2FA code"), "mfa_required"),
        # Kurve unreachable, or an unexpected status code such as 500.
        (ApiException("REQUEST [ get_token ] failed! err: timed out"), "cannot_connect"),
        (ValueError("anything else"), "unknown"),
    ],
)
async def test_login_errors(
    hass: HomeAssistant, mock_api, error: Exception, expected: str
) -> None:
    """Each login failure shows its own message, and a retry can still succeed."""
    mock_api.get_token.side_effect = error
    result = await _submit(hass, USER_INPUT)

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": expected}

    mock_api.get_token.side_effect = None
    mock_api.get_token.return_value = mock_api.token
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_same_account_twice_is_refused(hass: HomeAssistant, mock_api) -> None:
    """Setting up an account that is already configured aborts."""
    MockConfigEntry(
        domain=DOMAIN, data=USER_INPUT, unique_id=f"{DOMAIN}_user@example.com"
    ).add_to_hass(hass)

    result = await _submit(hass, USER_INPUT)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_form_texts_are_translated(hass: HomeAssistant) -> None:
    """Home Assistant finds a text for every field, error and abort reason.

    A custom integration's texts are only read from translations/en.json.
    """
    texts = await async_get_translations(hass, "en", "config", [DOMAIN])
    prefix = f"component.{DOMAIN}.config"

    for key in (
        "step.user.title",
        "step.user.data.username",
        "step.user.data.password",
        "step.user.data.mfa_secret",
        "step.user.data_description.mfa_secret",
        "error.cannot_connect",
        "error.invalid_auth",
        "error.mfa_required",
        "error.unknown",
        "abort.already_configured",
    ):
        text = texts.get(f"{prefix}.{key}")
        assert text, key
        # References to Home Assistant's own texts only work inside its repository.
        assert "[%key" not in text, key
