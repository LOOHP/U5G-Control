# U5G Control for Home Assistant

An experimental Home Assistant custom integration for controlling radio modes and band preferences on Ubiquiti U5G-class cellular modems over local SSH.

## What it creates

Each configured physical modem is represented as a Home Assistant hub device. Every SIM observed in that modem becomes a persistent child device named from its SPN and the last four ICCID digits, for example `O2 [5244]`. Removing a SIM makes its entities unavailable without deleting its saved profile, reinserting it reactivates the same device.

The modem's normalized network MAC address is registered as a Home Assistant device connection, allowing the device registry to associate it with the same physical modem discovered by another integration such as UniFi.

The Primary SIM selector is available when the modem reports a valid primary slot, even with only one known SIM. Changing it updates the preferred slot, waits for that SIM to become ready, and then restores its saved radio policy. A separate Active SIM sensor reports the SIM actually in use, which may differ from the primary during automatic failover.

The modem hub also exposes mirrors of every per-SIM statistics sensor, including roaming, signal measurements, and component carriers. These hub entities automatically follow the currently active SIM, making dashboards and automations independent of SIM failover. The per-SIM Active binary sensor is intentionally not mirrored because the hub already exposes the Active SIM sensor.

By default, **SMS Inbox** saves up to 100 recent messages per modem across restarts and modem inbox clears. The sensor shows messages for the active SIM in its `messages` attribute. Inspect it under **Developer tools → States** or use it in a dashboard. Saving starts with messages the modem still reports. Message content is excluded from Recorder history and integration diagnostics, but saved messages can be included in Home Assistant backups.

Turn off **Save received SMS in Home Assistant** in the modem's **Configure** options to stop saving and show only the latest 20 messages still on the modem. Previously saved messages remain on disk and reappear if saving is turned back on. Removing the integration entry deletes its local archive.

**Allow sending SMS** is off by default for each modem. To send, enable it under the modem's **Configure** options and call `u5g_control.send_sms` with the modem hub, an international phone number or 3–6 digit carrier short code, and the message. Quote the recipient in YAML so it is passed as text. Carrier charges may apply. If the modem does not confirm submission, check before retrying to avoid duplicate messages.

Radio preferences are isolated per SIM. The first active SIM captures the modem baseline without changing its radio settings. Inserting a remembered SIM restores its saved policy. A later newly observed SIM starts from the captured baseline instead of inheriting the previously inserted SIM's masks.

Each supported SIM child exposes:

- **Enable LTE**, **Enable 5G SA**, and **Enable 5G NSA** switches. Use LTE and SA together for LTE fallback with NSA off. NSA requires LTE and is offered only when NSA bands are exposed.
- Separate switches for the LTE, SA, and NSA bands selected during setup.
- Carrier, mode, primary band, RSRP, RSRQ, and SINR sensors.
- Overall signal-bars and signal-percentage sensors using the modem's reported values.
- A calculated signal-quality sensor (0–100%) weighted from the active radio's RSRP (50%), SINR (30%), and RSRQ (20%), preferring 5G measurements when NR is connected.
- A roaming binary sensor which is on while roaming, off on the home network, and unavailable while disconnected.
- Up to three LTE and three 5G component-carrier sensors. Each carrier's band is the state and every statistic reported by the modem is exposed as an attribute. Unused carriers report `Not connected`.
- Separate download-bandwidth and upload-bandwidth sensors for every component carrier, normalized to MHz when the firmware reports bandwidth.
- Per-carrier LTE and NR RSSI sensors on Sierra Wireless EM9 modems. NR receive paths and their average are available as attributes when the modem reports them.
- NR carrier membership follows the later `AT!NRINFO?` snapshot, preventing stale `get-radio-status` records from briefly creating a carrier combination which never existed at one instant.
- Separate LTE and 5G RSRP, RSRQ, and SINR sensors.
- LTE measurements are suppressed in 5G SA, where the modem mirrors NR values into its generic fields, SINR values are rounded to one decimal place.
- LTE and 5G signal sensors report `Not connected` instead of `Unknown` when their radio is inactive.
- One per-SIM Mode sensor (`5G SA`, `5G NSA`, `5G`, `LTE`, or `Not connected`) in place of separate SA/NSA active binary sensors.
- Restore default and restore previous configuration buttons.

The four mode combinations map to:

| SA | NSA | Applied policy |
|---|---|---|
| Off | Off | LTE only |
| Off | On | LTE + NSA, with LTE fallback |
| On | Off | SA only |
| On | On | LTE + NR with SA and NSA allowed |

When SA or NSA is disabled, the integration preserves the user's selected bands but writes a hidden placeholder mask. The default placeholder is n79. Setup asks for the placeholder before band selection and removes it from the NR switch choices, so it cannot also be exposed as a toggle.

## Installation

### Manual

1. Copy `custom_components/u5g_control` into the Home Assistant `/config/custom_components/` directory.
2. Restart Home Assistant.
3. Open **Settings → Devices & services → Add integration**.
4. Search for **U5G Control**.
5. Enter the Device SSH credentials from UniFi Network.
6. Choose an unused NR band for the disabled-mode placeholder from the modem-populated `n1`, `n3`, etc. dropdown.
7. Choose which LTE, SA, and NSA bands should be exposed as switches. No switches are selected by default, and the placeholder band is excluded from the NR lists.

For the broadest band list in the setup screen, restore the modem's automatic radio preferences before adding the integration. The modem reports its current masks rather than a guaranteed immutable capability list, a modem already locked to one band may therefore initially expose only that band. The list can be expanded later through **Configure** after restoring automatic preferences.

### HACS custom repository

Once this folder is hosted in a Git repository, add its URL to HACS as an **Integration** custom repository and install **U5G Control**.

## UniFi prerequisites

- Enable Device SSH Authentication in UniFi Network.
- Home Assistant must be able to reach the U5G management IP locally.
- Use the device SSH username/password, not the console's root credentials.

## Reconfiguration

Open the integration entry and select **Configure** to:

- Add or remove exposed band switches.
- Change the disabled-mode placeholder band.
- Change the polling interval.
- Enable automatic policy reapplication after UniFi configuration drift.
- Forget inactive SIM profiles.

Inactive SIMs can also be deleted directly from their Home Assistant device page. The active SIM and modem hub cannot be deleted this way. Forgetting a SIM removes only its Home Assistant profile, reinserting it creates a fresh child device.

## Important limitations

- This uses undocumented Ubiquiti `uiwwand-ctl` behavior and may break after firmware updates.
- “NSA enabled” means NSA is permitted. The modem may remain LTE-only when no compatible EN-DC combination is available.
- On firmware which rejects empty NR masks, disabling a mode uses a configured placeholder band. Ensure that band is not deployed by the serving network.
- U5G models have different capabilities. NSA entities are only created when the modem reports NSA bands during setup.
- The first observed SSH host key is saved automatically and later changes are rejected. There is no interactive fingerprint-confirmation step because this integration is intended for locally managed modems.
- Changing radio preferences can interrupt cellular service. Maintain local management access.

## Privacy

The integration needs the full ICCID internally because `set-radio-pref` requires it. ICCIDs are stored only in Home Assistant's private storage and are never exposed as entity state. Child device identifiers use a SHA-256-derived value. Diagnostics redact ICCIDs, cell IDs, PCIs, and radio channel identifiers.
