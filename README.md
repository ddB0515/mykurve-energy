# MyKurve Energy for Home Assistant

## Installation

Add this repository to HACS as a custom repository (category: Integration),
install **MyKurve Energy**, then restart Home Assistant. Add the integration from
Settings → Devices & services.

## Configuration

During setup you'll be asked for your MyKurve username and password. If your
MyKurve account has 2FA enabled, also provide the 2FA secret (the base32 code
shown when you set up 2FA on mykurve.com, not a one-time code) in the
"2FA secret" field — the integration generates codes from it automatically on
every login/token refresh. Leave it blank if your account doesn't use 2FA.

Home Assistant stores the password and the 2FA secret as plain text in its
configuration (`.storage/core.config_entries`), like other integrations that log in
with a password. Anyone who can read your Home Assistant files or an unencrypted
backup can read them, so keep backups encrypted. The access token is kept in
memory only; the integration logs in again after a restart.

## Sensors

From the MyKurve dashboard:

- Energy usage kWh (meter reading, for the Energy dashboard)
- Energy price usage (unit rate)
- Remaining balance
- Today's usage and Today's usage cost
- Valve status (as reported by MyKurve, e.g. `Connected`)
- Emergency credit active and Emergency credit available (on/off)
- Emergency credit remaining and Emergency credit allowance
- Credit threshold
- Last meter reading (time)
- Standing charge (GBP per day)
- Last payment, Debt amount and Payment plan: disabled by default because most
  accounts don't use them. Enable them from the device page if you need them.

From the monthly consumption graph:

- Monthly usage and Monthly usage cost

## Updates and errors

The sensors update every 5 minutes, using two requests to MyKurve: one for the
dashboard sensors and one for the monthly usage sensors.

If MyKurve is slow or unreachable, the affected sensors show as unavailable and
come back by themselves on the next successful update. If MyKurve can't be reached
when Home Assistant starts, the integration keeps retrying setup in the background,
so you don't need to reload it.

## Development

Tests use `pytest-homeassistant-custom-component` and need Linux, macOS or WSL
(Home Assistant doesn't run on Windows):

```bash
pip install -r requirements.test.txt mykurve
pytest
```
