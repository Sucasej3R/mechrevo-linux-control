# 变更记录

## 4.0.0 — 2026-12-13 · Qt6 QML 重构、自定义功耗/风扇曲线与定时限充

- **全新 PySide6 (Qt6 + QML) 原生 Wayland 界面**：彻底替换旧版 GTK3 前端，新增 `mrv-ctl/mrvui/`（`app.py` + 10 个 QML 磨砂玻璃组件：`Main` / `GlassCard` / `RingGauge` / `AreaSparkline` / `FanCurveEditor` / `GlassSlider` / `PillSwitch` / `SegmentedPill` / `ThemeTokens` / `VecIcon`），支持深浅主题切换、可视化 10 点风扇曲线拖拽编辑与悬浮胶囊状态栏；`install-arch.sh` 同步迁移至 `pyside6` 与 `--minimized` 托盘自启
- **性能模式与自定义调校**：完整支持 `office` / `balanced` / `boost`（含静音狂暴 `silent` / 高能狂暴 `extreme` 子模式）/ `custom` 四档；支持自定义 CPU `PL1` / `PL2` / `PL4`（强制 `PL4 >= PL2 + 20W` 防 VRM 锁频）、AMD 温度墙（`0x0783-0x0786`）以及 GPU cTGP 偏移与 Dynamic Boost（`0x0743-0x0746`）
- **RamFan1 自定义风扇曲线与看门狗**：打通 `0x0F00-0x0F5F` + `0x07C5 b7` + `0x07C6 b2` 10 点自定义温控曲线并内置低转速保护看门狗；支持 `Fn+1` 硬件强冷键同步与风扇响应斜率（`0x0787`）
- **电池保护全面升级**：支持 `0x07F4-0x07F6` 定时充电保持（Charge Hold，40–100%，关机持续生效）、官方三档降压护电池（`Long_Life` / `Standard` / `Trickle`），保留旧机型 `0x07B9` 回退并修复 `100% -> 0x00` 编码
- **外设与自愈增强**：ITE 8291 RGB 与内核驱动 / `Fn+F6/F7` 亮度双向同步；休眠唤醒复检 `0x0741 b0`（APExist）；更新 `models.json` 补齐 `CANGLONG Series-X6xR55`（EC 96.0 / GFID=25）出厂功耗预设（45 / 85 / 145 W）；`mrvctl` 同步扩展 `turbo` / `custom` / `fan curve` / `battery` 子命令

## 3.5.1 — 2026-11-28 · 自定义模式位修复、机身物理模式键与 KDE OSD

- 修复从 Windows 自定义模式关机进 Linux 后模式按键灯锁死在自定义态且平台功耗异常的问题：白名单新增 EC `0x0727`，切档与开机恢复时自动清除 bit6（`CUME`）
- 新增机身物理模式键监听（`Uniwill WMI hotkeys`, `scancode 0xB0 → KEY_F14`），按一下即可在 `office → balanced → boost` 间循环切档（带 0.4s 防抖，不独占其他热键），同时支持 `mrvctl profile cycle`
- 物理键/循环切档时异步弹出 KDE 原生居中 OSD（静音模式 / 平衡模式 / 狂暴模式，匹配 Breeze 图标；非 KDE 环境自动回退 `notify-send`）

## 3.5.0 — 2026-11-01 · 苍龙 16X Pro 适配与 Arch / Wayland 修复

- 新增 ITE 8291 (`048d:600b`) USB HID 键盘灯驱动（`/dev/hidraw*`），支持单色、彩虹、亮度调节与关灯；无该芯片时回退 `uniwill_laptop` sysfs
- 新增机型档案：机械革命 苍龙 16X Pro（R9 9955HX + RTX 5070 Ti）；修复 `/opt/mrv/models.json` 路径读取
- 修复 `mrv-gui` 中 `_send()` 调用 `GLib.idle_add(self.refresh)` 导致点击按钮后单核 100% CPU 死循环的问题
- `mrv-gui` 默认使用 `GDK_BACKEND=x11`，去除 KDE Wayland 下的原生外层窗口边框；新增单实例唤醒（`/run/user/<uid>/mrv-gui.sock`）
- 状态持久化补齐：开机与睡眠唤醒后恢复档位、充电阈值、键盘灯及全部 4 项 INOU 平台开关；关闭背光时保留上次非零亮度
- 修复离电自动关灯 (`AcLedGuard`) 在 ITE 8291 上的支持，以及离电时 EC `0x0751` 返回 `0x20` 被误判为 `custom(0x20)` 的问题
- 控制页开放 `touchpad_toggle_enable`（触控板开关）；修复滑条滚轮/点击防抖与切档后 GPU 功耗上限刷新延迟

