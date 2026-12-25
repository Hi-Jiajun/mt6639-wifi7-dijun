# MT6639 Native EHT Hotspot

这是显式操作型实验模块，默认关闭。KernelSU 的“操作”按钮在空闲时启动独立 EHT 热点，在已有会话时执行 checked stop。模块支持 Xiaomi 15S Pro（`dijun` HyperOS 4）、Xiaomi Pad 7S Pro（`violin` HyperOS 3/4）与 Xiaomi Pad 7 Ultra（`jinghu` HyperOS 3/4），按 `compatibility.conf` 校验原厂 WLAN 驱动与 `framework-tethering.jar` 哈希，并支持无蜂窝平板纯本地局域网直连（`start-local` / `LocalHotspotState`）、`status-v4` 15 秒空闲快照刷新及跨重启过期会话核验归档（`reconcile`）。当前候选为 `v0.3.3`（`code 34`，补录 `jinghu` `OS4.0.6.0.XOXCNXM` 驱动哈希变体）与配套 UI 候选 `0.3.0`（`code 14`），未完成全部长稳验收，不是稳定日用档。最新版本、固定哈希及安装说明见[群友自测指南](../../docs/群友自测安装与使用指南-dijun-violin-jinghu.md)与[交付手册](../../docs/交付-MT6639候选安装与回滚-20261026.md)。已冻结的历史 ZIP 字节保持不变，本文后续说明不代表包内历史 README 已更新。

## 安装前

模块 ZIP 由 `tools/build_hotspot_module.sh` 从已验证候选构建，不能直接拿源码目录当可运行模块。构建器固定本机 hostapd、hostapd_cli、NativeTether DEX、按 ifindex 删除 helper 与 SoftAP profile DEX 的哈希，并排除 `local/`、`outputs/`、日志和密钥。

私有文件放在 `/data/adb/mt6639-hotspot/private/`，目录 0700、文件 0600、root所属：

- `ap.key`：独立热点口令，单行 8–63 个可打印 ASCII 字符。
- `reconnect.key`：原 LabNet-6G 口令，用于 6GHz AP profile 的上游验证/恢复。
- `reconnect-2g.key`：原 LabNet-2.4G 口令，仅由 5GHz AP profile 使用；缺失时 5GHz 候选会在无线操作前拒绝。

模块包和 Git 仓库都不包含这些密钥文件。缺少时 action 会拒绝启动；状态快照只公开
对应布尔 readiness，不公开口令内容。

## 前置条件

- Dijun 固定 fingerprint、原厂 WLAN ko 与模块版本锁通过。
- SELinux Enforcing；Permissive 下拒绝启动，避免把宽容窗口当成产品状态。
- KernelSU action 在 root/`u:r:ksu:s0` 执行。
- `mt6639-6g` 事务正常，`mt6639-hotspot` 不在 `disable/remove` 状态。
- 6GHz profile要求当前 STA 是 LabNet-6G/6135MHz。5GHz profile要求当前 STA 是 LabNet-2.4G/2412MHz、BSSID `02:00:00:02:73:1a`，避免重演固定6GHz STA上游把5GHz AP迁到6135MHz的冲突。

## 状态

工作目录为 `/data/adb/mt6639-hotspot`。每轮任务保存在 `/data/local/tmp/mt6639-native-ap-*`，停止后保留供审计。控制器会核对 runner PID、boot、配置状态、系统 Tethering 状态、`mtap0` 和恢复结果；单独出现 `TetheredState` 或 hostapd `ENABLED` 都不算完整成功。

当前仍保留同步审查待办中的异常恢复边界。异常终止、接口消失和跨 boot 争议状态必须 fail-closed，不应用“进程不在”清除 authority。系统热点 UI、IPv6/offload、客户端业务、宽带宽及长期稳定验收归 F07/F10。

模块会把 `idle/starting/active/stopping/unresolved/disabled`、频段、带宽和当前 boot ID 原子写入公开只读快照 `/data/misc/mt6639-hotspot/status`。该文件不含口令、SSID、PID、任务路径或命令，只供 LSPosed Settings 模块展示。开机 `service.sh` 在自动启动关闭时也会写入当前 boot 的 `idle/disabled` 初始状态，跨 boot 的旧快照会被 UI 判定为过期。

