# mechrevo-linux-control

**机械革命（Uniwill 准系统）游戏本的 Linux 控制台（v4.0）** —— 在 Arch / CachyOS 与 Ubuntu 上实现四档性能模式、自定义 CPU/GPU 功耗墙、10 点自定义风扇曲线、定时限充与三档护电池、ITE 8291 键盘 RGB、物理模式键 + KDE OSD 与 Qt6 QML 原生界面。

> 本仓库基于 [ss12wzh/mechrevo-linux-control (v3.4.3)](https://github.com/ss12wzh/mechrevo-linux-control) 深度重构至 **v4.0**，在 **机械革命 苍龙 16X Pro**（`X6xR55xY`, R9 9955HX + RTX 5070 Ti, EC 96.0 / GFID=25）与 **Arch / CachyOS + KDE Plasma Wayland** 环境下完整实机验证。

| 概览 | 控制 |
|---|---|
| ![概览](mrv-ctl/assets/ui-preview.png) | ![控制](mrv-ctl/assets/ui-preview-controls.png) |

---

## v4.0 核心升级（相比上游 `v3.4.3`）

1. **全新 PySide6 (Qt6 + QML) 原生 Wayland 界面**：彻底抛弃旧版 GTK3 前端，使用 QML 重写磨砂玻璃风格 UI（`mrv-ctl/mrvui/`），内置环形仪表、实时功耗/温度折线、拖拽式 10 点风扇曲线编辑器、深浅主题切换、托盘与桌面悬浮胶囊，支持单实例唤醒与 `--minimized` 静默自启。
2. **四档性能模式 + 自定义 CPU/GPU 功耗墙**：支持静音 (`office`) / 平衡 (`balanced`) / 狂暴 (`boost`，含静音狂暴与高能狂暴子模式) / 自定义 (`custom`)；自定义模式可调节 CPU `PL1` / `PL2` / `PL4`（强制 `PL4 >= PL2 + 20W` 防 VRM 锁频）、AMD 温度墙（`0x0783-0x0786`）以及 GPU cTGP 偏移与 Dynamic Boost（`0x0743-0x0746`）。
3. **RamFan1 自定义 10 点风扇曲线与硬件同步**：在 EC 96.0 (GFID=25) 上实机打通 `0x0F00-0x0F5F` 双风扇温控表 + 低转速保护看门狗；同时支持手动强冷、高温自动强冷、`Fn+1` 硬件强冷键同步与风扇响应斜率（`0x0787`）。
4. **定时限充（关机持续生效）与三档护电池**：打通 `0x07F4-0x07F6` 定时充电保持（40–100%，关机不断电生效）与官方三档降压保护（`Long_Life` / `Standard` / `Trickle`），并对旧机型保留 `0x07B9` 兼容回退。
5. **物理模式键循环切档 + KDE 原生 OSD + Windows 残留自愈**：监听 `Uniwill WMI hotkeys`（`KEY_F14` / `0xB0`）实现机身物理按键循环切档并弹出 KDE 原生居中 OSD；切档与开机恢复自动清除 Windows 自定义模式遗留的 `CUME`（`0x0727` bit6），彻底解决按键灯锁死和平台功耗异常。
6. **ITE 8291 RGB 键盘灯与全状态自愈**：`mrvd.py` 原生 `/dev/hidraw*` 驱动 ITE 8291 (`048d:600b`) 并与 `Fn+F6/F7` 亮度按键同步；支持离电自动关灯、4 项 INOU 硬件开关以及开机 / S3 / S0ix 睡眠唤醒全状态恢复（含 `0x0741 b0` APExist 复检）。

---

## 优缺点

**优点**
- **直接走硬件通道**：通过 ACPI `\_SB.AMW0.WKBC`、EC 寄存器、`uniwill_laptop`、`hidraw` 和 `nvidia-powerd` 工作，不改内核、不改 NVIDIA 闭源驱动。
- **不干预内核调度器**：切档联动 EC 与 `amd-pstate-epp`（兼容 CachyOS `scx_lavd` 等调度器与 BIOS PBO 负压）。
- **原生轻量架构**：Python + PySide6 (Qt6 QML) 原生 Wayland，无 Electron / OpenRGB 等重型依赖，后台守护进程静置 CPU 占用接近 0%。
- **安全边界清晰**：EC 写入严格受白名单约束、带写后读回校验、自定义风扇曲线带低转速看门狗、自定义功耗墙强制 `PL4 >= PL2 + 20W`，`/proc/acpi/call` 具线程锁 + 跨进程 `flock`。

**缺点**
- **依赖 `acpi_call` 内核模块**：开启 Secure Boot 的机器需要自行签模块才能加载。
- **部分高级 EC 特性因模具/BIOS 代际而异**：自定义风扇曲线（RamFan1）与定时限充（`0x07F4-0x07F6`）在苍龙 16X Pro（EC 96.0 / GFID=25）上实测有效，旧代际机型会自动回退到基础能力。
- **键盘灯不支持单键涂色**：仅提供全键单色和硬件彩虹灯效。

---

## 支持与不支持

| 功能 | 状态 | 说明 |
|---|---|---|
| 性能模式（静音 / 平衡 / 狂暴 / 自定义） | ✅ 支持 | 含狂暴子模式（静音狂暴/高能狂暴）、物理模式键循环切档与 KDE 原生 OSD |
| 自定义 CPU/GPU 功耗与温度墙 | ✅ 支持 | CPU PL1/PL2/PL4 + AMD 温度墙（`0x0783-0x0786`）+ GPU cTGP/DB 偏移（`0x0743-0x0746`） |
| 独显 Dynamic Boost 解锁 | ✅ 支持 | 配合 `nvidia-powerd`，随档位自动切换独显功耗上限（5070 Ti 最高 140W） |
| 自定义风扇曲线与强冷 | ✅ 支持 | RamFan1 10 点温控曲线（带看门狗）+ 手动强冷 / 高温自动强冷 / `Fn+1` 同步 |
| 电池限充与三档护电池 | ✅ 支持 | 定时充电保持（`0x07F4-0x07F6`，40–100%，关机持续生效）+ `Long_Life`/`Standard`/`Trickle` + 旧机 `0x07B9` 回退 |
| 键盘灯（ITE 8291 & `uniwill_laptop`） | ✅ 支持 | 0–200 亮度、`Fn+F6/F7` 同步、单色 RGB、彩虹灯效、离电自动关灯 |
| 硬件开关（4 项） | ✅ 支持 | Fn 锁定、Win/超级键、睡眠呼吸灯、触控板双击启停 |
| 开机与睡眠唤醒自动恢复 | ✅ 支持 | 状态保存在 `/var/lib/mrvd/state.json`，唤醒自动复检 APExist 与清理 CUME |
| CPU 功耗墙校准 | ✅ 支持 | `mrvctl calibrate` 实测各档功耗墙 |
| 独显直连（MUX）查询与切换 | 🧪 实验 | 状态查询正常；标准/直连切换需重启生效 |
| 纯集显模式（`igpu`） | ❌ 不支持 | 未实现 |
| 突破 OEM 上限的显卡超功耗 | ❌ 不支持 | 最高到主板 VBIOS/EC 标称上限 |

---

## 测试与未测试

### 1. 机型与系统

| 项目 | 状态 | 环境说明 |
|---|---|---|
| **机械革命 苍龙 16X Pro** (R9 9955HX + RTX 5070 Ti) | ✅ 已实测 | CachyOS (Arch, 内核 7.2) + KDE Plasma 6.8 Wayland |
| **机械革命 苍龙 16** (`M6DR55xx`, R9 8945HX + RTX 5060, BIOS `N.1.16MRO13`) | ✅ 上游已实测 | Ubuntu 24.04 + 内核 7.0 HWE + NVIDIA 595 |
| 其它机械革命 / Uniwill 准系统游戏本 | ⚠️ 未实测 | 按 DSDT 方法与 EC 可读性动态开放功能；未收录机型可用 `mrvctl calibrate` 校准功耗墙 |

### 2. 功能项测试记录（苍龙 16X Pro）

- **已测试通过**：四档切换（含狂暴子模式与自定义 CPU/GPU 功耗墙）、机身物理模式键循环切档与 KDE OSD、Windows 自定义模式 `CUME` 残留自动清除、RamFan1 自定义风扇曲线与 `Fn+1` 强冷同步、独显功耗上限随档位切换（最高 140W）、ITE 8291 键盘灯（含 `Fn+F6/F7` 同步与离电关灯）、定时限充与三档护电池、4 项硬件开关、重启与睡眠唤醒恢复、Qt6 QML 界面与悬浮胶囊。
- **未测试（跳过）**：**显卡直连软切换（`mrvctl mux dgpu|standard`）**。测试机固定在 BIOS 独显直连模式下使用，仅测试了 `mux query` 读取，未在系统内执行切换。

---

## 安装与使用

### Arch Linux / CachyOS

```bash
sudo pacman -S --needed python pyside6 acpi_call-dkms
git clone https://github.com/Sucasej3R/mechrevo-linux-control.git
cd mechrevo-linux-control
sudo ./install-arch.sh
```

### Ubuntu 24.04 / Debian 系

```bash
git clone https://github.com/Sucasej3R/mechrevo-linux-control.git
cd mechrevo-linux-control/mrv-ctl
sudo ./install.sh
```

> 不要与 TUXEDO Control Center 同时使用，避免双方互相覆盖 EC、CPU 策略和键盘灯。

### 命令行（`mrvctl`）

```bash
mrvctl status                              # 整机状态
mrvctl info                                # 机型识别 / EC 出厂预设 / 能力矩阵
mrvctl profile office|balanced|boost|custom|cycle  # 静音 / 平衡 / 狂暴 / 自定义 / 循环切换
mrvctl turbo silent|extreme                # 狂暴子模式 (静音狂暴 / 高能狂暴)
mrvctl custom <PL1> <PL2> <PL4> [TempC]    # 设置并应用自定义 CPU 功耗与温度墙
mrvctl fan boost | fan auto | fan curve off # 强冷 / 自动 / 释放自定义风扇曲线
mrvctl fan guard on 88 78                  # 高温自动强冷阈值
mrvctl charge 80                           # 定时充电保持限充上限 (40-100%, 关机生效)
mrvctl battery Long_Life|Standard|Trickle  # 官方三档电池降压保护
mrvctl kbd 150                             # 亮度 0-200
mrvctl kbd color 40 120 200                # RGB 颜色 (0-200)
mrvctl kbd effect solid|rainbow|off        # 单色 / 彩虹 / 关闭
mrvctl mux query                           # 查询显卡直连状态
mrvctl calibrate                           # 实测各档 CPU 功耗墙（约 2 分钟）
```

---

## 致谢

- **[ss12wzh/mechrevo-linux-control](https://github.com/ss12wzh/mechrevo-linux-control)**：上游原作者，完成了核心守护进程架构、EC 寄存器/DSDT 实验验证与硬件文档。
- **[Javis603/token-monitor](https://github.com/Javis603/token-monitor)**：GUI 界面设计语言参考。
- **[tuxedocomputers/tuxedo-drivers](https://github.com/tuxedocomputers/tuxedo-drivers)** 与主线内核 `drivers/platform/x86/uniwill/`：Uniwill EC 寄存器语义与驱动。
- **[L-Mechrevo](https://github.com/LiangyuLu-lly/L-Mechrevo)**、**NvpwrControl**、**[jpy794/wujie-fan-control](https://github.com/jpy794/wujie-fan-control)**、**[bavelee/Mechrevo-Fan-Control](https://github.com/bavelee/Mechrevo-Fan-Control)**、**[xuwd1/mechrevo-wujie14-kmod](https://github.com/xuwd1/mechrevo-wujie14-kmod)**：机械革命 EC 与键盘灯逆向参考资料。

## 许可证

本项目基于 [MIT 许可证](LICENSE) 发布（保留上游完整版权声明），以下文件除外（详见 [NOTICE](NOTICE)）：

- `mrv-ctl/docs/archive/tuxedo-mrv-1.0.patch`：基于 tuxedo-drivers 的补丁，沿用 GPL-2.0-or-later 许可证；
- `mrv-ctl/docs/acpi/`：验证机导出的 ACPI 表，版权归设备厂商所有，仅供研究参考。

## 免责声明

本项目与机械革命（MECHREVO）及其代工厂无任何关系。调整功耗、风扇与 EC 寄存器存在风险，可能影响系统稳定性和硬件寿命，请自行评估风险。本软件按“现状”提供，不提供任何明示或暗示的担保。
