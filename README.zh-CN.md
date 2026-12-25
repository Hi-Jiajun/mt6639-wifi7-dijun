[English](README.md) | **简体中文**

# MT6639 / Xiaomi 15S Pro（`dijun`）与 Xiaomi Pad 7S Pro / 7 Ultra Wi-Fi 7 与蓝牙能力研究

[![CI 状态](https://github.com/Hi-Jiajun/mt6639-wifi7-dijun/actions/workflows/ci.yml/badge.svg)](https://github.com/Hi-Jiajun/mt6639-wifi7-dijun/actions/workflows/ci.yml) [![最新版本](https://img.shields.io/github/v/release/Hi-Jiajun/mt6639-wifi7-dijun?include_prereleases&label=%E7%89%88%E6%9C%AC)](https://github.com/Hi-Jiajun/mt6639-wifi7-dijun/releases) [![开源许可证：GPL-3.0](https://img.shields.io/badge/%E8%AE%B8%E5%8F%AF%E8%AF%81-GPL--3.0-23644C)](LICENSE) [![官方文档站](https://img.shields.io/badge/%E6%96%87%E6%A1%A3-PaeoniaOS_%E4%B8%AD%E6%96%87%E9%97%A8%E6%88%B7-D62846)](https://paeoniaos.com/zh/devices/xiaomi-dijun)

> **官方文档专题**：[Xiaomi 15S Pro（`dijun`）与 XRING O1 设备专题（PaeoniaOS 文档站）](https://paeoniaos.com/zh/devices/xiaomi-dijun)  
> **研究范围与合规边界**：这是一个**实验研究档案**，不是“全功能解锁完成”的日用发行版。本仓库提供只读巡检与取证工具、主机侧离线测试、原生夹具以及 KernelSU/LSPosed 辅助模块源码，不含提权链、原厂驱动/固件或校准数据。完整边界见 [`DISCLAIMER.md`](DISCLAIMER.md)。

---

## 1. 仓库内容结构

| 目录 | 内容 |
| :--- | :--- |
| [`tools/`](tools/) | 只读巡检、DUP/OFDMA/打孔取证、F01-F10 矩阵运行器、自测日志收集器构建、发布审计；依赖 Python 3 标准库 |
| [`tests/`](tests/) | 主机侧离线测试（`509` 项发现用例；在无 Android SDK/root/构件的标准 Linux 宿主于 `v0.3.2-pre` 实测 `449` 通过、`60` 按环境跳过、`0` 失败），含 C 夹具、Java LSPosed 夹具与 shell 契约测试 |
| [`native/`](native/) | 原生夹具源码：恢复事务、netdev、mlo-gate、hostapd、TWT 桥 |
| [`modules/`](modules/) | KernelSU / LSPosed 模块源码与可复现构建脚本 |
| [`docs/`](docs/README.md) | 精选研究记录 44 篇：能力台账、安装与测试指南、门禁分析、逐项验证与部署/构建说明 |
| [`release/`](release/) | 候选构件清单与校验值；构件本体在 [Releases](https://github.com/Hi-Jiajun/mt6639-wifi7-dijun/releases) |

---

## 2. 项目边界、实测结论与构件档案

本仓库记录 MT6639 在 Xiaomi 15S Pro（`dijun`）及小米平板 7S Pro（`violin`）/ 7 Ultra（`jinghu`）上跨 HyperOS 3（Linux 6.6 回退基线）与 HyperOS 4（Linux 6.18）的能力边界：哪些 6GHz / Wi-Fi 7 / EHT / 热点 / 蓝牙特性在特定固件版本和特定 AP 条件下真的跑通过，哪些只是属性声明，哪些被门禁或生命周期问题挡住。

历史上已在特定版本、独立 6GHz 网络中取得 6GHz / 320MHz EHT 双端关联和 ICMP 证据，并在 `jinghu`（HyperOS 3 / Enforcing）实测确认 6GHz 60 个信道注册与界面角标显示；重复回包、吞吐、冷启动恢复机制与长期稳定性尚未全部验收。属性或 PHY 速率不代表真实业务通过。

- `dijun-oneclick` 之类的外部 root / KernelSU 工具不是本项目的一部分；本项目只消费已经可用的 root 权限，不改提权链，不改 BL。
- 不打包 root 利用链、原厂驱动/固件、NVRAM、校准数据、AP/手机凭据或第三方未经许可的 APK 与脚本。
- 默认不注入固定虚假地区或无条件修改功率与校准。6GHz 模块默认采用 `auto` 自适应策略：若系统当前已在 6GHz 放行地区（如用户自行使用第三方国家码模块设为 `US`/`JP`/`TW` 等）则保留现状不覆盖，仅在 `CN`/`00` 基线时临时切换并在关闭时按原基线精确还原；亦可通过 `/data/adb/mt6639-6g/country.conf` 显式设为 `keep` 或指定两位国家码。
- 二进制构件（模块 ZIP、APK 以及其中第三方构建的 `hostapd`）只在 GitHub Release 发布，不进仓库树；仓库只保留可复现源码与构建脚本。

### 研究结论入口

- [群友自测安装与使用指南](docs/群友自测安装与使用指南-dijun-violin-jinghu.md)：适用范围、安装步骤、国家码设置与一键导出脱敏排障日志。
- [能力台账](docs/mt6639-plan/能力台账.md)：逐项登记已实现 / 已最小验证 / 已完整验收，以及未晋级原因。
- [范围-手机终端适用](docs/mt6639-plan/范围-手机终端适用-20261028.md)：适配范围与用例基线。
- [6GHz 门禁与生命周期](docs/分析-MT6639六GHz门禁与生命周期-20261022.md)、[全部监管表](docs/分析-MT6639全部监管表-20261022.md)、[信道禁用路径](docs/分析-MT6639信道禁用路径-20261022.md)、[OS4 新版兼容与动态状态卡](docs/研究-OS4新版兼容与模块状态卡-20261115.md)。
- [国家码来源与 force-country-code 生命周期](docs/研究-国家码来源与force-country-code生命周期-20261027.md)。
- [原生 EHT 热点与共享接线](docs/部署-MT6639-UI-LSPosed-20261023.md)、[热点模块生命周期与可复现构建](docs/验证-热点模块生命周期与构建-20261025.md)。
- [DUP 三点取证](docs/分析-DUP三点取证方案-20261028.md)、[F04 正式测试流程](docs/分析-F04正式测试流程-20261028.md)、[打孔 ABC 三段](docs/验证-打孔ABC三段-20261028.md)。
- [恢复判定器 T02A](docs/mt6639-plan/T02A-恢复判定器-20261023.md)、[T02B 进程与 WAL 骨架](docs/mt6639-plan/T02B-进程与WAL骨架-20261023.md)。

完整目录见 [docs/README.md](docs/README.md)。

### 数据脱敏约定

研究记录中的设备标识已统一替换，复现时请使用你自己的实验环境值：

- 手机序列号 -> `<PHONE_SERIAL>`，个人目录 -> `<HOME>`，会话 UUID -> `<UUID>`。
- MAC / BSSID -> `02:00:00:*` 文档地址（保留后两字节以便区分不同节点），IPv4 -> `198.51.100.0/24`、`203.0.113.0/24`（RFC 5737 文档用途网段）。
- 实验 AP 的 SSID 统一改为 `LabNet-*` / `LabMLO`。
- Java 包名 `com.hiliang.*` 是模块作者的代码命名空间，与位置信息无关。

### Release 构件

`v0.3.2-pre`（预发布，新增小米平板 7 Ultra `jinghu OS4.0.6.0.XOXCNXM` 离线 16 函数 ELF64 校验适配、PR #2-#8 双语/CI/DCO 合规回迁、路径剥离与 `strip` 后的静态 `hostapd`/`hostapd_cli` 以及随包第三方许可证与 LGPL-2.1 书面要约，非稳定版）包含以下独立构件与整合分发包（同时保留来自 `@xiatian410` [PR #1](https://github.com/Hi-Jiajun/mt6639-wifi7-dijun/pull/1) 的 OS4 兼容表、动态状态卡与 root `0700` 工作目录贡献）：

| 构件 | 说明 | SHA-256（同时见 `release/SHA256SUMS`） |
| --- | --- | --- |
| `mt6639-6g-v0.4.4.zip` | 6GHz 模块 `v0.4.4`（`27`） | `71dcf5e94180a884cb1b03d4bf39988488351de3ddce9ddf3cea322665b547e7` |
| `mt6639-hotspot-v0.3.3.zip` | 热点模块 `v0.3.3`（`34`） | `f196903a36df12676f69e0c558a469e32be3a815d613eac72722ebd90093748e` |
| `mt6639-bt-v0.2.2.zip` | 蓝牙模块 `v0.2.2`（`6`） | `2988f2c96fb7bec9594e6cfcd9b59d8ba6d807c1848baa8ef1a9137f3d56366f` |
| `mt6639-ui-lsposed-0.3.0.apk` | UI 增强模块 `0.3.0`（`14`） | `3bd8da0594c07975ed637b4c5a4baca40187a3bf4e69b908f3cbad1aba4ae483` |
| `mt6639-debug-collector-v0.1.2.zip` | 只读日志收集器 `v0.1.2`（`3`） | `181c930440b5ba0732f8207de02dae34a38dcae70c132c73b7be9a74140e2070` |
| `mt6639-aware-service-0.1.3.apk` | Aware 服务 `0.1.3`（`4`） | `42a75c62aa4dc00f310611eac74ccc7addf2e6ece4782287cf3c66fe410e86e7` |
| `mt6639-group-test-pack-20261225-v0.4.4.zip` | 自测整合包（先解压再逐个刷入内部模块与 APK） | `908ca018091d875ee68fce73a2da0572b1b0900b1c523e9d1b30be217dcdec64` |

这些是候选，不是“全功能可用”承诺：6GHz 模块在 Enforcing 生命周期、冷启动、长稳上仍有未完成项；热点模块默认关闭；Aware / 并发门禁只用于有界实验，不要在实验范围外启用。

---

## 3. 快速开始（主机侧离线验证）

```sh
# 主机侧离线测试（不需要真机）
python3 -m unittest discover -s tests -v

# 包解析器自测
python3 tools/summarize_icmp_pcap.py --self-test

# 只读巡检：--out 必须是尚不存在的新目录，ADB 路径必须是绝对路径
python3 tools/inspect_mt6639.py --adb /absolute/path/to/adb --serial YOUR_SERIAL --out /tmp/NEW_INSPECTION
```

测试会按环境自动 `skip`：缺少 `aapt2` / `javac` / Android SDK `android.jar`，或缺少本地已构建的模块构件时，对应用例会带原因跳过，不会伪装成通过。CI（[`.github/workflows/ci.yml`](.github/workflows/ci.yml)）会尽量补齐 Android 工具链后再跑一轮。

巡检工具不扫描、不切网、不改国家码、不挂载或加载驱动；每次调用有超时，失败/空输出保留具体状态。原始输出可能包含网络身份，摘要只保留派生信息。工具退出 0 表示完成采集/解析，不表示所有探针成功、6GHz 可用或恢复通过。

---

## 4. 上下游与关联仓库

- **PaeoniaOS BSP Wi-Fi 7 HAL 适配**：[`PaeoniaOS-Devices/xiaomi-xring-o1-bsp`](https://github.com/PaeoniaOS-Devices/xiaomi-xring-o1-bsp/tree/main/common/peripherals/wifi-hal-mt6639)（`common/peripherals/wifi-hal-mt6639/` OpenHarmony MT6639 6GHz / 320MHz 硬件适配层借鉴了本仓库监管表与固件门禁研究结论）。
- **Linux 6.18.32-4k / 6.18.67-4k LTS 内核补丁（`mt6639-r2`）**：[`Hi-Jiajun/xiaomi-xring-o1-kernel-modules`](https://github.com/Hi-Jiajun/xiaomi-xring-o1-kernel-modules/tree/main/kernel-patches/mt6639-r2)（`GPL-2.0-only` Gen4m MT6639 共存/netns 通知链/洁净卸载可移植补丁）与 [`PaeoniaOS-Devices/xiaomi-xring-o1-kernel`](https://github.com/PaeoniaOS-Devices/xiaomi-xring-o1-kernel)。
- **文档站与机型档案**：[`PaeoniaOS/docs`（Xiaomi 15S Pro / `dijun` 专题）](https://paeoniaos.com/zh/devices/xiaomi-dijun) 与 [`PaeoniaOS/devices`](https://github.com/PaeoniaOS/devices)。

---

## 5. 许可证与贡献边界

- **许可证**：本仓库自有代码与文档以 **GPL-3.0** 发布，全文见 [`LICENSE`](LICENSE)。Release 中的构件包含第三方组件（例如 BSD 许可的 `hostapd`），这些组件不因本仓库的 GPL 授权而改变许可；分发或再分发前请自行核对各组件的许可条款。商标、固件与驱动归属各自权利人。
- **贡献与免责声明**：见 [`DISCLAIMER.md`](DISCLAIMER.md) 与 [`CONTRIBUTING.md`](CONTRIBUTING.md)。提交前请确认没有真实设备标识、凭据、原厂固件或未授权第三方二进制。
