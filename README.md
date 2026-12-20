# EasyCam 摄像头 · Home Assistant 集成（HACS）

把支持 **RTSP** 或 **ONVIF** 的网络摄像头 / NVR 接入 Home Assistant，在 HA 里查看实时视频流与快照。本仓库仓库名 **EasyCAM**，对应的 HA 集成名为 **EasyCam 摄像头**。

> 本仓库只提供 EasyCam 摄像头这一个集成；电动车「智能电动车管家」请使用独立仓库 `https://github.com/cnMeeko/znddc`。HACS 规定一个仓库只能管理一个集成，因此两个项目分别放在两个仓库中。

## 功能

- **RTSP 接入**：直接填写已知的 RTSP 播放地址，可选填写用户名、密码。
- **ONVIF 接入**：填写摄像头 IP、ONVIF 端口和 ONVIF 账号，集成自动获取 RTSP 地址以及设备厂商、型号、序列号等信息。
- **摄像头实体**：在 Home Assistant 中提供支持视频流（stream）的摄像头实体，并可抓取快照。
- **连接校验**：保存配置前会实际连接一次（ffprobe）确认地址可用；在集成选项里可以修改地址、端口或账号密码，留空表示不改密码。

## 安装

### 方式一：HACS 自定义仓库

1. HACS → 右上角菜单 → **自定义仓库（Custom repositories）**；
2. 仓库地址填写 `https://github.com/cnMeeko/EasyCAM`，类别选择 **Integration（集成）**；
3. 在 HACS 集成列表搜索「EasyCam 摄像头」安装，重启 Home Assistant；
4. 进入 **设置 → 设备与服务 → 添加集成**，搜索「EasyCam 摄像头」。

### 方式二：手动安装

把 `custom_components/easycam` 整个目录复制到 HA 配置目录的 `custom_components/` 下：

```
/config/custom_components/easycam/
├── __init__.py
├── camera.py
├── config_flow.py
├── const.py
├── manifest.json
├── onvif.py
├── strings.json
├── brand/icon.png
├── brand/icon@2x.png
└── translations/
```

重启 Home Assistant 后再添加集成。

## 配置项

### RTSP

| 项目 | 说明 |
| --- | --- |
| 名称 | 摄像头在 HA 中的显示名称 |
| RTSP 地址 | 例如 `rtsp://192.168.1.64:554/stream1` |
| 用户名 / 密码（可选） | 地址需要鉴权时填写 |

### ONVIF

| 项目 | 说明 |
| --- | --- |
| 名称 | 摄像头显示名称 |
| IP 地址 | 摄像头或 NVR 的局域网 IP |
| ONVIF 端口 | 默认 80 |
| 用户名 / 密码 | ONVIF 登录账号 |

## 目录结构

```
EasyCAM/
├── custom_components/easycam/   # 集成本体
├── hacs.json                   # HACS 元数据
└── README.md
```

## 环境要求

- Home Assistant 2024.6.0 及以上版本；
- 摄像头与 Home Assistant 所在网络可达；
- 依赖 HA 内置 `stream` 组件播放视频流。

## 版本

- 1.0.1：整理为独立 HACS 仓库，仓库名 EasyCAM，补充文档与问题跟踪链接。