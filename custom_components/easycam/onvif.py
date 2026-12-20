"""极简 ONVIF 客户端（只做取设备信息 / 取 RTSP 地址 / 取抓图地址）."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import os
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from urllib.parse import urlsplit

import aiohttp

NS_SOAP = "http://www.w3.org/2003/05/soap-envelope"
NS_WSSE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
NS_WSU = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd"
NS_TDS = "http://www.onvif.org/ver10/device/wsdl"
NS_TRT = "http://www.onvif.org/ver10/media/wsdl"
NS_TT = "http://www.onvif.org/ver10/schema"


class OnvifError(Exception):
    """ONVIF 通讯失败."""


def _security_header(username: str, password: str) -> str:
    nonce = os.urandom(16)
    created = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    digest = base64.b64encode(
        hashlib.sha1(nonce + created.encode() + password.encode()).digest()
    ).decode()
    nonce_b64 = base64.b64encode(nonce).decode()
    return (
        f'<s:Header><wsse:Security xmlns:wsse="{NS_WSSE}" '
        f'xmlns:wsu="{NS_WSU}" s:mustUnderstand="1">'
        f"<wsse:UsernameToken>"
        f"<wsse:Username>{username}</wsse:Username>"
        f'<wsse:Password Type="http://docs.oasis-open.org/wss/2004/01/'
        f'oasis-200401-wss-username-token-profile-1.0#PasswordDigest">{digest}</wsse:Password>'
        f'<wsse:Nonce EncodingType="http://docs.oasis-open.org/wss/2004/01/'
        f'oasis-200401-wss-soap-message-security-1.0#Base64Binary">{nonce_b64}</wsse:Nonce>'
        f"<wsu:Created>{created}</wsu:Created>"
        f"</wsse:UsernameToken></wsse:Security></s:Header>"
    )


def _envelope(body: str, username: str | None, password: str | None) -> str:
    header = _security_header(username, password or "") if username else ""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<s:Envelope xmlns:s="{NS_SOAP}" xmlns:tds="{NS_TDS}" '
        f'xmlns:trt="{NS_TRT}" xmlns:tt="{NS_TT}">{header}'
        f"<s:Body>{body}</s:Body></s:Envelope>"
    )


class OnvifCamera:
    """一个够用的 ONVIF 客户端."""

    def __init__(
        self,
        host: str,
        port: int,
        username: str | None = None,
        password: str | None = None,
        session: aiohttp.ClientSession | None = None,
        scheme: str = "http",
    ) -> None:
        self.host = host
        self.port = port
        self.username = username or None
        self.password = password or ""
        self._session = session
        self._own_session = session is None
        self.base = f"{scheme}://{host}:{port}"
        self.device_service = f"{self.base}/onvif/device_service"
        self.media_service: str | None = None

    async def __aenter__(self) -> OnvifCamera:
        if self._session is None:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=12)
            )
        return self

    async def __aexit__(self, *exc_info) -> None:
        if self._own_session and self._session is not None:
            await self._session.close()
            self._session = None

    async def _post(self, url: str, body: str) -> ET.Element:
        assert self._session is not None
        xml = _envelope(body, self.username, self.password)
        try:
            async with self._session.post(
                url,
                data=xml.encode(),
                headers={"Content-Type": 'application/soap+xml; charset=utf-8'},
            ) as resp:
                text = await resp.text()
                if resp.status != 200:
                    raise OnvifError(f"HTTP {resp.status}: {text[:200]}")
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise OnvifError(f"连接失败: {err}") from err

        try:
            root = ET.fromstring(text)
        except ET.ParseError as err:
            raise OnvifError(f"响应不是 XML: {text[:200]}") from err

        fault = root.find(f".//{{{NS_SOAP}}}Fault")
        if fault is not None:
            reason = fault.findtext(f".//{{{NS_SOAP}}}Text") or "Unknown fault"
            raise OnvifError(f"ONVIF 返回错误: {reason}")
        return root

    async def async_get_device_info(self) -> dict[str, str]:
        """读取厂商 / 型号 / 固件 / 序列号."""
        root = await self._post(
            self.device_service, "<tds:GetDeviceInformation/>"
        )
        info: dict[str, str] = {}
        node = root.find(f".//{{{NS_TDS}}}GetDeviceInformationResponse")
        if node is None:
            return info
        for key in (
            "Manufacturer",
            "Model",
            "FirmwareVersion",
            "SerialNumber",
            "HardwareId",
        ):
            value = node.findtext(f"{{{NS_TDS}}}{key}")
            if value:
                info[key] = value.strip()
        return info

    async def async_discover_media_service(self) -> str:
        """通过 GetCapabilities 找到媒体服务地址."""
        if self.media_service:
            return self.media_service
        root = await self._post(
            self.device_service,
            "<tds:GetCapabilities><tds:Category>Media</tds:Category></tds:GetCapabilities>",
        )
        media = root.find(f".//{{{NS_TT}}}Media")
        if media is not None:
            xaddr = media.findtext(f"{{{NS_TT}}}XAddr")
            if xaddr:
                self.media_service = xaddr.strip()
                return self.media_service
        # 兜底：按常见路径
        self.media_service = f"{self.base}/onvif/media_service"
        return self.media_service

    async def async_get_profiles(self) -> list[str]:
        """返回媒体配置(profile) token 列表."""
        media = await self.async_discover_media_service()
        root = await self._post(media, "<trt:GetProfiles/>")
        tokens = [
            node.get("token")
            for node in root.findall(f".//{{{NS_TRT}}}Profiles")
            if node.get("token")
        ]
        if not tokens:
            raise OnvifError("摄像头没有返回任何媒体配置(Profile)")
        return tokens

    async def async_get_stream_uri(self, token: str) -> str:
        """取 RTSP 播放地址."""
        media = await self.async_discover_media_service()
        body = (
            "<trt:GetStreamUri>"
            "<trt:StreamSetup>"
            "<tt:Stream>RTP-Unicast</tt:Stream>"
            "<tt:Transport><tt:Protocol>RTSP</tt:Protocol></tt:Transport>"
            "</trt:StreamSetup>"
            f"<trt:ProfileToken>{token}</trt:ProfileToken>"
            "</trt:GetStreamUri>"
        )
        root = await self._post(media, body)
        uri = root.findtext(
            f".//{{{NS_TRT}}}GetStreamUriResponse/"
            f"{{{NS_TRT}}}MediaUri/{{{NS_TT}}}Uri"
        )
        if not uri:
            raise OnvifError("摄像头没有返回 RTSP 地址")
        return uri.strip()

    async def async_get_snapshot_uri(self, token: str) -> str | None:
        """取抓图地址（部分摄像头不支持）."""
        media = await self.async_discover_media_service()
        body = (
            "<trt:GetSnapshotUri>"
            f"<trt:ProfileToken>{token}</trt:ProfileToken>"
            "</trt:GetSnapshotUri>"
        )
        try:
            root = await self._post(media, body)
        except OnvifError:
            return None
        uri = root.findtext(
            f".//{{{NS_TRT}}}GetSnapshotUriResponse/"
            f"{{{NS_TRT}}}MediaUri/{{{NS_TT}}}Uri"
        )
        return uri.strip() if uri else None


def url_with_credentials(url: str, username: str | None, password: str | None) -> str:
    """把账号密码塞进 RTSP 地址（ffmpeg 认这种写法）."""
    if not username:
        return url
    parts = urlsplit(url)
    if parts.username:
        return url
    netloc = f"{username}:{password or ''}@{parts.hostname}"
    if parts.port:
        netloc += f":{parts.port}"
    return parts._replace(netloc=netloc).geturl()