## 3.4.3 — 2026-09-25 · 多机型适配

- 新增机型适配层 `mrvmodel.py` + `data/models.json`：识别 DMI / BIOS / EC 平台代际 / CPU / GPU PCI ID，匹配已验证机型档案；按 DSDT 方法与 EC 可读性决定各功能是否开放，并给出原因
- 新增 `mrvctl calibrate`（GUI：设置 → 校准功耗墙）：本机实测各档 CPU 功耗墙，按主板 + BIOS + CPU 存盘，BIOS 升级自动失效；优先级 本机校准 > 内置档案 > 无
- 新增 `mrvctl info`
- 静音档联动关闭 CPU 睿频；GUI 显示"睿频已关"；最高频率改读 `amd_pstate_max_freq`
- 开机恢复档位不再覆盖用户手动调过的键盘灯亮度
- GUI 刷新标志超时自愈；`MRV_GUI_DEBUG=1` 调试日志；`scripts/gui-debug.py`、`scripts/idle-probe.py`

## 3.3.2 — 2026-09-25

- 修复窗口边缘一圈暗色直边（阴影超出透明边距被截断）
- 修复滑条拉到两端时滑块只显示一半

## 3.3.1 — 2026-09-25 · 性能档复核

- 满载实测三档全部生效：CPU 45 / 87 / 130 W，GPU 上限 105 / 85 / 115 W；旧"切档无差异"结论作废
- `status` 新增平台参数（EC TPP / 动态加速 / cTGP 基础值 / 各档 CPU 功耗墙），`mrvctl status` 与 GUI 同步显示
- 新增性能测量工具 `scripts/perf-*.{py,sh}` 与 `docs/perf/` 数据

## 3.3.0 — 2026-09-25 · 风扇

- 新增风扇强冷（EC 全速模式）与高温自动强冷（默认 ≥88°C 开、≤78°C 关）
- EC 写入改走 WKBC 命令通道；不再清除 0x0741 bit0；删除写只读 PWM、从未生效的曲线引擎
- 切档与强冷共用一把锁读改写 0x0751
- 新增受控风扇实验脚本 `scripts/fan-experiment.py` 与 7 份实验日志

## 3.2.0 — 2026-09-25 · 界面重做

- 按 token-monitor 的设计语言重做：无边框石墨面板、细线分区、胶囊分段标签、大号数字、6px 进度条
- 概览 / 控制两个视图；显卡模式内联二次确认；键盘灯预设色块
- 悬浮窗改为圆角胶囊；窗口位置与视图等设置保存在 `~/.config/mrv-ctl/gui.json`

## 3.1.1 — 2026-09-25 · 止血

- 修复：灯效下拉不生效；`/proc/acpi/call` 并发无锁；风扇曲线写只读 PWM 却报告成功；切档联动执行两遍；状态文件并发丢更新
- 安全：IPC 按调用方 uid 鉴权；sysfs 开关白名单；GUI 以普通用户运行、不再截屏写 `/tmp`
- 性能：IPC 每连接一个线程；独显休眠时不调用 `nvidia-smi`
- 打包：`install.sh` 统一为构建并安装 deb；清理旧安装残留

## 3.1 及更早

- GTK3 图形界面、托盘与悬浮窗；deb 打包；按能力探测的多机型兼容层
- 性能模式、电池限充、键盘 RGB、独显直连查询与切换
- `nvidia-powerd` 修复，独显功耗 50 W → 115 W
