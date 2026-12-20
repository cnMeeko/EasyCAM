# HACS

个人自用的 Home Assistant HACS 集成仓库，内置两个可独立安装的集成：**智能电动车管家（znddc）** 和 **EasyCam 摄像头（easycam）**。

在 HACS 中把本仓库添加为「自定义仓库（Integration）」后，即可在 HACS 集成列表里分别搜索到并安装这两个项目。

## 包含的集成

| 集成（domain） | 名称 | 作用 | 主要功能 |
| --- | --- | --- | --- |
| `znddc` | 智能电动车管家 | 接入 uqbike（znapi.uqbike.com）云端的智能电动车，在 Home Assistant 中查看车辆状态并远程控车 | 在线 / 已设防 / 行车状态；电压、电流、电量、剩余续航；今日里程、骑行时长、平均速度、近 7 天里程；GPS 定位追踪（自动把云端 GCJ-02 坐标转换为 WGS-84，可显示在开源 OpenStreetMap 地图上）；远程上锁、解锁、启动、寻车、鞍座开锁 |
| `easycam` | EasyCam 摄像头 | 接入支持 RTSP 或 ONVIF 的网络摄像头，在 Home Assistant 中查看实时视频流 | RTSP 视频流；ONVIF 发现与接入；视频快照；摄像头参数配置 |

## 目录结构

```
custom_components/
  znddc/      # 智能电动车管家（后端集成）
  easycam/    # EasyCam 摄像头（后端集成）
hacs.json     # HACS 仓库元信息
README.md     # 本说明
```

## 在 HACS 中添加本仓库

1. 打开 Home Assistant → **HACS** → **集成**；
2. 点击右上角 **⋮** 菜单 → **自定义仓库（Custom repositories）**；
3. 仓库地址填写：`https://github.com/cnMeeko/HACS`，类别选择 **Integration（集成）**，点击添加；
4. 回到 HACS 集成列表，分别搜索「智能电动车管家」或「EasyCam 摄像头」，点击安装；
5. 安装完成后重启 Home Assistant，再到 **设置 → 设备与服务 → 添加集成** 中按提示登录账号、选择车辆或添加摄像头。

## 手动安装（不经过 HACS）

把对应的集成目录复制到 Home Assistant 配置目录下的 `custom_components/`：

```
config/
  custom_components/
    znddc/
    easycam/
```

重启 Home Assistant 后，在「设置 → 设备与服务」中添加对应集成。

## 定位坐标说明

电动车云端接口返回的经纬度是 **GCJ-02（国测局火星坐标，高德 / 腾讯底图使用）**，而 Home Assistant 地图按 **WGS-84（GPS 原始坐标）** 渲染，两者在中国大陆会相差数百米。本集成在把位置交给 Home Assistant 地图前，已自动把 GCJ-02 转换为 WGS-84；逆地理地址反查仍使用云端原始 GCJ-02 坐标，与云端服务配套。实体属性中同时保留了 WGS-84 与原始 GCJ-02 经纬度，并附 OpenStreetMap 开源地图链接。

## 环境要求

- Home Assistant 2024.6.0 及以上版本；
- `znddc`：可访问电动车云端服务，使用原 App 绑定的手机号 / 邮箱和密码登录；
- `easycam`：摄像头与 Home Assistant 所在网络可达，支持 RTSP 或 ONVIF。