Settings 启动/停止使用其 app-private 目录 `/data/user/0/com.android.settings/files/mt6639-hotspot`，目录必须为 `system:system 0700`、label `system_app_data_file`。这里的 `1000` 是 `android.uid.system` shared UID，不是 Settings 包独占来源证明。Settings 只能提交 `schema=mt6639-hotspot-request-v1` 的固定请求；`request_worker.sh` 在 KSU 域把文件原子移入 root-private claim 目录，并校验 owner/gid/0600、boot、60 秒有效期和一次性 32 位 nonce。只支持 `start 6g/20/40/80/160/320`、`start 5g/20/40/80` 固定白名单与 `stop`，不解析任意命令、频段、宽度、路径或 shell 片段。5GHz 只有在当前真实上游为 LabNet-2.4G/2412MHz/指定 BSSID 时才在 UI 开放。非法队首文件会移入 root-private quarantine，不会阻塞后续合法 stop。请求结果写入 root-private 审计日志，实际状态仍只由现有 snapshot 与控制器的 checked terminal state 决定。

历史实现 v0.2.4（2026-10-26）整合了 5GHz/2.4GHz-STA 上游 profile、2.4GHz HE/非EHT SoftAP profile、分资源恢复和 `control.sh ... c02-24g` 一次性验收入口。C02 入口要求 Enforcing/KSU、模块 SHA、`reconnect.key` 私有权限、无 native session、无 `mtap0`、Tethering idle，再把固定的 framework profile runner 放进新任务目录；成功必须同时满足 2.4GHz/11ax BSS、action rc0 和 recovery rc0。它仍是同步一次性测试，不会伪装成持久 2.4GHz 热点。停止共享改为调用 `stopTetheringRequest` 并按 type/interface 请求匹配；Android 服务实现最终仍按 type 清理，因此同 type 请求并发仍需真机验证。恢复每次使用新的 root 私有 STA 检查目录，避免重复运行把已存在的验证目录误判为失败并触发重选。hostapd 需通过可执行文件路径与任务私有 `ap.conf` 匹配，并在能读到 starttime 时同时核验。只有 radio、Tethering、ApEHT 与监管域均安全时才允许 STA 重选。

历史实现 v0.2.5 / versionCode 13（2026-10-26）增加启动暂存事务的 fail-closed 清理。任务目录在 session 发布前如果复制、密钥落盘、权限设置、profile render/check 或 session 文件写入失败，控制器只删除本任务已知文件；存在未知文件、guardian/native PID 指纹或 session 仍引用该目录时拒绝递归清理并保留现场。该路径避免失败时遗留热点/上游 Wi-Fi 口令。

历史实现 v0.2.6 / versionCode 14（2026-10-26）增加 Settings 请求 worker 的 claimed 恢复。worker 在执行 `control.sh` 前为 claimed 请求写入 `.execute` intent；若进程在执行中死亡，下一次 worker 启动会把残留请求移入 rejected 并记录
`result=interrupted_claim`、`rc=255`，不会自动重放可能已执行的 start/C02。无 `.execute` 的残留同样保守隔离并保留文件。

netdev 删除改用静态 AArch64 helper 对保存的 ifindex 发 `NL80211_CMD_DEL_INTERFACE`，由 cfg80211/驱动正式销毁无线虚拟接口，不在最后一步按名称重新查找。helper 来源为 `native/netdev/delete_ifindex.c`，通过 netlink ACK 验证请求接受或目标 ifindex 已不存在；真机 SELinux、内核响应及错误路径仍需后续验证。

v0.2.6 是历史离线候选，当前候选为v0.2.9/code17；后续补齐了session归属、worker独占与首次安装WORK初始化。只通过 shell 语法、静态边界检查、暂存清理/claim 恢复故障夹具、打包检查和宿主恢复测试，未在 Android、SELinux Enforcing 或真实故障注入场景运行。5GHz profile 尚未真机验证，且当前缺少独立的 `reconnect-2g.key`；2.4GHz SoftAP 也尚未真机启动。手机已安装的是 v0.1.6，新候选仍未安装，因此不能宣称异常生命周期、5GHz EHT 或 C02 已验收。

## 命令

```sh
sh bin/control.sh /data/adb/modules/mt6639-hotspot status
sh bin/control.sh /data/adb/modules/mt6639-hotspot start [6g 20|40|80|160|320 | 5g 20|40|80]
sh bin/control.sh /data/adb/modules/mt6639-hotspot stop
sh bin/control.sh /data/adb/modules/mt6639-hotspot recover
sh bin/control.sh /data/adb/modules/mt6639-hotspot toggle
sh bin/control.sh /data/adb/modules/mt6639-hotspot c02-24g
sh bin/status_snapshot.sh /data/adb/modules/mt6639-hotspot init
```
