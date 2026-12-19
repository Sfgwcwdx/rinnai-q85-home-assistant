"""Rinnai Q85 cloud integration."""
import asyncio
import aiohttp
import hashlib
import logging
from datetime import timedelta
from homeassistant.const import CONF_USERNAME, CONF_PASSWORD, Platform
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .protocol import cycle_state

DOMAIN = 'rinnai_q85'
LOGGER = logging.getLogger(__name__)
BASE = 'https://iot.rinnai.com.cn/app'
ACCESS_KEY = 'A39C66706B83CCF0C0EE3CB23A39454D'

class RinnaiClient:
    def __init__(self, session, username, password):
        self.session = session
        self.username = username
        self.password_hash = hashlib.md5(password.encode()).hexdigest().upper()
        self.token = None

    async def request(self, endpoint, params=None, auth=True):
        try:
            return await self._request(endpoint, params, auth)
        except Exception as exc:
            if isinstance(exc, asyncio.TimeoutError):
                reason = '请求超时'
            elif isinstance(exc, aiohttp.ClientResponseError):
                kind = '认证或权限异常' if exc.status in (401, 403) else 'HTTP 错误'
                reason = f'{kind} {exc.status}'
            elif isinstance(exc, aiohttp.ClientConnectionError):
                reason = '网络连接失败 ' + type(exc).__name__
            elif isinstance(exc, json.JSONDecodeError):
                reason = '返回数据不是有效 JSON'
            elif isinstance(exc, ValueError) and str(exc).startswith('云端拒绝'):
                reason = str(exc)
            else:
                reason = '响应异常 ' + type(exc).__name__
            LOGGER.warning('Q85 %s %s', endpoint, reason)
            raise ValueError(f'{endpoint} {reason}') from None

    async def _request(self, endpoint, params, auth):
        async with asyncio.timeout(20):
            async with self.session.get(BASE + endpoint, params=params, headers={'Authorization': 'Basic ' + self.token} if auth else {}) as response:
                response.raise_for_status()
                result = await response.json(content_type=None)
        if result.get('success') is not True:
            code = str(result.get('code', result.get('errorCode', '')))
            safe = code if code.lstrip('-').isdigit() and len(code) <= 8 else '未知'
            raise ValueError(f'云端拒绝请求，业务码 {safe}')
        return result.get('data') or {}

    async def login(self):
        try:
            data = await self.request('/V1/login', {'username': self.username, 'password': self.password_hash, 'accessKey': ACCESS_KEY, 'appType': '2', 'appVersion': '3.9.0', 'identityLevel': '0'}, False)
        except ValueError as exc:
            raise PermissionError(f'登录失败 {exc}') from None
        self.token = data['token']

    async def devices(self):
        if not self.token:
            await self.login()
        return (await self.request('/V1/device/list')).get('list', [])

    async def state(self, device_id):
        return await self.request('/V1/device/processParameter', {'deviceId': device_id})

async def async_setup_entry(hass, entry):
    client = RinnaiClient(async_get_clientsession(hass), entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD])
    async def refresh():
        try:
            if not client.token:
                await client.login()
            try:
                devices = await client.devices()
            except ValueError as exc:
                if '云端拒绝' not in str(exc) and '认证或权限异常' not in str(exc):
                    raise
                LOGGER.warning('Q85 设备列表请求被拒绝，尝试重新登录一次')
                await client.login()
                devices = await client.devices()
            result = {}
            for device in devices:
                if device.get('deviceType') != '0F060001' or not device.get('id'):
                    continue
                did = device['id']
                if str(device.get('online')) != '1':
                    LOGGER.warning('Q85 %s', '林内云报告设备离线' if str(device.get('online')) == '0' else '云端在线字段缺失或异常')
                    result[did] = {'online': False, 'state': {}, 'device': device}
                else:
                    result[did] = {'online': True, 'state': await client.state(did), 'device': device}
            if not result:
                raise ValueError('未找到 Q85')
            return result
        except Exception as exc:
            detail = str(exc) if isinstance(exc, (ValueError, PermissionError)) and str(exc).startswith(('/V1/', '登录失败', '未找到 Q85')) else type(exc).__name__
            raise UpdateFailed(f'无法读取林内 Q85 状态，{detail}') from None
    coordinator = DataUpdateCoordinator(hass, logging.getLogger(__name__), name=DOMAIN, update_method=refresh, update_interval=timedelta(minutes=5))
    coordinator.rinnai_client = client
    coordinator.command_lock = asyncio.Lock()
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.SENSOR, Platform.SWITCH, Platform.NUMBER])
    return True

async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, [Platform.SENSOR, Platform.SWITCH, Platform.NUMBER]):
        hass.data[DOMAIN].pop(entry.entry_id)
        return True
    return False
