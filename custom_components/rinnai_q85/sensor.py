"""Q85 sensors: no control commands are exposed."""
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfTemperature
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers.device_registry import DeviceInfo
from . import DOMAIN

FIELDS = (('heatingTempSetting', '采暖设定温度'), ('hotWaterTempSetting', '热水设定温度'))

async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(Q85Temperature(coordinator, did, key, name) for did in coordinator.data for key, name in FIELDS)

class Q85Temperature(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator, did, key, name):
        super().__init__(coordinator)
        self.did, self.key = did, key
        self._attr_name = name
        self._attr_unique_id = f'{did}_{key}'
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, did)}, name='林内 Q85 壁挂炉', manufacturer='林内', model='RBS-**Q85系列')

    @property
    def available(self):
        return super().available and self.coordinator.data.get(self.did, {}).get('online', False)

    @property
    def native_value(self):
        value = self.coordinator.data.get(self.did, {}).get('state', {}).get(self.key)
        try:
            return int(value, 16) if isinstance(value, str) and len(value) == 2 else None
        except ValueError:
            return None
