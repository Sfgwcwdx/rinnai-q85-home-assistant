"""Configuration flow for the Rinnai Q85 integration."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from . import RinnaiClient

class Q85Flow(config_entries.ConfigFlow, domain="rinnai_q85"):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_USERNAME])
            self._abort_if_unique_id_configured()
            try:
                client = RinnaiClient(async_get_clientsession(self.hass), user_input[CONF_USERNAME], user_input[CONF_PASSWORD])
                devices = await client.devices()
                if not any(d.get('deviceType') == '0F060001' for d in devices):
                    errors['base'] = 'no_device'
                else:
                    return self.async_create_entry(title='林内 Q85', data=user_input)
            except PermissionError:
                errors['base'] = 'invalid_auth'
            except Exception:
                errors['base'] = 'cannot_connect'
        return self.async_show_form(step_id='user', data_schema=vol.Schema({vol.Required(CONF_USERNAME): str, vol.Required(CONF_PASSWORD): str}), errors=errors)
