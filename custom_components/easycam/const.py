"""常量定义."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "easycam"

PLATFORMS: Final = ["camera"]

CONF_NAME: Final = "name"
CONF_TYPE: Final = "type"
CONF_URL: Final = "stream_url"
CONF_HOST: Final = "host"
CONF_PORT: Final = "port"
CONF_USERNAME: Final = "username"
CONF_PASSWORD: Final = "password"
CONF_SNAPSHOT_URL: Final = "snapshot_url"
CONF_MANUFACTURER: Final = "manufacturer"
CONF_MODEL: Final = "model"
CONF_SERIAL: Final = "serial"

TYPE_RTSP: Final = "rtsp"
TYPE_ONVIF: Final = "onvif"

DEFAULT_ONVIF_PORT: Final = 80
DEFAULT_NAME: Final = "摄像头"

SNAPSHOT_TIMEOUT: Final = 15
SNAPSHOT_CACHE_SECONDS: Final = 2.0
