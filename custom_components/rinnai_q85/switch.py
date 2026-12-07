"""Q85 one-touch hot water circulation."""
import asyncio
import json
import uuid
import paho.mqtt.client as mqtt
from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from . import DOMAIN, cycle_state

async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(Q85Cycle(coordinator, did) for did in coordinator.data)

class Q85Cycle(CoordinatorEntity, SwitchEntity):
    _attr_has_entity_name = True
    _attr_name = '一键循环'
    _attr_icon = 'mdi:water-sync'

    def __init__(self, coordinator, did):
        super().__init__(coordinator)
        self.did = did
        self._attr_unique_id = f'{did}_one_touch_cycle'
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, did)}, name='林内 Q85 壁挂炉', manufacturer='林内', model='RBS-**Q85系列')

    @property
    def available(self):
        device = self.coordinator.data.get(self.did, {})
        return super().available and device.get('online', False) and cycle_state(device.get('state', {})) is not None

    @property
    def is_on(self):
        return cycle_state(self.coordinator.data.get(self.did, {}).get('state', {}))

    async def async_turn_on(self, **kwargs):
        await self._set_cycle(True)

    async def async_turn_off(self, **kwargs):
        await self._set_cycle(False)

    async def _set_cycle(self, desired):
        async with self.coordinator.command_lock:
            client = self.coordinator.rinnai_client
            try:
                await self.coordinator.async_refresh()
                if not self.available:
                    raise HomeAssistantError('壁挂炉状态不可用')
                fresh = cycle_state(await client.state(self.did))
                if fresh is None:
                    raise HomeAssistantError('循环状态未知，未发送指令')
                if fresh == desired:
                    await self.coordinator.async_refresh()
                    return
                dev = self.coordinator.data[self.did]['device']
                await self.hass.async_add_executor_job(self._publish, dev)
                for _ in range(10):
                    await asyncio.sleep(1)
                    await self.coordinator.async_refresh()
                    if self.available and self.is_on == desired:
                        return
                raise HomeAssistantError('指令已发送，但未收到目标状态确认')
            except HomeAssistantError:
                raise
            except Exception as exc:
                raise HomeAssistantError('循环操作失败，请检查林内智家状态') from exc

    def _publish(self, dev):
        client = self.coordinator.rinnai_client
        mac, code, class_id = dev.get('mac'), dev.get('authCode'), dev.get('classID')
        if not all((mac, code, class_id)):
            raise HomeAssistantError('设备缺少控制信息')
        username = 'a:rinnai:SR:01:SR:' + client.username
        connection = mqtt.Client(client_id=username + ':' + uuid.uuid4().hex[:12])
        connection.username_pw_set(username, client.password_hash)
        connection.tls_set()
        try:
            connection.connect('mqtt.rinnai.com.cn', 8883, keepalive=30)
            connection.loop_start()
            msg = {'code': code, 'enl': [{'data': '31', 'id': 'temporaryCycleInsulationSetting'}], 'id': class_id, 'ptn': 'J00', 'sum': '1'}
            result = connection.publish(f'rinnai/SR/01/SR/{mac}/set/', json.dumps(msg), qos=1)
            result.wait_for_publish(timeout=10)
            if not result.is_published():
                raise HomeAssistantError('循环指令发送失败')
        finally:
            connection.disconnect()
            connection.loop_stop()
