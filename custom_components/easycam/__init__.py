"""EasyCam - 通过 RTSP / ONVIF 添加摄像头到 Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass, field

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import PLATFORMS

type EasyCamConfigEntry = ConfigEntry[EasyCamData]


@dataclass(slots=True)
class EasyCamData:
    """运行时数据：摄像头地址等信息."""

    name: str
    stream_url: str
    snapshot_url: str | None = None
    username: str | None = None
    password: str | None = None
    manufacturer: str | None = None
    model: str | None = None
    serial: str | None = None
    extra: dict = field(default_factory=dict)


async def async_setup_entry(hass: HomeAssistant, entry: EasyCamConfigEntry) -> bool:
    """建立配置条目."""
    data = entry.data
    entry.runtime_data = EasyCamData(
        name=data["name"],
        stream_url=data["stream_url"],
        snapshot_url=data.get("snapshot_url"),
        username=data.get("username"),
        password=data.get("password"),
        manufacturer=data.get("manufacturer"),
        model=data.get("model"),
        serial=data.get("serial"),
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EasyCamConfigEntry) -> bool:
    """卸载配置条目."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_reload_entry(hass: HomeAssistant, entry: EasyCamConfigEntry) -> None:
    """配置变化后重新加载."""
    await hass.config_entries.async_reload(entry.entry_id)
