"""配置流程：添加 / 修改摄像头."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_HOST,
    CONF_MANUFACTURER,
    CONF_MODEL,
    CONF_NAME,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SERIAL,
    CONF_SNAPSHOT_URL,
    CONF_TYPE,
    CONF_URL,
    CONF_USERNAME,
    DEFAULT_NAME,
    DEFAULT_ONVIF_PORT,
    DOMAIN,
    TYPE_ONVIF,
    TYPE_RTSP,
)
from .onvif import OnvifCamera, OnvifError, url_with_credentials

_LOGGER = logging.getLogger(__name__)


async def _probe_rtsp(url: str) -> str | None:
    """用 ffprobe 校验 RTSP 地址，返回错误信息或 None."""
    cmd = [
        "ffprobe",
        "-hide_banner",
        "-loglevel",
        "error",
        "-rtsp_transport",
        "tcp",
        "-timeout",
        "8000000",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=codec_name",
        "-of",
        "csv=p=0",
        url,
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError:
        return "系统里找不到 ffprobe"
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=25)
    except TimeoutError:
        proc.kill()
        return "连接超时"
    if proc.returncode != 0 or not out.strip():
        return (err.decode(errors="replace") or "无法读取视频流").strip()[:200]
    return None


class EasyCamConfigFlow(ConfigFlow, domain=DOMAIN):
    """添加摄像头的向导."""

    VERSION = 1

    def __init__(self) -> None:
        self._rtsp_data: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """先选接入方式."""
        if user_input is not None:
            if user_input[CONF_TYPE] == TYPE_ONVIF:
                return await self.async_step_onvif()
            return await self.async_step_rtsp()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_TYPE, default=TYPE_RTSP): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[
                                selector.SelectOptionDict(
                                    value=TYPE_RTSP, label="RTSP 地址（最通用）"
                                ),
                                selector.SelectOptionDict(
                                    value=TYPE_ONVIF,
                                    label="ONVIF 摄像头（自动获取地址）",
                                ),
                            ],
                            mode=selector.SelectSelectorMode.LIST,
                        )
                    )
                }
            ),
        )

    async def async_step_rtsp(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """填写 RTSP 地址."""
        errors: dict[str, str] = {}
        placeholders = {"error_detail": ""}

        if user_input is not None:
            url: str = user_input[CONF_URL].strip()
            username = (user_input.get(CONF_USERNAME) or "").strip() or None
            password = user_input.get(CONF_PASSWORD) or None
            final_url = url_with_credentials(url, username, password)
            error = await _probe_rtsp(final_url)
            if error:
                errors["base"] = "cannot_connect"
                placeholders["error_detail"] = error
            else:
                await self.async_set_unique_id(url)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data={
                        CONF_TYPE: TYPE_RTSP,
                        CONF_NAME: user_input[CONF_NAME],
                        CONF_URL: final_url,
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                    },
                )
            self._rtsp_data = user_input

        defaults = self._rtsp_data or {}
        return self.async_show_form(
            step_id="rtsp",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME)
                    ): selector.TextSelector(),
                    vol.Required(
                        CONF_URL, default=defaults.get(CONF_URL, "rtsp://")
                    ): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.URL
                        )
                    ),
                    vol.Optional(
                        CONF_USERNAME, default=defaults.get(CONF_USERNAME, "")
                    ): selector.TextSelector(),
                    vol.Optional(CONF_PASSWORD, default=""): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD
                        )
                    ),
                }
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_onvif(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """填写 ONVIF 摄像头信息，自动取流地址."""
        errors: dict[str, str] = {}
        placeholders = {"error_detail": ""}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input.get(CONF_PORT) or DEFAULT_ONVIF_PORT)
            username = (user_input.get(CONF_USERNAME) or "").strip() or None
            password = user_input.get(CONF_PASSWORD) or None

            try:
                async with OnvifCamera(host, port, username, password) as cam:
                    info = await cam.async_get_device_info()
                    tokens = await cam.async_get_profiles()
                    stream_uri = await cam.async_get_stream_uri(tokens[0])
                    snapshot_uri = await cam.async_get_snapshot_uri(tokens[0])
            except OnvifError as err:
                errors["base"] = "cannot_connect"
                placeholders["error_detail"] = str(err)
            else:
                unique = info.get("SerialNumber") or f"{host}:{port}"
                await self.async_set_unique_id(f"onvif-{unique}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data={
                        CONF_TYPE: TYPE_ONVIF,
                        CONF_NAME: user_input[CONF_NAME],
                        CONF_URL: url_with_credentials(
                            stream_uri, username, password
                        ),
                        CONF_SNAPSHOT_URL: snapshot_uri,
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_MANUFACTURER: info.get("Manufacturer"),
                        CONF_MODEL: info.get("Model"),
                        CONF_SERIAL: info.get("SerialNumber"),
                    },
                )

        return self.async_show_form(
            step_id="onvif",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME, default=DEFAULT_NAME): selector.TextSelector(),
                    vol.Required(CONF_HOST, default="192.168.1.64"): selector.TextSelector(),
                    vol.Optional(
                        CONF_PORT, default=DEFAULT_ONVIF_PORT
                    ): selector.NumberSelector(
                        selector.NumberSelectorConfig(
                            min=1, max=65535, mode=selector.NumberSelectorMode.BOX
                        )
                    ),
                    vol.Optional(CONF_USERNAME, default="admin"): selector.TextSelector(),
                    vol.Optional(CONF_PASSWORD, default=""): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD
                        )
                    ),
                }
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return EasyCamOptionsFlow()


class EasyCamOptionsFlow(OptionsFlow):
    """修改已有摄像头的地址 / 账号."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self.config_entry
        errors: dict[str, str] = {}
        placeholders = {"error_detail": ""}

        if user_input is not None:
            data = dict(entry.data)
            username = (user_input.get(CONF_USERNAME) or "").strip() or None
            password = user_input.get(CONF_PASSWORD) or None
            data[CONF_NAME] = user_input[CONF_NAME]
            data[CONF_USERNAME] = username
            data[CONF_PASSWORD] = password

            if data.get(CONF_TYPE) == TYPE_ONVIF and user_input.get(CONF_HOST):
                host = user_input[CONF_HOST].strip()
                port = int(user_input.get(CONF_PORT) or DEFAULT_ONVIF_PORT)
                try:
                    async with OnvifCamera(host, port, username, password) as cam:
                        tokens = await cam.async_get_profiles()
                        stream_uri = await cam.async_get_stream_uri(tokens[0])
                        snapshot_uri = await cam.async_get_snapshot_uri(tokens[0])
                except OnvifError as err:
                    errors["base"] = "cannot_connect"
                    placeholders["error_detail"] = str(err)
                else:
                    data[CONF_HOST] = host
                    data[CONF_PORT] = port
                    data[CONF_URL] = url_with_credentials(
                        stream_uri, username, password
                    )
                    data[CONF_SNAPSHOT_URL] = snapshot_uri
            elif user_input.get(CONF_URL):
                url = user_input[CONF_URL].strip()
                final_url = url_with_credentials(url, username, password)
                error = await _probe_rtsp(final_url)
                if error:
                    errors["base"] = "cannot_connect"
                    placeholders["error_detail"] = error
                else:
                    data[CONF_URL] = final_url

            if not errors:
                self.hass.config_entries.async_update_entry(entry, data=data)
                self.hass.config_entries.async_schedule_reload(entry.entry_id)
                return self.async_create_entry(title="", data={})

        is_onvif = entry.data.get(CONF_TYPE) == TYPE_ONVIF
        fields: dict[Any, Any] = {
            vol.Required(
                CONF_NAME, default=entry.data.get(CONF_NAME, DEFAULT_NAME)
            ): selector.TextSelector(),
        }
        if is_onvif:
            fields[vol.Optional(
                CONF_HOST, default=entry.data.get(CONF_HOST, "")
            )] = selector.TextSelector()
            fields[vol.Optional(
                CONF_PORT, default=entry.data.get(CONF_PORT, DEFAULT_ONVIF_PORT)
            )] = selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1, max=65535, mode=selector.NumberSelectorMode.BOX
                )
            )
        else:
            fields[vol.Optional(
                CONF_URL, default=entry.data.get(CONF_URL, "")
            )] = selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
            )
        fields[vol.Optional(
            CONF_USERNAME, default=entry.data.get(CONF_USERNAME) or ""
        )] = selector.TextSelector()
        fields[vol.Optional(CONF_PASSWORD, default="")] = selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
        )

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(fields),
            errors=errors,
            description_placeholders=placeholders,
        )
