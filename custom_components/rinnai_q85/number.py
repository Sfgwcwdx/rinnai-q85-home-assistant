"""Independent Q85 setpoints for HA automations."""
import asyncio
import re

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN
from .switch import publish_setting


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        Q85Setpoint(coordinator, did, prefix, name, limits)
        for did in coordinator.data
        for prefix, name, limits in (
            ("heatingTemp", "采暖目标温度", (40, 80)),
            ("hotWaterTemp", "热水目标温度", (35, 60)),
        )
    )


class Q85Setpoint(CoordinatorEntity, NumberEntity):
    _attr_has_entity_name = True
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, did, prefix, name, limits):
        super().__init__(coordinator)
        self.did, self.prefix, self.limits = did, prefix, limits
        self.key = prefix + "Setting"
        self._attr_unique_id = f"{did}_{self.key}_target"
        self._attr_name = name
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, did)})

    def _reading(self):
        device = self.coordinator.data.get(self.did, {})
        state = device.get("state") or {}
        bounds = state.get(self.prefix + "Bound")
        value = state.get(self.key)
        if not device.get("online") or state.get("temperatureUnit") != "30":
            return None
        if not isinstance(bounds, str) or not re.fullmatch("[0-9A-Fa-f]{4}", bounds):
            return None
        if not isinstance(value, str) or not re.fullmatch("[0-9A-Fa-f]{2}", value):
            return None
        low = max(self.limits[0], int(bounds[2:], 16))
        high = min(self.limits[1], int(bounds[:2], 16))
        current = int(value, 16)
        return (low, high, current) if low <= current <= high else None

    @property
    def available(self):
        return super().available and self._reading() is not None

    @property
    def native_min_value(self):
        return (self._reading() or self.limits)[0]

    @property
    def native_max_value(self):
        return (self._reading() or self.limits)[1]

    @property
    def native_value(self):
        reading = self._reading()
        return reading[2] if reading else None

    async def async_set_native_value(self, value):
        async with self.coordinator.command_lock:
            await self.coordinator.async_refresh()
            if not self.available:
                raise HomeAssistantError("无法确认设备在线、温度或范围，未发送指令")
            low, high, current = self._reading()
            if not low <= value <= high or not float(value).is_integer():
                raise HomeAssistantError(f"请输入 {low} 至 {high} °C 之间的整数")
            if value == current:
                return
            try:
                await self.hass.async_add_executor_job(
                    publish_setting, self.coordinator.rinnai_client,
                    self.coordinator.data[self.did]["device"], self.key, f"{int(value):02X}",
                )
            except Exception as exc:
                raise HomeAssistantError("调温发送结果未知，请核实林内智家设定值") from exc
            for _ in range(5):
                await asyncio.sleep(2)
                await self.coordinator.async_refresh()
                if self.available and self.native_value == value:
                    return
            raise HomeAssistantError("未确认目标温度，请核实林内智家设定值")
