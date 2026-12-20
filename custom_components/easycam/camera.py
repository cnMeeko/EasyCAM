"""摄像头实体：把 RTSP 流接到 Home Assistant 的 camera 平台."""

from __future__ import annotations

import asyncio
import logging
import time

import aiohttp
from homeassistant.components.camera import Camera, CameraEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_MODEL,
    CONF_SNAPSHOT_URL,
    CONF_TYPE,
    CONF_USERNAME,
    DOMAIN,
    SNAPSHOT_CACHE_SECONDS,
    SNAPSHOT_TIMEOUT,
    TYPE_ONVIF,
)
from .onvif import url_with_credentials

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """添加一个摄像头实体（一个配置条目 = 一个设备）."""
    async_add_entities([EasyCamCamera(entry)])


class EasyCamCamera(Camera):
    """基于 RTSP 的摄像头."""

    _attr_supported_features = CameraEntityFeature.STREAM
    _attr_brand = "EasyCam"

    def __init__(self, entry: ConfigEntry) -> None:
        super().__init__()
        self.entry = entry
        data = entry.data
        self._attr_name = data.get("name")
        self._attr_unique_id = entry.entry_id
        self._stream_url: str = data["stream_url"]
        self._snapshot_url: str | None = data.get("snapshot_url")
        self._username: str | None = data.get("username")
        self._password: str | None = data.get("password")
        self._is_onvif = data.get("type") == TYPE_ONVIF
        self._manufacturer = data.get("manufacturer")
        self._model = data.get("model")
        self._serial = data.get("serial")

        self._lock = asyncio.Lock()
        self._last_image: bytes | None = None
        self._last_image_ts: float = 0.0

    # ---------- 设备信息 ----------
    @property
    def device_info(self) -> DeviceInfo:
        """让它在「设备」里显示成一个独立设备."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.entry.entry_id)},
            name=self.entry.data.get("name"),
            manufacturer=self._manufacturer or "EasyCam",
            model=self._model
            or ("ONVIF 摄像头" if self._is_onvif else "RTSP 摄像头"),
            serial_number=self._serial,
        )

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """把地址暴露出来，方便排错（不含密码）."""
        safe_url = self._stream_url
        if self._username:
            safe_url = safe_url.replace(
                f"{self._username}:{self._password or ''}@", ""
            )
        return {"stream_url": safe_url}

    # ---------- 视频流 ----------
    async def stream_source(self) -> str:
        """返回给 HA stream 组件转码用的源地址."""
        return self._stream_url

    # ---------- 抓图 ----------
    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        """截图：优先用摄像头自带抓图接口，失败则用 ffmpeg 取一帧."""
        now = time.monotonic()
        if (
            self._last_image is not None
            and now - self._last_image_ts < SNAPSHOT_CACHE_SECONDS
        ):
            return self._last_image

        async with self._lock:
            if self._snapshot_url:
                image = await self._async_http_snapshot()
                if image:
                    self._last_image = image
                    self._last_image_ts = time.monotonic()
                    return image

            image = await self._async_ffmpeg_snapshot(width, height)
            if image:
                self._last_image = image
                self._last_image_ts = time.monotonic()
            return image or self._last_image

    async def _async_http_snapshot(self) -> bytes | None:
        """直接抓摄像头 HTTP 抓图地址."""
        url = url_with_credentials(self._snapshot_url or "", self._username, self._password)
        try:
            async with aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=SNAPSHOT_TIMEOUT),
                auth=aiohttp.BasicAuth(self._username or "", self._password or "")
                if self._username
                else None,
            ) as session:
                async with session.get(url) as resp:
                    if resp.status != 200:
                        return None
                    data = await resp.read()
                    return data if data[:2] == b"\xff\xd8" else None
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            _LOGGER.debug("抓图接口失败，改用 ffmpeg: %s", err)
            return None

    async def _async_ffmpeg_snapshot(
        self, width: int | None, height: int | None
    ) -> bytes | None:
        """用 ffmpeg 从 RTSP 流里取一帧 JPEG."""
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-rtsp_transport",
            "tcp",
            "-timeout",
            "8000000",
            "-i",
            self._stream_url,
            "-frames:v",
            "1",
        ]
        if width or height:
            w = width or -2
            h = height or -2
            cmd += ["-vf", f"scale={w}:{h}"]
        cmd += ["-f", "image2pipe", "-vcodec", "mjpeg", "-"]

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError:
            _LOGGER.error("系统缺少 ffmpeg，无法抓图")
            return None

        try:
            out, err = await asyncio.wait_for(
                proc.communicate(), timeout=SNAPSHOT_TIMEOUT
            )
        except TimeoutError:
            proc.kill()
            _LOGGER.warning("抓图超时: %s", self._stream_url)
            return None

        if proc.returncode != 0 or not out:
            _LOGGER.debug(
                "抓图失败 rc=%s err=%s",
                proc.returncode,
                err.decode(errors="replace")[:200],
            )
            return None
        return out
