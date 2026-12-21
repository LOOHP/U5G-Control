"""U5G Control integration."""

from __future__ import annotations

from dataclasses import dataclass

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.storage import Store

from .api import U5GClient
from .const import (
    CONF_HOST,
    CONF_HOST_KEY,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    DOMAIN,
    PLATFORMS,
    SMS_STORE_KEY_PREFIX,
    SMS_STORE_VERSION,
)
from .coordinator import U5GCoordinator


@dataclass(slots=True)
class U5GRuntimeData:
    """Runtime objects for one modem config entry."""

    client: U5GClient
    coordinator: U5GCoordinator


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register the SMS action for U5G modem devices."""
    async def send_sms(call: ServiceCall) -> None:
        device = dr.async_get(hass).async_get(call.data["device_id"])
        if device is not None:
            for entry in hass.config_entries.async_entries(DOMAIN):
                if (
                    entry.entry_id not in device.config_entries
                    or entry.state is not ConfigEntryState.LOADED
                ):
                    continue
                coordinator = entry.runtime_data.coordinator
                if (DOMAIN, coordinator.modem_id) in device.identifiers:
                    await coordinator.async_send_sms(
                        call.data["recipient"], call.data["message"]
                    )
                    return
        raise HomeAssistantError("Select a loaded U5G modem hub")

    hass.services.async_register(
        DOMAIN,
        "send_sms",
        send_sms,
        schema=vol.Schema({
            vol.Required("device_id"): vol.All(str, vol.Length(min=1)),
            vol.Required("recipient"): vol.All(
                str, vol.Match(r"(?:\+[1-9][0-9]{6,14}|[0-9]{3,6})\Z")
            ),
            vol.Required("message"): vol.All(str, vol.Match(r"(?s).*\S")),
        }),
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up one physical U5G modem hub."""
    client = U5GClient(
        host=entry.data[CONF_HOST],
        port=entry.data[CONF_PORT],
        username=entry.data[CONF_USERNAME],
        password=entry.data[CONF_PASSWORD],
        host_key=entry.data[CONF_HOST_KEY],
    )
    modem_info = dict(entry.data.get("modem_info", {}))
    modem_id = str(entry.unique_id or modem_info.get("mac") or entry.entry_id)
    coordinator = U5GCoordinator(hass, entry, client, modem_id, modem_info)
    try:
        await coordinator.async_load()
        await coordinator.async_config_entry_first_refresh()
        _async_remove_retired_entities(hass, entry)

        entry.runtime_data = U5GRuntimeData(client, coordinator)
        entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
        await hass.config_entries.async_forward_entry_setups(
            entry, [Platform(platform) for platform in PLATFORMS]
        )
    except BaseException:
        await client.async_close()
        raise
    return True


def _async_remove_retired_entities(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Remove registry entries superseded by newer entities."""
    retired_suffixes = (
        ":hub:connection_mode",
        ":binary_sensor:sa_active",
        ":binary_sensor:nsa_active",
        ":sensor:roaming",
    )
    registry = er.async_get(hass)
    for entity in list(er.async_entries_for_config_entry(registry, entry.entry_id)):
        if entity.unique_id.endswith(retired_suffixes):
            registry.async_remove(entity.entity_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload one modem hub."""
    unloaded = await hass.config_entries.async_unload_platforms(
        entry, [Platform(platform) for platform in PLATFORMS]
    )
    if unloaded:
        await entry.runtime_data.client.async_close()
    return unloaded


async def async_remove_config_entry_device(
    hass: HomeAssistant,
    config_entry: ConfigEntry[U5GRuntimeData],
    device_entry: dr.AnyDeviceEntry,
) -> bool:
    """Forget an inactive SIM child when it is deleted from the device UI."""
    runtime = getattr(config_entry, "runtime_data", None)
    if runtime is None:
        return False

    coordinator = runtime.coordinator
    identifier_prefix = f"{coordinator.modem_id}:sim:"
    sim_id = next(
        (
            identifier.removeprefix(identifier_prefix)
            for domain, identifier in device_entry.identifiers
            if domain == DOMAIN and identifier.startswith(identifier_prefix)
        ),
        None,
    )
    if not sim_id or coordinator.is_active(sim_id):
        return False

    await coordinator.async_forget_profiles([sim_id])
    entity_registry = er.async_get(hass)
    for entity in list(
        er.async_entries_for_config_entry(entity_registry, config_entry.entry_id)
    ):
        if f":{sim_id}:" in entity.unique_id:
            entity_registry.async_remove(entity.entity_id)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove locally saved SMS when the modem entry is deleted."""
    await Store(
        hass, SMS_STORE_VERSION, f"{SMS_STORE_KEY_PREFIX}.{entry.entry_id}"
    ).async_remove()


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload after options change."""
    await hass.config_entries.async_reload(entry.entry_id)

