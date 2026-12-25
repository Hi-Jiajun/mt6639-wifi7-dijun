**English** | [简体中文](README.zh-CN.md)

# MT6639 / Xiaomi 15S Pro (`dijun`) & Xiaomi Pad 7S Pro / 7 Ultra Wi-Fi 7 & Bluetooth Research Archive

[![CI](https://github.com/Hi-Jiajun/mt6639-wifi7-dijun/actions/workflows/ci.yml/badge.svg)](https://github.com/Hi-Jiajun/mt6639-wifi7-dijun/actions/workflows/ci.yml) [![Latest Release](https://img.shields.io/github/v/release/Hi-Jiajun/mt6639-wifi7-dijun?include_prereleases&label=Release)](https://github.com/Hi-Jiajun/mt6639-wifi7-dijun/releases) [![License: GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-23644C)](LICENSE) [![Docs Portal](https://img.shields.io/badge/Docs-PaeoniaOS_Portal-D62846)](https://paeoniaos.com/devices/xiaomi-dijun)

> **Official Documentation**: [Xiaomi 15S Pro (`dijun`) & XRING O1 Portal — PaeoniaOS Docs](https://paeoniaos.com/devices/xiaomi-dijun)  
> **Research Scope & Compliance**: This is an **experimental research archive**, not an "all-features-unlocked" daily-driver distribution. It ships read-only inspection and evidence tooling, host-side offline tests, native fixtures, and the source of KernelSU/LSPosed helper modules. It deliberately excludes exploit chains, vendor firmware, and calibration blobs. See [`DISCLAIMER.md`](DISCLAIMER.md) for the full compliance boundary.

---

## 1. Repository Structure & Scope

| Directory | Contents |
| :--- | :--- |
| [`tools/`](tools/) | Read-only inspection, DUP/OFDMA/puncturing forensics, F01-F10 matrix runner, debug log collector builder, and release candidate auditor (Python 3 standard library only). |
| [`tests/`](tests/) | Host-side offline tests (`509` discovered cases; verified on a non-root Linux host at `v0.3.2-pre`: `449` passed, `60` skipped when optional Android SDK/root/release fixtures are absent, `0` failed), including C fixtures, Java LSPosed fixtures, and shell contract tests. |
| [`native/`](native/) | Native fixture sources: recovery transactions, netdev, MLO gate, `hostapd`, and TWT bridge. |
| [`modules/`](modules/) | KernelSU / LSPosed helper module sources and reproducible build scripts. |
| [`docs/`](docs/README.md) | 44 curated research records (in Chinese): capability ledger, self-test guide, gate analyses, per-item verification logs, and build/deployment notes. |
| [`release/`](release/) | Release candidate manifests and checksums; binary bundles live in [GitHub Releases](https://github.com/Hi-Jiajun/mt6639-wifi7-dijun/releases). |

---

## 2. Experimental Boundaries & Evidence Status

This repository documents MediaTek MT6639 Wi-Fi/Bluetooth capability limits on **Xiaomi 15S Pro (`dijun`)**, **Xiaomi Pad 7S Pro (`violin`)**, and **Xiaomi Pad 7 Ultra (`jinghu`)** across HyperOS 3 (Linux 6.6 fallback) and HyperOS 4 (Linux 6.18): what vendor firmware actually gates, which configurations reproduce on real hardware, and where limits remain.

- Historically, 6GHz / 320MHz EHT dual-end association and ICMP evidence have been observed on specific firmware builds and isolated 6GHz test networks, and 6GHz 60-channel registration plus UI badge display have been verified on `jinghu` (HyperOS 3 / Enforcing). Duplicate-packet (DUP) mitigation, throughput targets, cold-boot recovery, and long-run stability are **not** yet fully signed off; readable properties or PHY rates do not equal end-to-end production readiness.
- External root / KernelSU tools (such as `dijun-oneclick`) are not part of this repository; this project only consumes already-available root privileges without altering escalation chains or Bootloader state.
- Zero root exploit chains, vendor drivers/firmware, NVRAM, calibration data, AP/phone credentials, or unauthorized third-party APKs/scripts are packaged.
- **Adaptive Country Code Policy**: No fixed fake region or unconditional TX power override is injected by default. The 6GHz module uses the `auto` strategy: if the device is already in a 6GHz-enabled region (e.g., user-configured `US`/`JP`/`TW`), it leaves it untouched; it only switches temporarily from `CN`/`00` baselines and restores the exact original baseline when disabled, or honors explicit `keep` / 2-letter ISO overrides via `/data/adb/mt6639-6g/country.conf`.
- **Binary Artifacts Policy**: Built artifacts (module ZIPs, APKs, and third-party BSD `hostapd` builds) are published strictly under [GitHub Releases](https://github.com/Hi-Jiajun/mt6639-wifi7-dijun/releases), never committed into Git history.

### Curated Research Entry Points (Chinese Originals in `docs/`)

- [Community Self-Test Installation & Usage Guide](docs/%E7%BE%A4%E5%8F%8B%E8%87%AA%E6%B5%8B%E5%AE%89%E8%A3%85%E4%B8%8E%E4%BD%BF%E7%94%A8%E6%8C%87%E5%8D%97-dijun-violin-jinghu.md): scope, installation steps, country-code settings, and one-shot sanitized diagnostics export.
- [Capability Ledger](docs/mt6639-plan/%E8%83%BD%E5%8A%9B%E5%8F%B0%E8%B4%A6.md) and [Phone Device Scope](docs/mt6639-plan/%E8%8C%83%E5%9B%B4-%E6%89%8B%E6%9C%BA%E7%BB%88%E7%AB%AF%E9%80%82%E7%94%A8-20261028.md): tracked implementation vs minimal verification vs full sign-off status and blockers.
- [6GHz Gates & Lifecycle](docs/%E5%88%86%E6%9E%90-MT6639%E5%85%ADGHz%E9%97%A8%E7%A6%81%E4%B8%8E%E7%94%9F%E5%91%BD%E5%91%A8%E6%9C%9F-20261022.md), [Full Regulatory Tables](docs/%E5%88%86%E6%9E%90-MT6639%E5%85%A8%E9%83%A8%E7%9B%91%E7%AE%A1%E8%A1%A8-20261022.md), [Channel Disable Paths](docs/%E5%88%86%E6%9E%90-MT6639%E4%BF%A1%E9%81%93%E7%A6%81%E7%94%A8%E8%B7%AF%E5%BE%84-20261022.md), [OS4 Compatibility & Dynamic Status Card](docs/%E7%A0%94%E7%A9%B6-OS4%E6%96%B0%E7%89%88%E5%85%BC%E5%AE%B9%E4%B8%8E%E6%A8%A1%E5%9D%97%E7%8A%B6%E6%80%81%E5%8D%A1-20261115.md), and [Country-Code Source & `force-country-code` Lifecycle](docs/%E7%A0%94%E7%A9%B6-%E5%9B%BD%E5%AE%B6%E7%A0%81%E6%9D%A5%E6%BA%90%E4%B8%8Eforce-country-code%E7%94%9F%E5%91%BD%E5%91%A8%E6%9C%9F-20261027.md).
- [Native EHT Hotspot & UI Wiring](docs/%E9%83%A8%E7%BD%B2-MT6639-UI-LSPosed-20261023.md), [Hotspot Lifecycle & Reproducible Builds](docs/%E9%AA%8C%E8%AF%81-%E7%83%AD%E7%82%B9%E6%A8%A1%E5%9D%97%E7%94%9F%E5%91%BD%E5%91%A8%E6%9C%9F%E4%B8%8E%E6%9E%84%E5%BB%BA-20261025.md), [DUP 3-Point Evidence](docs/%E5%88%86%E6%9E%90-DUP%E4%B8%89%E7%82%B9%E5%8F%96%E8%AF%81%E6%96%B9%E6%A1%88-20261028.md), [F04 Formal Matrix](docs/%E5%88%86%E6%9E%90-F04%E6%AD%A3%E5%BC%8F%E6%B5%8B%E8%AF%95%E6%B5%81%E7%A8%8B-20261028.md), [Puncturing A/B/C](docs/%E9%AA%8C%E8%AF%81-%E6%89%93%E5%AD%94ABC%E4%B8%89%E6%AE%B5-20261028.md), [T02A Recovery Arbiter](docs/mt6639-plan/T02A-%E6%81%A2%E5%A4%8D%E5%88%A4%E5%AE%9A%E5%99%A8-20261023.md), and [T02B Process & WAL Skeleton](docs/mt6639-plan/T02B-%E8%BF%9B%E7%A8%8B%E4%B8%8EWAL%E9%AA%A8%E6%9E%B6-20261023.md).
- Full index: [`docs/README.md`](docs/README.md).

### Data Redaction Convention

Device identifiers in all research logs are replaced with synthetic placeholders:

- Phone serial -> `<PHONE_SERIAL>`, personal home directory -> `<HOME>`, session UUID -> `<UUID>`.
- MAC / BSSID -> `02:00:00:*` documentation addresses; IPv4 -> `198.51.100.0/24` and `203.0.113.0/24` (RFC 5737 documentation blocks); lab SSIDs -> `LabNet-*` / `LabMLO`.
- Java namespace `com.hiliang.*` is strictly a source package namespace unrelated to geographic location.

### Release Candidate Artifacts (`v0.3.2-pre`)

`v0.3.2-pre` (pre-release candidate adding **Xiaomi Pad 7 Ultra (`jinghu`) `OS4.0.6.0.XOXCNXM`** offline 16-function ELF64 verification, PR #2-#8 bilingual/CI/DCO compliance backport, stripped static `hostapd`/`hostapd_cli` with path sanitization, and bundled third-party licenses + LGPL-2.1 written offer; **not** a stable release; retains the OS4 compatibility table, dynamic status card, and `0700` work-dir support from [`@xiatian410` PR #1](https://github.com/Hi-Jiajun/mt6639-wifi7-dijun/pull/1)):

| Artifact | Description | SHA-256 (also in `release/SHA256SUMS`) |
| :--- | :--- | :--- |
| `mt6639-6g-v0.4.4.zip` | 6GHz module `v0.4.4` (`27`) | `71dcf5e94180a884cb1b03d4bf39988488351de3ddce9ddf3cea322665b547e7` |
| `mt6639-hotspot-v0.3.3.zip` | Hotspot module `v0.3.3` (`34`) | `f196903a36df12676f69e0c558a469e32be3a815d613eac72722ebd90093748e` |
| `mt6639-bt-v0.2.2.zip` | Bluetooth module `v0.2.2` (`6`) | `2988f2c96fb7bec9594e6cfcd9b59d8ba6d807c1848baa8ef1a9137f3d56366f` |
| `mt6639-ui-lsposed-0.3.0.apk` | UI helper module `0.3.0` (`14`) | `3bd8da0594c07975ed637b4c5a4baca40187a3bf4e69b908f3cbad1aba4ae483` |
| `mt6639-debug-collector-v0.1.2.zip` | Read-only log collector `v0.1.2` (`3`) | `181c930440b5ba0732f8207de02dae34a38dcae70c132c73b7be9a74140e2070` |
| `mt6639-aware-service-0.1.3.apk` | Wi-Fi Aware service `0.1.3` (`4`) | `42a75c62aa4dc00f310611eac74ccc7addf2e6ece4782287cf3c66fe410e86e7` |
| `mt6639-group-test-pack-20261225-v0.4.4.zip` | Combined self-test bundle (extract first, then install inner ZIPs/APKs individually) | `908ca018091d875ee68fce73a2da0572b1b0900b1c523e9d1b30be217dcdec64` |

These are experimental candidates, not full-feature guarantees: the 6GHz module still has open work items under Enforcing lifecycle, cold boot, and long-run stability; hotspot remains disabled by default; Aware/concurrency gates are strictly for bounded experiments.

---

## 3. Quick Start (Host Verification)

```sh
# Host-side offline test suite (no physical device required)
python3 -m unittest discover -s tests -v

# Packet parser self-test
python3 tools/summarize_icmp_pcap.py --self-test

# Read-only device inspection (--out must be a new path; --adb must be absolute)
python3 tools/inspect_mt6639.py --adb /absolute/path/to/adb --serial YOUR_SERIAL --out /tmp/NEW_INSPECTION
```

Tests automatically `skip` with explicit reasons when `aapt2`, `javac`, Android SDK `android.jar`, or built release artifacts are absent rather than reporting false passes. CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) provisions the Android toolchain where available before running tests.

`inspect_mt6639.py` performs no scanning, network switching, country-code mutation, or driver mounting/loading. Each call enforces a timeout and preserves exact status on failure or empty output. Raw outputs may contain network identities, so summaries retain derived fields only. Exit code `0` means collection and parsing completed, not that all probes passed, 6GHz is usable, or recovery succeeded.

---

## 4. Upstream & Related Repositories

- **PaeoniaOS BSP Wi-Fi 7 HAL Companion**: [`PaeoniaOS-Devices/xiaomi-xring-o1-bsp`](https://github.com/PaeoniaOS-Devices/xiaomi-xring-o1-bsp/tree/main/common/peripherals/wifi-hal-mt6639) (`common/peripherals/wifi-hal-mt6639/` OpenHarmony MT6639 6GHz / 320MHz HAL adaptation informed by these regulatory and firmware gate findings).
- **Linux 6.18.32-4k / 6.18.67-4k LTS Kernel Patches (`mt6639-r2`)**: [`Hi-Jiajun/xiaomi-xring-o1-kernel-modules`](https://github.com/Hi-Jiajun/xiaomi-xring-o1-kernel-modules/tree/main/kernel-patches/mt6639-r2) (portable `GPL-2.0-only` Gen4m MT6639 coex, netns notifier, and clean-unload patches) and [`PaeoniaOS-Devices/xiaomi-xring-o1-kernel`](https://github.com/PaeoniaOS-Devices/xiaomi-xring-o1-kernel).
- **Documentation & Device Profile**: [`PaeoniaOS/docs` (`Xiaomi 15S Pro / dijun`)](https://paeoniaos.com/devices/xiaomi-dijun) and [`PaeoniaOS/devices`](https://github.com/PaeoniaOS/devices).

---

## 5. License & Compliance

- **License**: Original source code and documentation in this repository are licensed under **GPL-3.0** (full text in [`LICENSE`](LICENSE)). Third-party components in Release bundles (such as BSD-licensed `hostapd`) retain their original licenses; review all component terms before redistribution. Trademarks, firmware, and vendor drivers belong to their respective owners.
- **Compliance & Contributing**: See [`DISCLAIMER.md`](DISCLAIMER.md) and [`CONTRIBUTING.md`](CONTRIBUTING.md) (in Chinese). Before submitting PRs, verify zero real device identifiers, credentials, vendor firmware, or unauthorized third-party binaries.
