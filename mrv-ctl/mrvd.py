#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mrvd v4.0 — 机械革命（Uniwill / 同方）Linux 控制台守护进程

核心能力 (苍龙 16X Pro X6xR55xY / EC 96.0 / GFID=25 实机实证):
  - 性能模式: 静音 (office) / 平衡 (balanced) / 狂暴 (boost, 含静音狂暴/高能狂暴子模式) / 自定义 (custom)
  - 自定义调校: CPU PL1/PL2/PL4 (强制 PL4 >= PL2+20W 防 VRM 锁频) & AMD 温度墙 (0x0783-0x0786 -> 0x0463)
                GPU cTGP 偏移 & Dynamic Boost (0x0743-0x0746)
  - 风扇控制: RamFan1 自定义 10 点温控曲线 (0x0F00-0x0F5F + 0x07C5 b7 + 0x07C6 b2, 带低转速看门狗)
              + 手动强冷 / 高温自动强冷 / Fn+1 硬件强冷键同步 / 风扇响应斜率 (0x0787)
  - 电池保护: 定时充电保持 Charge Hold (0x07F4-0x07F6, 40-100%, 关机持续生效)
              + 官方三档降压护电池 (BAT0/charge_types: Long_Life / Standard / Trickle)
              + 旧机型 0x07B9 回退 (修复 100% -> 0x00 编码)
  - 外设与系统: ITE 8291 RGB (与内核驱动/Fn+F6/F7 亮度同步) / 离电自动关灯 / 4 项 INOU 硬件开关 /
                独显直连 MUX / 机身模式键 + KDE OSD / 休眠唤醒自愈 (含 0x0741 b0 APExist 复检)
"""

import fcntl
import glob as _glob
import grp
import json
import os
import pwd
import signal
import socket
import struct
import subprocess
import sys
import threading
import time

import mrvmodel

VERSION = "4.0.0"

RUN_DIR = "/run/mrvd"
SOCK_PATH = f"{RUN_DIR}/mrvd.sock"
ACPI_LOCK_FILE = f"{RUN_DIR}/acpi_call.lock"
STATE_DIR = "/var/lib/mrvd"
STATE_FILE = f"{STATE_DIR}/state.json"
BASELINE_FILE = f"{STATE_DIR}/baseline.json"
ACPI_CALL = "/proc/acpi/call"

# ================================================================ EC 寄存器白名单
EC_REG_CUSTOM_FLAG = 0x0706     # 0x40=内置档, 0x41=自定义档
EC_REG_AC_WLED = 0x0726         # bit7=自定义白灯, bit3=插电自启
EC_REG_CUSTOM = 0x0727          # bit6=CUME (自定义模式位), bit7=PL4 半瓦标志
EC_REG_TURBO_SUB = 0x0728       # bit0=TB43 (1=静音狂暴 95°C/75W, 0=高能狂暴 97°C/105W)
EC_REG_AP_EXIST = 0x0741        # bit0=APExist (主机控制与 WMI 热键上报前提)
EC_REG_GPU_CTRL = 0x0743        # 0x07=cTGP+DB+GCU, 0x05=cTGP+GCU(关DB)
EC_REG_GPU_TGP_OFF = 0x0744     # GPU cTGP 偏移
EC_REG_GPU_DB_FLAG = 0x0745     # 0xFF 握手
EC_REG_GPU_DB_MAX = 0x0746      # GPU Dynamic Boost 瓦数 (5-25W)
EC_REG_PROFILE = 0x0751         # bit4=TBME(狂暴), bit5=HIGH, bit6=FAN_BOOST, bit7=UFME(静音)
EC_REG_TRIGGER = 0x0767         # bit4=关机USB供电, 0x28=静音触发, 0x20=平衡/狂暴触发
EC_REG_PL1 = 0x0783             # 自定义 CPU PL1 (W)
EC_REG_PL2 = 0x0784             # 自定义 CPU PL2 (W)
EC_REG_PL4 = 0x0785             # 自定义 CPU PL4 (W)
EC_REG_CPU_TEMP_W = 0x0786      # AMD 温度墙写入: 0x80 | 目标摄氏度 (解锁写 95, 禁写 0x00)
EC_REG_CPU_TEMP_R = 0x0463      # CPU 温度墙回读 (& 0x7F)
EC_REG_FAN_RAMP = 0x0787        # 风扇斜率响应 (0x00=瞬时/默认, 0x81..0x8F=100ms..1500ms/步)
EC_REG_MODE_INDEX = 0x07AB      # bits[4:1]=模式索引 (0x10 狂暴/自定义, 0x00 静音/平衡), 保留 0xE1
EC_REG_CHARGE = 0x07B9          # 传统限充百分比 (0x00=不限, 40-99)
EC_REG_FAN_CTRL = 0x07C5        # bit7=独立双风扇表, bits[6:5]=WhisperMode
EC_REG_FAN_LATCH = 0x07C6       # bit2(0x04)=RamFan1 表锁存 (必须按位操作!)
EC_REG_HOLD_HI = 0x07F4         # 定时充电保持分钟数高字节
EC_REG_HOLD_LO = 0x07F5         # 定时充电保持分钟数低字节
EC_REG_HOLD_TGT = 0x07F6        # 定时充电保持目标 (恒写 100)
EC_REG_SILENT_TRIG = 0x045B     # 静音触发标志 (1=静音, 0=其余)

# 只读遥测/预设寄存器
EC_REG_CTWA = 0x0788            # GPU cTGP 基础功耗
EC_REG_DBAP = 0x07D5            # GPU Dynamic Boost 实时值
EC_REG_ETPP = 0x07F7            # 平台总功耗 TPP

EC_WHITELIST = {
    EC_REG_CUSTOM_FLAG, EC_REG_AC_WLED, EC_REG_CUSTOM, EC_REG_TURBO_SUB,
    EC_REG_AP_EXIST, EC_REG_GPU_CTRL, EC_REG_GPU_TGP_OFF, EC_REG_GPU_DB_FLAG,
    EC_REG_GPU_DB_MAX, EC_REG_PROFILE, EC_REG_TRIGGER, EC_REG_PL1, EC_REG_PL2,
    EC_REG_PL4, EC_REG_CPU_TEMP_W, EC_REG_FAN_RAMP, EC_REG_MODE_INDEX,
    EC_REG_CHARGE, EC_REG_FAN_CTRL, EC_REG_FAN_LATCH, EC_REG_HOLD_HI,
    EC_REG_HOLD_LO, EC_REG_HOLD_TGT, EC_REG_SILENT_TRIG,
    *range(0x0F00, 0x0F60),
}

PROFILE_BITS = {"office": 0xA0, "balanced": 0x00, "boost": 0x10}
ALL_PROFILES = ("office", "balanced", "boost", "custom")
PROFILE_CYCLE_AC = ("office", "balanced", "boost")
PROFILE_CYCLE_DC = ("office", "balanced")
PROFILE_OSD = {
    "office": ("battery-profile-powersave", "静音模式"),
    "balanced": ("battery-profile-balanced", "平衡模式"),
    "boost": ("battery-profile-performance", "狂暴模式"),
    "custom": ("preferences-system-performance", "自定义模式"),
}
PROFILE_CLEAR = 0xB0
CUME_BIT = 0x40
WLED_BIT = 0x80
FAN_BOOST_BIT = 0x40
FAN_ISOLATE_BIT = 0x80
FAN_LATCH_BIT = 0x04

WMI_HOTKEY_NAME = "Uniwill WMI hotkeys"
EV_KEY = 1
KEY_F14 = 184
INPUT_EVENT_FMT = "llHHI"
INPUT_EVENT_SIZE = struct.calcsize(INPUT_EVENT_FMT)

GUARD_POLL = 2.0
GUARD_DEFAULT = {"enabled": True, "on": 88, "off": 78}
PWM_MAX = 200

DEFAULT_CUSTOM_POWER = {
    "pl1": 65,
    "pl2": 85,
    "pl4": 115,
    "temp_limit": 88,
    "gpu_db_enabled": True,
    "gpu_db_watts": 15,
    "gpu_ctgp_offset": 0,
}

DEFAULT_FAN_CURVE_POINTS = [
    {"temp": 30, "duty": 0},
    {"temp": 45, "duty": 28},
    {"temp": 52, "duty": 35},
    {"temp": 58, "duty": 42},
    {"temp": 64, "duty": 50},
    {"temp": 70, "duty": 60},
    {"temp": 76, "duty": 72},
    {"temp": 82, "duty": 84},
    {"temp": 88, "duty": 94},
    {"temp": 94, "duty": 100},
]

DEFAULT_FAN_CURVE_CFG = {
    "enabled": False,
    "linked": True,
    "ramp_ms": 200,
    "cpu_curve": DEFAULT_FAN_CURVE_POINTS,
    "gpu_curve": DEFAULT_FAN_CURVE_POINTS,
}

LED_DIR = "/sys/class/leds/uniwill:multicolor:status"
INOU_DIR = "/sys/devices/platform/INOU0000:00"
HWMON_DIR = "/sys/class/hwmon"
BAT_DIR = "/sys/class/power_supply/BAT0"
AC_PATH = "/sys/class/power_supply/AC0/online"
TOGGLES = ("fn_lock", "super_key_enable", "breathing_in_suspend", "touchpad_toggle_enable")
VALID_BAT_MODES = ("Long_Life", "Standard", "Trickle")

log = lambda msg: print(f"[mrvd] {time.strftime('%H:%M:%S')} {msg}", flush=True)


# ================================================================ acpi_call EC
_acpi_lock = threading.Lock()
EC_VIA_WKBC = False


def ec_call(expr: str) -> str:
    if not os.path.exists(ACPI_CALL):
        return "Error: acpi_call 未加载"
    with _acpi_lock:
        os.makedirs(RUN_DIR, exist_ok=True)
        with open(ACPI_LOCK_FILE, "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            with open(ACPI_CALL, "w") as f:
                f.write(expr)
            with open(ACPI_CALL) as f:
                return f.read().replace("\x00", "").strip()


def ec_read(addr: int):
    out = ec_call(f"\\_SB.INOU.ECRR 0x{addr:04X}")
    if out.startswith("0x"):
        try:
            return int(out, 16) & 0xFF
        except ValueError:
            return None
    return None


def ec_write(addr: int, value: int) -> bool:
    if addr not in EC_WHITELIST:
        log(f"REFUSE 非白名单 EC 地址 0x{addr:04X}")
        return False
    val = int(value) & 0xFF
    if EC_VIA_WKBC:
        out = ec_call(f"\\_SB.AMW0.WKBC 0x{addr & 0xFF:02X} 0x{addr >> 8:02X} 0x{val:02X} 0x00")
        return not out.startswith("Error")
    out = ec_call(f"\\_SB.INOU.ECRW 0x{addr:04X} 0x{val:02X}")
    return out.startswith("0x")


def ec_modify(addr: int, mask: int, value: int) -> bool:
    cur = ec_read(addr)
    if cur is None:
        return False
    target = (cur & ~mask) | (value & mask)
    if target == cur:
        return True
    return ec_write(addr, target)


def ec_write_verified(addr: int, value: int, mask: int = 0xFF) -> bool:
    if not ec_write(addr, value):
        return False
    time.sleep(0.05)
    back = ec_read(addr)
    return back is not None and (back & mask) == (value & mask)


def acpi_method(path: str, arg: str = None):
    expr = f"{path} {arg}" if arg is not None else path
    return ec_call(expr)


def trigger_pmsf():
    if FEATURES_CACHE.get("dsdt", {}).get("PMSF"):
        acpi_method("\\_SB.PCI0.SBRG.EC0.PMSF")


def ensure_ap_exist():
    """确保 0x0741 bit0 (APExist) 保持置位，防止休眠唤醒后 EC 吞掉物理热键或忽略写入"""
    v = ec_read(EC_REG_AP_EXIST)
    if v is not None and not (v & 0x01):
        ok = ec_write(EC_REG_AP_EXIST, v | 0x01)
        log(f"检测到 APExist(0x0741 b0) 丢失 (0x{v:02X}), 恢复置位: {'OK' if ok else 'FAIL'}")


# ================================================================ 状态持久化
def _load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return {}


def save_baseline(key, value):
    with _state_lock:
        base = _load_json(BASELINE_FILE)
        if key in base:
            return
        base[key] = value
        os.makedirs(STATE_DIR, exist_ok=True)
        tmp = BASELINE_FILE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(base, f, indent=2)
        os.replace(tmp, BASELINE_FILE)


def save_state(state):
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, STATE_FILE)


def load_state():
    return _load_json(STATE_FILE)


_state_lock = threading.Lock()


def state_update(**kv):
    with _state_lock:
        st = load_state()
        st.update(kv)
        save_state(st)
        return st


def read_text(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def is_ac_online():
    v = read_text(AC_PATH)
    return None if v is None else (v == "1")


# ================================================================ hwmon
def find_uniwill_hwmon():
    for d in os.listdir(HWMON_DIR):
        try:
            with open(f"{HWMON_DIR}/{d}/name") as f:
                if f.read().strip() == "uniwill":
                    return f"{HWMON_DIR}/{d}"
        except OSError:
            continue
    return ""


HW = ""


def hw_read(name):
    if not HW:
        return None
    try:
        with open(f"{HW}/{name}") as f:
            return f.read().strip()
    except OSError:
        return None


def hw_int(name):
    v = hw_read(name)
    if v is None or v == "":
        return None
    try:
        return int(v)
    except ValueError:
        return None


def hw_temp_c(name):
    v = hw_int(name)
    return None if v is None else v / 1000.0


# ================================================================ EC 遥测分层缓存
_ec_cache = {"t": 0.0, "data": {}}
_ec_hold_cache = {"t": 0.0, "data": None}
_ec_volt_cache = {"t": 0.0, "data": None}
_ec_cache_lock = threading.Lock()


def invalidate_ec_cache(all_tiers: bool = True):
    with _ec_cache_lock:
        _ec_cache["t"] = 0.0
        if all_tiers:
            _ec_hold_cache["t"] = 0.0
            _ec_volt_cache["t"] = 0.0


def read_ec_presets() -> dict:
    """从 EC 只读出厂三档功耗与温度墙 (0x0730-0x0736, 0x07A7-0x07A9, 0x07D8-0x07DA)"""
    r727 = ec_read(EC_REG_CUSTOM)
    pl4_x2 = bool(r727 & 0x80) if r727 is not None else False
    out = {}
    specs = (
        ("office", 0x0734, 0x07D9),
        ("balanced", 0x0730, 0x07D8),
        ("boost", 0x07A7, 0x07DA),
    )
    for name, base, tcc_addr in specs:
        p1, p2, p4, tcc = ec_read(base), ec_read(base + 1), ec_read(base + 2), ec_read(tcc_addr)
        if p1 is not None and 10 <= p1 <= 240:
            entry = {
                "pl1": p1,
                "pl2": p2 if (p2 is not None and 10 <= p2 <= 240) else p1,
                "pl4": (p4 * 2 if pl4_x2 else p4) if (p4 is not None and 10 <= p4 <= 250) else None,
                "temp_c": (tcc & 0x7F) if (tcc is not None and 60 <= (tcc & 0x7F) <= 110) else None,
            }
            out[name] = entry
    return out


def read_charge_voltage():
    """解码 Uniwill 50 系充电电压特征，用于确认定时充电保持 (0x07F4-0x07F6) 固件家族"""
    c491 = ec_read(0x0491)
    r30e, r30f = ec_read(0x030E), ec_read(0x030F)
    t522, t523 = ec_read(0x0522), ec_read(0x0523)
    if None in (c491, r30e, r30f, t522, t523):
        return None
    code = c491 >> 6
    cells = 4 if code == 3 else (3 if code == 2 else 2)
    req_mv = (r30e << 8) | r30f
    tgt_mv = t522 | (t523 << 8)
    recognized = (8000 <= req_mv <= 20000) and (8000 <= tgt_mv <= 20000) and (req_mv >= tgt_mv)
    return {"cells": cells, "request_mv": req_mv, "target_mv": tgt_mv, "recognized": recognized}


# ================================================================ 性能模式 + 自定义 + 狂暴子模式
_profile_lock = threading.RLock()
_profile_seen = None
CPU_BOOST_PATH = "/sys/devices/system/cpu/cpufreq/boost"


def get_profile():
    cume = ec_read(EC_REG_CUSTOM)
    if cume is not None and (cume & CUME_BIT):
        return "custom"
    v = ec_read(EC_REG_PROFILE)
    if v is None:
        return "unknown"
    bits = v & PROFILE_CLEAR
    return {0xA0: "office", 0x80: "office", 0x20: "office", 0x10: "boost", 0x00: "balanced"}.get(
        bits, f"custom(0x{v:02X})")


def apply_cpu_boost(on: bool) -> bool:
    try:
        with open(CPU_BOOST_PATH, "w") as f:
            f.write("1" if on else "0")
        return True
    except OSError:
        return False


def apply_epp(value: str) -> bool:
    base = "/sys/devices/system/cpu"
    ok = False
    for d in os.listdir(base):
        if not d.startswith("cpu") or not d[3:].isdigit():
            continue
        p = f"{base}/{d}/cpufreq/energy_performance_preference"
        if os.path.exists(p):
            try:
                with open(p, "w") as f:
                    f.write(value)
                ok = True
            except OSError:
                pass
    return ok


def get_office_no_boost() -> bool:
    st = load_state()
    return True if st.get("office_no_boost") is None else bool(st.get("office_no_boost"))


def apply_profile_actions(name: str):
    """应用 CPU 调度联动 (严格保留用户要求的 office 关睿频策略，其余档位全开睿频)"""
    office_no_boost = get_office_no_boost()
    mapping = {
        "office": ("power" if office_no_boost else "balance_power", not office_no_boost),
        "balanced": ("balance_performance", True),
        "boost": ("performance", True),
        "custom": ("performance", True),
    }
    if name not in mapping:
        return
    epp, boost = mapping[name]
    apply_epp(epp)
    apply_cpu_boost(boost)
    log(f"档位联动已应用: {name} (EPP={epp}, 睿频={'开' if boost else '关'})")


def _invalidate_gpu_limits():
    _gpu_limits["t"] = 0.0
    invalidate_ec_cache()

    def _delayed():
        time.sleep(1.2)
        _gpu_limits["t"] = 0.0
        invalidate_ec_cache()

    threading.Thread(target=_delayed, daemon=True).start()


def _clean_exit_custom_mode(keep_fan_curve: bool = False):
    """完整退出自定义模式 (对齐官方 GCU 写序: 温度墙安全解锁 95°C、清 PL 槽、清 CUME/WLED/0x0706)"""
    if not keep_fan_curve:
        ec_modify(EC_REG_FAN_LATCH, FAN_LATCH_BIT, 0x00)
        ec_modify(EC_REG_FAN_CTRL, FAN_ISOLATE_BIT, 0x00)
    ec_write(EC_REG_PL1, 0)
    ec_write(EC_REG_PL2, 0)
    ec_write(EC_REG_PL4, 0)
    ec_write(EC_REG_CPU_TEMP_W, 95)     # 绝不写 0x00 (防 0°C BD PROCHOT 锁频)
    ec_modify(EC_REG_AC_WLED, WLED_BIT, 0x00)
    ec_modify(EC_REG_CUSTOM, CUME_BIT, 0x00)
    ec_write(EC_REG_CUSTOM_FLAG, 0x40)


def sanitize_custom_power(cfg: dict) -> dict:
    cur = {**DEFAULT_CUSTOM_POWER, **(load_state().get("custom_power") or {})}
    if cfg:
        for k in DEFAULT_CUSTOM_POWER:
            if k in cfg and cfg[k] is not None:
                cur[k] = cfg[k]
    pl1 = max(15, min(175, int(cur["pl1"])))
    pl2 = max(pl1, min(175, int(cur["pl2"])))
    pl4 = max(min(220, pl2 + 20), min(220, int(cur["pl4"])))    # 硬保护: PL4 >= PL2 + 20W
    temp_limit = max(75, min(97, int(cur["temp_limit"])))
    gpu_db_en = bool(cur["gpu_db_enabled"])
    gpu_db_w = max(5, min(25, int(cur["gpu_db_watts"]))) if gpu_db_en else 0
    gpu_ctgp = max(0, min(65, int(cur["gpu_ctgp_offset"])))
    return {
        "pl1": pl1, "pl2": pl2, "pl4": pl4, "temp_limit": temp_limit,
        "gpu_db_enabled": gpu_db_en, "gpu_db_watts": gpu_db_w, "gpu_ctgp_offset": gpu_ctgp,
    }


def _apply_custom_power_ec(p: dict) -> bool:
    """写入自定义模式 EC 寄存器 (经 Phase 1 实测验证)"""
    ok = True
    ok &= ec_write(EC_REG_CUSTOM_FLAG, 0x41)
    ok &= ec_modify(EC_REG_AC_WLED, WLED_BIT, WLED_BIT)
    ok &= ec_modify(EC_REG_CUSTOM, CUME_BIT, CUME_BIT)
    ok &= ec_modify(EC_REG_PROFILE, PROFILE_CLEAR, 0x10)
    ok &= ec_modify(EC_REG_MODE_INDEX, 0x1E, 0x10)

    # CPU PL1/PL2/PL4 + AMD 温度墙 (bit7 启用)
    ok &= ec_write(EC_REG_PL1, p["pl1"])
    ok &= ec_write(EC_REG_PL2, p["pl2"])
    ok &= ec_write(EC_REG_PL4, p["pl4"])
    ok &= ec_write(EC_REG_CPU_TEMP_W, 0x80 | (p["temp_limit"] & 0x7F))

    # GPU cTGP / Dynamic Boost
    ok &= ec_write(EC_REG_GPU_DB_FLAG, 0xFF)
    ok &= ec_write(EC_REG_GPU_CTRL, 0x07 if p["gpu_db_enabled"] else 0x05)
    ok &= ec_write(EC_REG_GPU_TGP_OFF, p["gpu_ctgp_offset"])
    ok &= ec_write(EC_REG_GPU_DB_MAX, p["gpu_db_watts"] if p["gpu_db_enabled"] else 0)

    trigger_pmsf()
    return ok


def set_turbo_silent(silent: bool, persist: bool = True) -> dict:
    """设置狂暴子模式: True=静音狂暴 (95°C/75W ETPP), False=高能狂暴 (97°C/105W ETPP)"""
    if not FEATURES_CACHE.get("turbo_submode"):
        return {"ok": False, "error": "本机 EC 不支持狂暴子模式"}
    with _profile_lock:
        ensure_ap_exist()
        ok = ec_modify(EC_REG_TURBO_SUB, 0x01, 0x01 if silent else 0x00)
        if ok:
            trigger_pmsf()
            if persist:
                state_update(turbo_silent=bool(silent))
            _invalidate_gpu_limits()
        rb = ec_read(EC_REG_TURBO_SUB)
        actual = bool(rb & 1) if rb is not None else None
        log(f"狂暴子模式 -> {'静音狂暴' if silent else '高能狂暴'}: {'OK' if ok else 'FAIL'} (0x0728=0x{rb or 0:02X})")
        return {"ok": bool(ok and actual == bool(silent)), "turbo_silent": actual}


def set_profile(name: str, link: bool = True, persist: bool = True, apply_curve: bool = True) -> dict:
    global _profile_seen
    if name not in ALL_PROFILES:
        return {"ok": False, "error": f"未知档位 {name}"}
    if name == "custom" and not FEATURES_CACHE.get("custom_power"):
        return {"ok": False, "error": "本机 EC 不支持自定义功耗模式"}
    with _profile_lock:
        ensure_ap_exist()
        st = load_state()
        cur_p = ec_read(EC_REG_PROFILE)
        if cur_p is None:
            return {"ok": False, "error": "EC 读失败"}
        save_baseline("profile_reg", f"0x{cur_p:02X}")

        if name == "custom":
            cp = sanitize_custom_power(st.get("custom_power") or {})
            ok = _apply_custom_power_ec(cp)
            # 若用户已开启自定义风扇曲线，同步锁存 (启动/唤醒恢复时由 _restore_extras 统一写一次防重复)
            fc = st.get("fan_curve")
            if apply_curve and isinstance(fc, dict) and fc.get("enabled"):
                _apply_fan_curve_ec(sanitize_fan_curve_cfg(fc))
            elif not (isinstance(fc, dict) and fc.get("enabled")):
                ec_write(EC_REG_FAN_RAMP, 0x00)
        else:
            # 退出自定义模式并恢复内置三档
            fc = st.get("fan_curve")
            keep_curve = isinstance(fc, dict) and bool(fc.get("enabled"))
            need_clean = (
                ((ec_read(EC_REG_CUSTOM) or 0) & CUME_BIT) != 0
                or ((ec_read(EC_REG_AC_WLED) or 0) & WLED_BIT) != 0
                or (ec_read(EC_REG_CUSTOM_FLAG) == 0x41)
            )
            if need_clean:
                _clean_exit_custom_mode(keep_fan_curve=keep_curve)

            # 写入核心模式位 0x0751 (保留 bit6 强冷位)
            cur_p = ec_read(EC_REG_PROFILE)
            if cur_p is None:
                return {"ok": False, "error": "EC 读失败"}
            target = (cur_p & ~PROFILE_CLEAR & 0xFF) | PROFILE_BITS[name]
            ok = ec_write_verified(EC_REG_PROFILE, target, PROFILE_CLEAR)
            if ok:
                # 同步官方联动寄存器: 0x07AB 模式索引 (保留 Logo 位 0xE1), 0x045B, 0x0787
                ec_modify(EC_REG_MODE_INDEX, 0x1E, 0x10 if name == "boost" else 0x00)
                ec_write(EC_REG_SILENT_TRIG, 1 if name == "office" else 0)
                if not keep_curve:
                    ec_write(EC_REG_FAN_RAMP, 0x00)
                # 狂暴档恢复静音/高能子模式
                if name == "boost" and FEATURES_CACHE.get("turbo_submode"):
                    ts = bool(st.get("turbo_silent", False))
                    ec_modify(EC_REG_TURBO_SUB, 0x01, 0x01 if ts else 0x00)
                # 恢复内置 GPU 握手基线 (0x0743=0x07, 0x0745=0xFF)
                if need_clean:
                    ec_write(EC_REG_GPU_DB_FLAG, 0xFF)
                    ec_write(EC_REG_GPU_CTRL, 0x07)
                    ec_write(EC_REG_GPU_TGP_OFF, 0)
                    ec_write(EC_REG_GPU_DB_MAX, 25)
                trigger_pmsf()

        if ok:
            _profile_seen = name
            if persist:
                kv = {"profile": name}
                ac = is_ac_online()
                if ac is True:
                    kv["profile_ac"] = name
                elif ac is False and name in ("office", "balanced"):
                    kv["profile_dc"] = name
                state_update(**kv)
            _invalidate_gpu_limits()
            if link:
                apply_profile_actions(name)
    log(f"性能模式 -> {name}: {'OK' if ok else 'FAIL'}")
    return {"ok": ok, "profile": name if ok else None}


def set_custom_power(cmd: dict) -> dict:
    """更新自定义 CPU/GPU 功耗墙参数；若当前就在自定义模式或 apply_now=True 则立即写入 EC"""
    if not FEATURES_CACHE.get("custom_power"):
        return {"ok": False, "error": "本机 EC 不支持自定义功耗模式"}
    with _profile_lock:
        cp = sanitize_custom_power(cmd)
        state_update(custom_power=cp)
        apply_now = cmd.get("apply_now")
        cur_prof = get_profile()
        if apply_now is True or (apply_now is None and cur_prof == "custom"):
            r = set_profile("custom", link=True)
            return {"ok": r.get("ok", False), "custom_power": cp, "profile": r.get("profile"),
                    **({} if r.get("ok") else {"error": r.get("error") or "EC 写入失败"})}
        return {"ok": True, "custom_power": cp, "profile": cur_prof}


# ================================================================ 物理模式键 & OSD
def show_profile_osd(name: str):
    meta = PROFILE_OSD.get(name)
    if not meta:
        return
    icon, label = meta

    def _run():
        run_user = "/run/user"
        if not os.path.isdir(run_user):
            return
        for entry in os.listdir(run_user):
            if not entry.isdigit() or int(entry) < 1000:
                continue
            uid = int(entry)
            bus = f"{run_user}/{uid}/bus"
            if not os.path.exists(bus):
                continue
            try:
                pw = pwd.getpwuid(uid)
            except KeyError:
                continue
            env = {
                "PATH": "/usr/local/bin:/usr/bin:/bin",
                "HOME": pw.pw_dir,
                "DBUS_SESSION_BUS_ADDRESS": f"unix:path={bus}",
            }
            kw = {"env": env, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "timeout": 2}
            if os.geteuid() == 0:
                kw.update(user=uid, group=pw.pw_gid, extra_groups=[])
            try:
                r = subprocess.run(
                    ["busctl", "--user", "call",
                     "org.kde.plasmashell", "/org/kde/osdService",
                     "org.kde.osdService", "showText", "ss", icon, label],
                    **kw,
                )
                if r.returncode == 0:
                    continue
            except Exception:
                pass
            try:
                subprocess.run(
                    ["notify-send", "-a", "机械革命控制台", "-i", icon, "-t", "1800",
                     "-h", "string:x-canonical-private-synchronous:mrv-profile", label],
                    **kw,
                )
            except Exception:
                pass

    threading.Thread(target=_run, daemon=True).start()


def cycle_profile():
    with _profile_lock:
        cur = get_profile()
        ac = is_ac_online()
        cycle = PROFILE_CYCLE_DC if ac is False else PROFILE_CYCLE_AC
        if cur in cycle:
            nxt = cycle[(cycle.index(cur) + 1) % len(cycle)]
        else:
            nxt = "balanced" if cur == "office" else "office"
        r = set_profile(nxt)
    if r.get("ok"):
        show_profile_osd(nxt)
    return r


def find_wmi_hotkey_dev():
    base = "/sys/class/input"
    if not os.path.isdir(base):
        return None
    for entry in sorted(os.listdir(base)):
        if not entry.startswith("event"):
            continue
        if read_text(f"{base}/{entry}/device/name") == WMI_HOTKEY_NAME:
            path = f"/dev/input/{entry}"
            if os.path.exists(path):
                return path
    return None


def mode_key_loop():
    last_press = 0.0
    announced = None
    while True:
        dev = find_wmi_hotkey_dev()
        if not dev:
            if announced is not False:
                log(f"未找到 {WMI_HOTKEY_NAME} 输入设备, 等待热插拔...")
                announced = False
            time.sleep(5)
            continue
        try:
            with open(dev, "rb", buffering=0) as f:
                if announced != dev:
                    log(f"物理模式键监听就绪: {dev} ({WMI_HOTKEY_NAME}, KEY_F14)")
                    announced = dev
                while True:
                    data = f.read(INPUT_EVENT_SIZE)
                    if not data or len(data) < INPUT_EVENT_SIZE:
                        break
                    _sec, _usec, etype, code, val = struct.unpack(INPUT_EVENT_FMT, data)
                    if etype == EV_KEY and code == KEY_F14 and val == 1:
                        now = time.monotonic()
                        if now - last_press < 0.4:
                            continue
                        last_press = now
                        r = cycle_profile()
                        log(f"物理模式键触发切换 -> {r.get('profile')}: {'OK' if r.get('ok') else r.get('error')}")
        except OSError as e:
            log(f"WARN 物理模式键监听中断 ({dev}): {e}")
            announced = None
            time.sleep(3)


# ================================================================ RamFan1 自定义风扇曲线
def _sanitize_curve_points(pts) -> list:
    if not isinstance(pts, list) or len(pts) < 2:
        return [dict(p) for p in DEFAULT_FAN_CURVE_POINTS]
    clean = []
    for p in pts[:10]:
        if isinstance(p, dict):
            t = max(20, min(100, int(p.get("temp", 50))))
            d = max(0, min(100, int(p.get("duty", 50))))
            clean.append({"temp": t, "duty": d})
    if len(clean) < 2:
        return [dict(p) for p in DEFAULT_FAN_CURVE_POINTS]
    clean.sort(key=lambda x: x["temp"])
    # 数学上严格保证 n<=10 个点全落在 [20, 100] 且相邻间隔 >= 4°C，单调非递减，点 0 duty=0
    n = len(clean)
    out = []
    for i, item in enumerate(clean):
        lo = 20 if i == 0 else out[-1]["temp"] + 4
        hi = 100 - 4 * (n - 1 - i)
        t = max(lo, min(hi, item["temp"]))
        d = 0 if i == 0 else item["duty"]
        if out and d < out[-1]["duty"]:
            d = out[-1]["duty"]
        out.append({"temp": t, "duty": d})
    return out


def sanitize_fan_curve_cfg(cfg: dict) -> dict:
    st = load_state()
    base = {**DEFAULT_FAN_CURVE_CFG, **(st.get("fan_curve") if isinstance(st.get("fan_curve"), dict) else {})}
    if cfg:
        if "enabled" in cfg and cfg["enabled"] is not None:
            base["enabled"] = bool(cfg["enabled"])
        if "linked" in cfg and cfg["linked"] is not None:
            base["linked"] = bool(cfg["linked"])
        if "ramp_ms" in cfg and cfg["ramp_ms"] is not None:
            base["ramp_ms"] = max(100, min(2000, int(cfg["ramp_ms"])))
        if "cpu_curve" in cfg and cfg["cpu_curve"]:
            base["cpu_curve"] = _sanitize_curve_points(cfg["cpu_curve"])
        if "gpu_curve" in cfg and cfg["gpu_curve"]:
            base["gpu_curve"] = _sanitize_curve_points(cfg["gpu_curve"])
    base["cpu_curve"] = _sanitize_curve_points(base["cpu_curve"])
    base["gpu_curve"] = _sanitize_curve_points(base["gpu_curve"])
    return base


def _build_ramfan1_rows(pts: list, is_gpu: bool = False):
    """对齐 OpenRevo 实测 16 槽线性插值 (0, 30..100°C 每 5°C 一档) + 防拉风箱滞回"""
    pts = _sanitize_curve_points(pts)
    up = [0] + [30 + (i - 1) * 5 for i in range(1, 16)]      # [0, 30, 35, ..., 100]
    down = [0] * 16
    for i in range(1, 16):
        t = up[i]
        hyst = 8 if t <= 55 else 5
        down[i] = max(down[i - 1], max(0, t - hyst))

    duty = [0] * 16
    for step in range(1, 16):
        t = up[step]
        if t <= pts[0]["temp"]:
            d_pct = pts[0]["duty"]
        elif t >= pts[-1]["temp"]:
            d_pct = pts[-1]["duty"]
        else:
            d_pct = pts[-1]["duty"]
            for i in range(len(pts) - 1):
                p1, p2 = pts[i], pts[i + 1]
                if p1["temp"] <= t <= p2["temp"]:
                    span = p2["temp"] - p1["temp"]
                    frac = (t - p1["temp"]) / span if span > 0 else 0.0
                    d_pct = p1["duty"] + frac * (p2["duty"] - p1["duty"])
                    break
        raw = min(200, (round(d_pct * 2.0) // 2) * 2)
        duty[step] = max(0, raw)

    # 强制单调非递减 + 槽 0 必为 0 (EC 铁律)
    duty[0] = 0
    for i in range(1, 16):
        if duty[i] < duty[i - 1]:
            duty[i] = duty[i - 1]
    # GPU RamFan1p5 尾部控制槽 0x0F5D-0x0F5F (13..15) 绝不可写 0 (必须 >= 0xA0)
    if is_gpu:
        tail = max(160, duty[12], duty[15])
        duty[13] = max(duty[13], tail)
        duty[14] = max(duty[14], tail)
        duty[15] = tail
    return up, down, duty


def _release_fan_curve_ec():
    ec_modify(EC_REG_FAN_LATCH, FAN_LATCH_BIT, 0x00)
    ec_modify(EC_REG_FAN_CTRL, FAN_ISOLATE_BIT, 0x00)
    ec_write(EC_REG_FAN_RAMP, 0x00)
    log("RamFan1 自定义曲线已释放，交还 EC 固件自动温控")


def _apply_fan_curve_ec(cfg: dict) -> bool:
    """将 RamFan1 10 点曲线插值写入 0x0F00-0x0F5F 并按位锁存 0x07C6 bit2"""
    if not FEATURES_CACHE.get("ramfan1"):
        return False
    cpu_up, cpu_dn, cpu_du = _build_ramfan1_rows(cfg["cpu_curve"], is_gpu=False)
    if cfg.get("linked", True):
        gpu_up, gpu_dn, gpu_du = _build_ramfan1_rows(cfg["cpu_curve"], is_gpu=True)
    else:
        gpu_up, gpu_dn, gpu_du = _build_ramfan1_rows(cfg["gpu_curve"], is_gpu=True)

    # Pre-latch: 先清 0x07C6 bit2
    ec_modify(EC_REG_FAN_LATCH, FAN_LATCH_BIT, 0x00)
    # 置独立双风扇表 bit7 (本机双温源在线)
    ec_modify(EC_REG_FAN_CTRL, FAN_ISOLATE_BIT, FAN_ISOLATE_BIT)

    # 设置平滑响应斜率 (0x80 | step_100ms)
    step = max(1, min(127, int(cfg.get("ramp_ms", 200)) // 100))
    ec_write(EC_REG_FAN_RAMP, 0x80 | step)

    for base_up, base_dn, base_du, (up, dn, du) in (
        (0x0F00, 0x0F10, 0x0F20, (cpu_up, cpu_dn, cpu_du)),
        (0x0F30, 0x0F40, 0x0F50, (gpu_up, gpu_dn, gpu_du)),
    ):
        for i in range(16):
            ec_write(base_up + i, up[i])
        for i in range(1, 16):      # 绝不写 tempDown[0]
            ec_write(base_dn + i, dn[i])
        for i in range(16):
            ec_write(base_du + i, du[i])

    # Post-latch: 仅置位 0x07C6 bit2
    ok = ec_modify(EC_REG_FAN_LATCH, FAN_LATCH_BIT, FAN_LATCH_BIT)
    log(f"RamFan1 自定义风扇曲线已写入并锁存 (linked={cfg.get('linked')}, ramp={step*100}ms): {'OK' if ok else 'FAIL'}")
    return ok


def set_fan_curve(cmd: dict) -> dict:
    if not FEATURES_CACHE.get("ramfan1"):
        return {"ok": False, "error": "本机 EC 不支持 RamFan1 自定义风扇曲线"}
    cfg = sanitize_fan_curve_cfg(cmd)
    with _profile_lock:
        ensure_ap_exist()
        if cfg["enabled"]:
            ok = _apply_fan_curve_ec(cfg)
            if ok and guard:
                guard.watchdog_tripped = False
        else:
            _release_fan_curve_ec()
            ok = True
            if guard:
                guard.watchdog_tripped = False
        if ok:
            state_update(fan_curve=cfg)
            invalidate_ec_cache()
    return {"ok": ok, "fan_curve": cfg}


# ================================================================ 风扇强冷 & 安全看门狗
def fan_boost_get():
    v = ec_read(EC_REG_PROFILE)
    return None if v is None else bool(v & FAN_BOOST_BIT)


def fan_boost_set(on: bool) -> bool:
    with _profile_lock:
        cur = ec_read(EC_REG_PROFILE)
        if cur is None:
            return False
        target = (cur | FAN_BOOST_BIT) if on else (cur & ~FAN_BOOST_BIT & 0xFF)
        if target == cur:
            return True
        return ec_write_verified(EC_REG_PROFILE, target, FAN_BOOST_BIT)


class ThermalGuard(threading.Thread):
    """用户强冷 + 高温自动强冷 (迟滞) + Fn+1 硬件强冷同步 + RamFan1 低转速安全看门狗"""

    def __init__(self):
        super().__init__(daemon=True)
        st = load_state()
        self.stop_evt = threading.Event()
        self.lock = threading.Lock()
        self.user_boost = bool(st.get("fan_boost"))
        self.guard = {**GUARD_DEFAULT, **(st.get("fan_guard") or {})}
        self.auto_active = False
        self.ec_boost = None
        self._last_hw_boost = None
        self._ec_poll_tick = 0
        self._zero_rpm_strikes = 0
        self.watchdog_tripped = False

    def current_temps(self):
        return hw_temp_c("temp1_input"), hw_temp_c("temp2_input")

    def current_temp(self):
        t1, t2 = self.current_temps()
        vals = [x for x in (t1, t2) if x is not None]
        return max(vals) if vals else None

    def wanted(self):
        return self.user_boost or self.auto_active

    def apply(self, force_read=True):
        want = self.wanted()
        cur = fan_boost_get() if force_read else self.ec_boost
        if cur is not None and cur != want:
            ok = fan_boost_set(want)
            log(f"风扇全速模式 -> {'开' if want else '关'}: {'OK' if ok else 'FAIL'}")
            cur = fan_boost_get()
        self.ec_boost = cur
        self._last_hw_boost = cur

    def _check_fan_curve_watchdog(self, t_cpu, t_gpu):
        """RamFan1 低转速保护: 按各自温源核对 (>=60°C 且对应风扇连续 3 次 0 RPM 时自动释放交还 EC)"""
        st = load_state()
        fc = st.get("fan_curve")
        if not (isinstance(fc, dict) and fc.get("enabled")):
            self._zero_rpm_strikes = 0
            return
        f1 = hw_int("fan1_input")
        f2 = hw_int("fan2_input")
        cpu_stalled = (t_cpu is not None and t_cpu >= 60.0 and f1 == 0)
        gpu_stalled = (t_gpu is not None and t_gpu >= 60.0 and f2 == 0 and not gpu_suspended())
        if cpu_stalled or gpu_stalled:
            self._zero_rpm_strikes += 1
            if self._zero_rpm_strikes >= 3:
                log(f"!! 看门狗保护: 高温下检测到风扇停转 (CPU={t_cpu}°C/f1={f1}, GPU={t_gpu}°C/f2={f2}), 自动释放自定义曲线交还 EC!")
                with _profile_lock:
                    _release_fan_curve_ec()
                fc["enabled"] = False
                state_update(fan_curve=fc)
                invalidate_ec_cache()
                self.watchdog_tripped = True
                self._zero_rpm_strikes = 0
        else:
            self._zero_rpm_strikes = 0

    def run(self):
        while not self.stop_evt.is_set():
            try:
                t_cpu, t_gpu = self.current_temps()
                vals = [x for x in (t_cpu, t_gpu) if x is not None]
                temp = max(vals) if vals else None
                self._check_fan_curve_watchdog(t_cpu, t_gpu)
                with self.lock:
                    g = self.guard
                    auto_changed = False
                    if not g["enabled"] or temp is None:
                        if self.auto_active:
                            log("高温自动强冷已停用")
                            auto_changed = True
                        self.auto_active = False
                    elif not self.auto_active and temp >= g["on"]:
                        self.auto_active = True
                        auto_changed = True
                        log(f"!! 温度 {temp:.0f}°C >= {g['on']}°C, 自动开启强冷")
                    elif self.auto_active and temp <= g["off"]:
                        self.auto_active = False
                        auto_changed = True
                        log(f"温度回落到 {temp:.0f}°C <= {g['off']}°C, 交还 EC 固件曲线")

                    self._ec_poll_tick += 1
                    if auto_changed:
                        self.apply(force_read=True)
                    elif self._ec_poll_tick % 3 == 0:
                        # 每 6 秒核对一次 0x0751 bit6, 检测 Fn+1 硬件强冷按键切换而非强行掰回
                        cur = fan_boost_get()
                        if cur is not None:
                            if self._last_hw_boost is not None and cur != self._last_hw_boost and not self.auto_active:
                                log(f"检测到硬件强冷键 (Fn+1) 切换: {self._last_hw_boost} -> {cur}, 同步状态")
                                self.user_boost = cur
                                state_update(fan_boost=cur)
                                self.ec_boost = cur
                                self._last_hw_boost = cur
                            elif cur != self.wanted():
                                self.apply(force_read=False)
                            else:
                                self.ec_boost = cur
                                self._last_hw_boost = cur
            except Exception as e:
                log(f"WARN ThermalGuard: {e}")
            self.stop_evt.wait(GUARD_POLL)

    def set_user(self, on: bool) -> dict:
        with self.lock:
            self.user_boost = on
            state_update(fan_boost=on)
            self.apply(force_read=True)
            ok = self.ec_boost == self.wanted()
        return {"ok": ok, "mode": self.mode(), **({} if ok else {"error": "EC 写入失败"})}

    def set_guard(self, enabled=None, on=None, off=None) -> dict:
        with self.lock:
            g = dict(self.guard)
            if enabled is not None:
                g["enabled"] = bool(enabled)
            if on is not None:
                g["on"] = int(on)
            if off is not None:
                g["off"] = int(off)
            if not (60 <= g["off"] < g["on"] <= 95):
                return {"ok": False, "error": "需满足 60 <= 关闭温度 < 开启温度 <= 95"}
            self.guard = g
            state_update(fan_guard=g)
        return {"ok": True, "fan_guard": g}

    def mode(self):
        if self.user_boost:
            return "boost"
        return "auto-boost" if self.auto_active else "auto"

    def shutdown(self):
        self.stop_evt.set()
        with self.lock:
            temp = self.current_temp()
            if self.auto_active and not self.user_boost and (temp is None or temp < self.guard["on"]):
                self.auto_active = False
                self.apply(force_read=True)
                log("退出: 撤销自动强冷")


# ================================================================ 电池限充 (Charge Hold + 官方三档)
HOLD_MINUTES = 7 * 24 * 60      # 10080 分钟 = 7 天 (关机依然持续拦充, 到期自动解除)
HOLD_BAND = 5                   # 电量回落 5% 恢复充电


class ChargeHoldManager:
    """Uniwill 50 系定时充电保持 (0x07F4-0x07F6) + 旧机型 0x07B9 回退 + 官方三档 BAT0/charge_types"""

    def __init__(self):
        self.lock = threading.Lock()
        self.supported_hold = False
        self.last_note = ""

    def detect(self):
        cv = read_charge_voltage()
        gfid = FEATURES_CACHE.get("identity", {}).get("gfid") or 0
        self.supported_hold = bool(cv and cv.get("recognized") and gfid > 0)
        if self.supported_hold:
            log(f"电池限充通道: 定时充电保持 (0x07F4-0x07F6), 电压特征={cv['cells']}S {cv['target_mv']}/{cv['request_mv']}mV")
        else:
            log("电池限充通道: 回退传统 0x07B9")

    def _read_hold(self):
        hi, lo, tgt = ec_read(EC_REG_HOLD_HI), ec_read(EC_REG_HOLD_LO), ec_read(EC_REG_HOLD_TGT)
        if None in (hi, lo, tgt):
            return None, None
        return (hi << 8) | lo, tgt

    def _write_hold(self, minutes: int) -> bool:
        if minutes <= 0:
            ok = ec_write(EC_REG_HOLD_LO, 0) and ec_write(EC_REG_HOLD_HI, 0) and ec_write(EC_REG_HOLD_TGT, 0)
            return ok
        # 顺序铁律: 先写 target=100 再写时间 (否则 EC 会默认 target=30% 导致强制放电!)
        ok = ec_write(EC_REG_HOLD_TGT, 100)
        ok &= ec_write(EC_REG_HOLD_HI, (minutes >> 8) & 0xFF)
        ok &= ec_write(EC_REG_HOLD_LO, minutes & 0xFF)
        return ok

    def enforce(self, force: bool = False) -> bool:
        if not self.supported_hold:
            return True
        with self.lock:
            st = load_state()
            limit = int(st.get("charge_limit") or 100)
            mins, tgt = self._read_hold()
            if mins is None:
                return False
            any_hold = (mins > 0)
            held = (mins > 0 and tgt == 100)
            ac = is_ac_online()
            soc_s = read_text(f"{BAT_DIR}/capacity")
            soc = int(soc_s) if (soc_s and soc_s.isdigit()) else ec_read(0x04AB)

            # 不限充 / 离电 / 电量低于下限 -> 立刻解除充电保持
            if limit >= 100 or ac is False or (soc is not None and soc < limit and not (held and soc > limit - HOLD_BAND)):
                if any_hold or force:
                    ok = self._write_hold(0)
                    msg = f"解除充电保持 (SOC={soc}%, limit={limit}%, AC={ac})"
                    if msg != self.last_note:
                        log(f"[ChargeHold] {msg}")
                        self.last_note = msg
                    return ok
                return True

            # 插电且 SOC >= limit (或处于滞后区间且已保持) -> 维持/续期 7 天保持
            if ac is True and soc is not None and (soc >= limit or (held and soc > limit - HOLD_BAND)):
                if not held or mins < HOLD_MINUTES - 60 or mins > HOLD_MINUTES or force:
                    ok = self._write_hold(HOLD_MINUTES)
                    msg = f"拦截充电中 (SOC={soc}% >= {limit}%, 降至 {limit - HOLD_BAND}% 复充, 7天保持={'OK' if ok else 'FAIL'})"
                    if msg != self.last_note:
                        log(f"[ChargeHold] {msg}")
                        self.last_note = msg
                    return ok
            return True

    def set_limit(self, pct: int, persist: bool = True) -> dict:
        if not (40 <= pct <= 100):
            return {"ok": False, "error": "限充阈值需在 40-100% 之间"}
        if persist:
            state_update(charge_limit=pct)
        if self.supported_hold:
            # 同步 0x07B9 供状态对齐 (100% 写 0x00!), 真正拦截靠 0x07F4-0x07F6
            ec_write(EC_REG_CHARGE, 0x00 if pct >= 100 else (pct & 0x7F))
            ok = self.enforce(force=True)
            invalidate_ec_cache()
            st_d = self.status_dict()
            return {"ok": ok, "limit": pct, "backend": "charge_hold", "blocked": st_d["blocked"],
                    **({} if ok else {"error": "EC 写入失败"})}
        # 传统 0x07B9 机型: 修复 100% 必须写 0x00
        cur = ec_read(EC_REG_CHARGE)
        if cur is None:
            return {"ok": False, "error": "EC 读失败"}
        save_baseline("charge_reg", f"0x{cur:02X}")
        raw = 0x00 if pct >= 100 else (pct & 0x7F)
        ok = ec_write_verified(EC_REG_CHARGE, raw, 0x7F)
        invalidate_ec_cache()
        return {"ok": ok, "limit": pct, "backend": "ec_07b9", "blocked": False}

    def status_dict(self) -> dict:
        st = load_state()
        limit = int(st.get("charge_limit") or 100)
        if self.supported_hold:
            mins, tgt = self._read_hold()
            held = bool(mins is not None and mins > 0 and tgt == 100)
            return {
                "backend": "charge_hold",
                "limit_pct": limit,
                "resume_pct": max(35, limit - HOLD_BAND) if limit < 100 else 100,
                "blocked": held,
                "minutes_left": mins if held else 0,
            }
        v = ec_read(EC_REG_CHARGE)
        hw_lim = None if v is None else ((v & 0x7F) or 100)
        return {
            "backend": "ec_07b9",
            "limit_pct": hw_lim if hw_lim is not None else limit,
            "resume_pct": max(35, (hw_lim or limit) - HOLD_BAND) if (hw_lim or limit) < 100 else 100,
            "blocked": bool(v is not None and (v & 0x80)),
            "minutes_left": 0,
        }


charge_mgr = ChargeHoldManager()


def get_battery_mode() -> dict:
    p = f"{BAT_DIR}/charge_types"
    txt = read_text(p)
    if not txt:
        return {"supported": False, "current": None, "options": []}
    opts, cur = [], None
    for tok in txt.split():
        if tok.startswith("[") and tok.endswith("]"):
            name = tok[1:-1]
            cur = name
            opts.append(name)
        else:
            opts.append(tok)
    return {"supported": True, "current": cur, "options": opts}


def set_battery_mode(mode: str, persist: bool = True) -> dict:
    if mode not in VALID_BAT_MODES:
        return {"ok": False, "error": f"电池保护模式仅支持: {', '.join(VALID_BAT_MODES)}"}
    p = f"{BAT_DIR}/charge_types"
    if not os.path.exists(p):
        return {"ok": False, "error": "本机不支持 BAT0/charge_types"}
    try:
        with open(p, "w") as f:
            f.write(mode)
        if persist:
            state_update(battery_mode=mode)
        invalidate_ec_cache()
        log(f"官方电池保护档位 -> {mode}: OK")
        return {"ok": True, "battery_mode": mode}
    except OSError as e:
        return {"ok": False, "error": str(e)}


# ================================================================ RGB 灯效 (ITE 8291 + sysfs 同步)
HIDIOCSFEATURE_8 = 0xC0084806
_ite_lock = threading.Lock()
_kbd_live = {"effect": "solid", "brightness": 80, "rgb": [120, 200, 160]}
_kbd_last_sysfs_br50 = None

RAINBOW_PALETTE = (
    (255, 0, 0),
    (255, 127, 0),
    (255, 255, 0),
    (0, 255, 0),
    (0, 255, 255),
    (0, 80, 255),
    (180, 0, 255),
)


def find_ite8291():
    for p in sorted(_glob.glob("/sys/bus/hid/devices/*048D:*")):
        hids = sorted(_glob.glob(f"{p}/hidraw/hidraw*"))
        if hids:
            dev = f"/dev/{os.path.basename(hids[0])}"
            if os.path.exists(dev):
                return dev, p
    return None, None


def _sync_kbd_from_sysfs():
    """如果用户通过 Fn+F6/F7 或 KDE 面板改变了内核 ite_8291 亮度，同步回 _kbd_live"""
    global _kbd_last_sysfs_br50
    _, sysfs_dir = find_ite8291()
    if not sysfs_dir:
        return
    br_s = read_text(f"{sysfs_dir}/leds/rgb:kbd_backlight/brightness")
    if br_s is None or not br_s.isdigit():
        return
    br50 = int(br_s)
    if _kbd_last_sysfs_br50 is not None and br50 != _kbd_last_sysfs_br50:
        br200 = round(br50 * PWM_MAX / 50)
        _kbd_live["brightness"] = br200
        if br200 == 0:
            _kbd_live["effect"] = "off"
        elif _kbd_live["effect"] == "off":
            _kbd_live["effect"] = "solid"
    _kbd_last_sysfs_br50 = br50


def ite8291_apply(effect: str, brightness: int, rgb: list) -> bool:
    global _kbd_last_sysfs_br50
    dev, sysfs_dir = find_ite8291()
    if not dev:
        return False
    buf_ctrl = f"{sysfs_dir}/controls/buffer_input" if sysfs_dir else None
    if buf_ctrl and os.path.exists(buf_ctrl):
        try:
            with open(buf_ctrl, "w") as f:
                f.write("1")
        except OSError:
            pass

    br200 = max(0, min(int(brightness), PWM_MAX))
    br50 = 0 if (effect == "off" or br200 == 0) else max(1, min(50, round(br200 * 50 / PWM_MAX)))
    r200, g200, b200 = (max(0, min(int(x), PWM_MAX)) for x in (rgb or (120, 200, 160))[:3])
    r255 = round(r200 * 255 / PWM_MAX)
    g255 = round(g200 * 255 / PWM_MAX)
    b255 = round(b200 * 255 / PWM_MAX)

    def send_ctrl(fd, pkt):
        buf = bytearray(pkt)
        fcntl.ioctl(fd, HIDIOCSFEATURE_8, buf)

    with _ite_lock:
        if sysfs_dir and os.path.exists(f"{sysfs_dir}/leds/rgb:kbd_backlight/brightness"):
            try:
                with open(f"{sysfs_dir}/leds/rgb:kbd_backlight/brightness", "w") as f:
                    f.write(str(br50))
                _kbd_last_sysfs_br50 = br50
            except OSError:
                pass
        fd = os.open(dev, os.O_RDWR)
        try:
            if effect == "off" or br50 == 0:
                send_ctrl(fd, [0x08, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
            elif effect == "rainbow":
                for idx, (pr, pg, pb) in enumerate(RAINBOW_PALETTE, start=1):
                    send_ctrl(fd, [0x14, 0x00, idx, pr, pg, pb, 0x00, 0x00])
                send_ctrl(fd, [0x08, 0x02, 0x03, 0x05, br50, 0x08, 0x01, 0x01])
            else:
                # 最后字节 save=0x01 让 ITE 8291 记住单色配置
                send_ctrl(fd, [0x08, 0x02, 0x33, 0x00, br50, 0x00, 0x00, 0x01])
                row_pkt = bytes([0x00, 0x00]) + bytes([b255] * 21) + bytes([g255] * 21) + bytes([r255] * 21)
                for row in range(6):
                    send_ctrl(fd, [0x16, 0x00, row, 0x00, 0x00, 0x00, 0x00, 0x00])
                    os.write(fd, row_pkt)
        finally:
            os.close(fd)
    return True


def led_write(name, value):
    try:
        with open(f"{LED_DIR}/{name}", "w") as f:
            f.write(value)
        return True
    except OSError:
        return False


def kbd_set(brightness=None, rgb=None, effect=None, persist=True) -> dict:
    st = load_state()
    cur_eff = st.get("kbd_effect") or _kbd_live["effect"] or "solid"
    cur_br = st.get("kbd_brightness") if st.get("kbd_brightness") is not None else _kbd_live["brightness"]
    cur_rgb = st.get("kbd_rgb") or _kbd_live["rgb"] or [120, 200, 160]

    target_rgb = [max(0, min(int(x), PWM_MAX)) for x in rgb[:3]] if rgb is not None else list(cur_rgb)
    if effect is not None:
        target_eff = effect
    elif brightness is not None:
        if int(brightness) == 0:
            target_eff = "off"
        elif cur_eff == "off":
            target_eff = "solid"
        else:
            target_eff = cur_eff
    else:
        target_eff = cur_eff if cur_eff != "off" else "solid"

    if brightness is not None:
        target_br = max(0, min(int(brightness), PWM_MAX))
    elif target_eff == "off":
        target_br = 0
    else:
        target_br = int(cur_br) if int(cur_br or 0) > 0 else 100

    if target_br == 0:
        target_eff = "off"

    out = {"ok": True, "effect": target_eff, "brightness": target_br, "max": PWM_MAX, "rgb": target_rgb}

    ite_dev, _ = find_ite8291()
    if ite_dev:
        try:
            ite8291_apply(target_eff, target_br, target_rgb)
        except Exception as e:
            log(f"WARN ITE8291 写入失败: {e}")
            out["ok"], out["error"] = False, str(e)

    p_rain = f"{INOU_DIR}/rainbow_animation"
    if os.path.exists(p_rain):
        try:
            with open(p_rain, "w") as f:
                f.write("1" if target_eff == "rainbow" else "0")
        except OSError:
            pass
    if os.path.exists(f"{LED_DIR}/multi_intensity") and target_eff != "rainbow":
        led_write("multi_intensity", f"{target_rgb[0]} {target_rgb[1]} {target_rgb[2]}")
    if os.path.exists(f"{LED_DIR}/brightness"):
        led_write("brightness", str(target_br))

    _kbd_live.update(effect=target_eff, brightness=target_br, rgb=target_rgb)

    if persist and out.get("ok"):
        kv = {"kbd_rgb": target_rgb, "kbd_effect": target_eff}
        if target_br > 0 and target_eff != "off":
            kv["kbd_brightness"] = target_br
            kv["kbd_restore"] = target_br
        try:
            state_update(**kv)
        except Exception as e:
            log(f"WARN kbd persist: {e}")

    return out


def toggle_sysfs(name: str, enable: bool, persist: bool = True) -> dict:
    if name not in TOGGLES:
        return {"ok": False, "error": f"不允许的开关 {name}"}
    p = f"{INOU_DIR}/{name}"
    if not os.path.exists(p):
        return {"ok": False, "error": f"不支持 {name}"}
    try:
        with open(p, "w") as f:
            f.write("1" if enable else "0")
        if persist:
            with _state_lock:
                st = load_state()
                toggles = dict(st.get("toggles") or {})
                toggles[name] = bool(enable)
                st["toggles"] = toggles
                save_state(st)
        return {"ok": True, name: enable}
    except OSError as e:
        return {"ok": False, "error": str(e)}


# ================================================================ 离电关灯 + AC/DC 电源监听
class AcLedGuard:
    def __init__(self):
        self.lock = threading.Lock()
        self.enabled = load_state().get("ac_led_off", False)
        self.last_ac = None

    def _turn_off_for_battery(self, tag: str):
        cur_br = _kbd_live.get("brightness", 0)
        if isinstance(cur_br, int) and cur_br > 0:
            state_update(kbd_restore=cur_br)
        kbd_set(effect="off", brightness=0, persist=False)
        log(f"{tag}: 关闭背光")

    def _restore_for_ac(self):
        time.sleep(0.6)
        st = load_state()
        eff = st.get("kbd_effect") or "solid"
        if eff != "off":
            restore_br = st.get("kbd_brightness") or st.get("kbd_restore") or 100
            restore_rgb = st.get("kbd_rgb") or _kbd_live.get("rgb") or [120, 200, 160]
            kbd_set(effect=eff, brightness=restore_br, rgb=restore_rgb, persist=False)
            log(f"插电: 恢复背光 ({eff}, 亮度={restore_br})")

    def set_enabled(self, enable: bool):
        with self.lock:
            self.enabled = bool(enable)
            self.last_ac = None
        self.poll()

    def poll(self):
        with self.lock:
            ac = is_ac_online()
            if ac is None:
                return
            # 电源插拔变化时立刻同步 Charge Hold
            if self.last_ac is not None and ac != self.last_ac:
                charge_mgr.enforce(force=True)
                # 离电保护: 若当前处于狂暴/自定义模式，自动切到离电偏好 (office/balanced)
                if not ac:
                    cur_p = get_profile()
                    if cur_p in ("boost", "custom"):
                        dc_pref = load_state().get("profile_dc") or "office"
                        if dc_pref not in ("office", "balanced"):
                            dc_pref = "office"
                        log(f"检测到拔电 ({cur_p} -> {dc_pref})")
                        set_profile(dc_pref, persist=False)
                else:
                    ac_pref = load_state().get("profile_ac")
                    if ac_pref in ALL_PROFILES and ac_pref != get_profile():
                        log(f"检测到插电，恢复插电偏好档位: {ac_pref}")
                        set_profile(ac_pref, persist=False)

            if self.enabled:
                if self.last_ac is None:
                    if not ac:
                        self._turn_off_for_battery("离电(初始)")
                elif ac != self.last_ac:
                    if ac:
                        self._restore_for_ac()
                    else:
                        self._turn_off_for_battery("离电")
            self.last_ac = ac


ac_led_guard = None


# ================================================================ Mux
MUX_PATH = "\\_SB.PCI0.SBRG.EC0"


def mux_query() -> dict:
    out = acpi_method(f"{MUX_PATH}.DGPS")
    mapping = {"0x0": "dGPU(独显直连)", "0x1": "iGPU(混合输出)", "0x2": "查询成功但状态未知"}
    return {"ok": not out.startswith("Error"), "raw": out, "state": mapping.get(out, out)}


def mux_switch(mode: int) -> dict:
    out = acpi_method(f"{MUX_PATH}.IGPS", str(mode))
    ok = not out.startswith("Error")
    return {"ok": ok, "raw": out,
            "note": "切换后需重启系统完成显示输出切换" if ok else "ACPI 调用失败"}


# ================================================================ 机型能力探测
def gpu_name() -> str:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=8).stdout.strip()
        name = out.splitlines()[0] if out else ""
        return name.replace("NVIDIA GeForce ", "").replace(" GPU", "")
    except Exception:
        return ""


def probe_features(dsdt: dict) -> dict:
    ident = mrvmodel.identity(ec_read)
    model = mrvmodel.match_model(ident, mrvmodel.load_models())
    ec_presets = read_ec_presets()
    ppt_source, ppt = mrvmodel.cpu_ppt(ident, model)
    # 优先使用实机 EC 出厂预设表 (避免旧校准残留误导)
    if ec_presets and all(k in ec_presets for k in ("office", "balanced", "boost")):
        ppt = {k: ec_presets[k]["pl2"] for k in ("office", "balanced", "boost")}
        ppt_source = "ec_factory"
    gates = mrvmodel.gates(ident, dsdt, ec_read(EC_REG_PROFILE) is not None)
    dmi = "/sys/class/dmi/id"
    ec_ver_maj, ec_ver_min = ec_read(0x0454), ec_read(0x047D)
    sup6 = ec_read(0x078E) or 0
    gfid = ident.get("gfid") or 0
    cv = read_charge_voltage()
    feats = {
        "version": VERSION,
        "product": read_text(f"{dmi}/product_name") or "Uniwill Platform",
        "vendor": read_text(f"{dmi}/sys_vendor") or "",
        "barebone_id": ec_read(0x0740),
        "ec_version": f"{ec_ver_maj}.{ec_ver_min}" if None not in (ec_ver_maj, ec_ver_min) else None,
        "identity": ident,
        "model": {"id": model["id"], "name": model["name"]} if model else None,
        "dsdt": dsdt,
        "gates": gates,
        "profile": gates["profile"]["ok"],
        "charge": gates["charge"]["ok"],
        "charge_hold": bool(cv and cv.get("recognized") and gfid > 0),
        "battery_modes": get_battery_mode()["supported"],
        "turbo_submode": bool(gfid >= 25 and dsdt.get("PMSF")),
        "custom_power": bool(gates["profile"]["ok"] and gfid >= 23),
        "ramfan1": bool((sup6 & 0x40) and gates["profile"]["ok"] and ec_read(0x044F) is not None),
        "ec_presets": ec_presets,
        "fan": bool(HW),
        "rgb": bool(find_ite8291()[0]) or os.path.exists(f"{LED_DIR}/multi_intensity"),
        "rainbow": bool(find_ite8291()[0]) or os.path.exists(f"{INOU_DIR}/rainbow_animation"),
        "breathing": os.path.exists(f"{INOU_DIR}/breathing_in_suspend"),
        "fn_lock": os.path.exists(f"{INOU_DIR}/fn_lock"),
        "super_key": os.path.exists(f"{INOU_DIR}/super_key_enable"),
        "touchpad_toggle": os.path.exists(f"{INOU_DIR}/touchpad_toggle_enable"),
        "logo_light": False,
        "fan_boost": gates["fan_boost"]["ok"],
        "ec_channel": "wkbc" if EC_VIA_WKBC else "mmio",
        "cpu_model": ident["cpu"],
        "gpu_name": gpu_name(),
        "cpu_max_mhz": (v := read_text("/sys/devices/system/cpu/cpu0/cpufreq/amd_pstate_max_freq")
                        or read_text("/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq")) and int(v) // 1000,
        "cpu_ppt_table": ppt,
        "cpu_ppt_source": ppt_source,
    }
    out = acpi_method(f"{MUX_PATH}.DGPS") if gates["mux"]["ok"] else "Error: gated"
    feats["mux"] = not out.startswith("Error") and out in ("0x0", "0x1", "0x2", "0xaa", "0x55")
    return feats


# ================================================================ 实时遥测
RAPL_PATH = "/sys/devices/virtual/powercap/intel-rapl/intel-rapl:0/energy_uj"
_last_energy = None
_last_energy_t = 0.0
_last_power_w = None


def cpu_info():
    global _last_energy, _last_energy_t, _last_power_w
    freqs = []
    for p in _glob.glob("/sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq"):
        try:
            with open(p) as f:
                freqs.append(int(f.read().strip()) / 1000)
        except (OSError, ValueError):
            continue
    info = {"freq_avg_mhz": None, "freq_max_mhz": None, "power_w": _last_power_w}
    if freqs:
        info["freq_avg_mhz"] = round(sum(freqs) / len(freqs))
        info["freq_max_mhz"] = round(max(freqs))

    try:
        with open(RAPL_PATH) as f:
            e = int(f.read().strip())
        now = time.monotonic()
        if _last_energy is not None and now - _last_energy_t >= 0.4:
            duj = e - _last_energy
            if duj >= 0:
                _last_power_w = round(duj / (now - _last_energy_t) / 1e6, 1)
                info["power_w"] = _last_power_w
            _last_energy, _last_energy_t = e, now
        elif _last_energy is None:
            _last_energy, _last_energy_t = e, now
    except (OSError, ValueError):
        pass
    return info


_gpu_limits = {"t": 0.0, "v": {}}
_gpu_sample = {"t": 0.0, "v": {}}
_nv_pci = None


def nvidia_pci_dir():
    global _nv_pci
    if _nv_pci is None:
        _nv_pci = ""
        for p in _glob.glob("/sys/bus/pci/devices/*"):
            try:
                with open(f"{p}/vendor") as f, open(f"{p}/class") as g:
                    if f.read().strip() == "0x10de" and g.read().strip().startswith("0x03"):
                        _nv_pci = p
                        break
            except OSError:
                continue
    return _nv_pci


def gpu_suspended() -> bool:
    p = nvidia_pci_dir()
    if not p:
        return False
    return read_text(f"{p}/power/runtime_status") == "suspended"


def gpu_info():
    if gpu_suspended():
        return {"suspended": True}
    now = time.monotonic()
    if now - _gpu_sample["t"] < 2.2 and _gpu_sample["v"]:
        return dict(_gpu_sample["v"])
    out = {}
    try:
        csv = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total,clocks.sm,"
             "utilization.gpu,power.draw,power.max_limit",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5).stdout.strip()
        f = [x.strip() for x in csv.split(",")]
        if len(f) >= 6:
            out.update({"mem_used_mb": float(f[0]), "mem_total_mb": float(f[1]),
                        "clock_mhz": float(f[2]), "util_pct": float(f[3]),
                        "draw_w": float(f[4]), "max_limit_w": float(f[5])})
    except Exception:
        pass
    if not out:
        return {"error": "nvidia-smi 不可用"}

    if now - _gpu_limits["t"] > 60:
        try:
            q = subprocess.run(["nvidia-smi", "-q", "-d", "POWER"],
                               capture_output=True, text=True, timeout=8).stdout

            def grab(key):
                for line in q.splitlines():
                    if key in line:
                        try:
                            return float(line.split(":")[1].strip().split()[0])
                        except (IndexError, ValueError):
                            return None

            _gpu_limits["v"] = {"current_limit_w": grab("Current Power Limit"),
                                "max_limit_w": grab("Max Power Limit")}
            _gpu_limits["t"] = now
        except Exception:
            pass
    for k, v in _gpu_limits["v"].items():
        if out.get(k) is None:
            out[k] = v
    _gpu_sample["v"] = dict(out)
    _gpu_sample["t"] = now
    return out


# ================================================================ 校准器
_LOAD_CODE = ("import hashlib, time\nd = b'x' * 16384\nend = time.time() + 60\n"
              "while time.time() < end:\n    hashlib.sha256(d).digest()\n")


class Calibrator(threading.Thread):
    SETTLE_S, RAMP_S, MEASURE_S, COOL_S = 5, 8, 12, 15
    TEMP_ABORT = 99.0

    def __init__(self):
        super().__init__(daemon=True)
        self.state = {"running": True, "step": "准备", "result": None, "error": None}

    def _energy(self):
        with open(RAPL_PATH) as f:
            return int(f.read().strip()), time.time()

    def run(self):
        orig = get_profile()
        procs, result = [], {}
        try:
            for i, prof in enumerate(PROFILE_BITS):
                self.state["step"] = f"{prof} {i + 1}/{len(PROFILE_BITS)}"
                if not set_profile(prof, link=False, persist=False).get("ok"):
                    raise RuntimeError(f"切换到 {prof} 失败")
                time.sleep(self.SETTLE_S)
                procs = [subprocess.Popen([sys.executable, "-c", _LOAD_CODE]) for _ in range(os.cpu_count() or 1)]
                time.sleep(self.RAMP_S)
                e0, t0 = self._energy()
                for _ in range(self.MEASURE_S):
                    time.sleep(1)
                    temp = guard.current_temp()
                    if temp is not None and temp >= self.TEMP_ABORT:
                        raise RuntimeError(f"温度 {temp:.0f}°C 过高, 中止校准")
                e1, t1 = self._energy()
                result[prof] = round((e1 - e0) / (t1 - t0) / 1e6)
                for p in procs:
                    p.kill()
                procs = []
                log(f"校准 {prof}: CPU 功耗墙 ≈{result[prof]} W")
                time.sleep(self.COOL_S)
            ident = FEATURES_CACHE["identity"]
            mrvmodel.save_calibration(ident, result)
            self.state["result"] = result
        except Exception as e:
            self.state["error"] = str(e)
            log(f"校准失败: {e}")
        finally:
            for p in procs:
                p.kill()
            if orig in ALL_PROFILES:
                set_profile(orig, link=False, persist=False)
            self.state.update(running=False, step="完成" if not self.state["error"] else "失败")


calibrator = None


def start_calibration() -> dict:
    global calibrator
    gate = FEATURES_CACHE.get("gates", {}).get("calibrate", {})
    if not gate.get("ok"):
        return {"ok": False, "error": gate.get("why") or "不支持校准"}
    if calibrator and calibrator.state["running"]:
        return {"ok": False, "error": "校准正在进行"}
    calibrator = Calibrator()
    calibrator.start()
    return {"ok": True, "calibration": calibrator.state}


# ================================================================ 综合状态
def battery_info():
    out = {}
    for key, name in (("capacity_pct", "capacity"), ("status", "status"), ("cycles", "cycle_count")):
        v = read_text(f"{BAT_DIR}/{name}")
        if v is None:
            out[key] = None
        else:
            try:
                out[key] = int(v) if key != "status" else v
            except ValueError:
                out[key] = None
    out["ac_online"] = is_ac_online()
    v_now = read_text(f"{BAT_DIR}/voltage_now")
    out["voltage_v"] = round(int(v_now) / 1e6, 2) if (v_now and v_now.isdigit()) else None
    c_full = read_text(f"{BAT_DIR}/charge_full") or read_text(f"{BAT_DIR}/energy_full")
    c_des = read_text(f"{BAT_DIR}/charge_full_design") or read_text(f"{BAT_DIR}/energy_full_design")
    if c_full and c_des and c_full.isdigit() and c_des.isdigit() and int(c_des) > 0:
        out["health_pct"] = round(100.0 * int(c_full) / int(c_des), 1)
    else:
        out["health_pct"] = None
    bm = get_battery_mode()
    out["battery_mode"] = bm["current"]
    out["battery_modes"] = bm["options"]
    return out


def _read_ec_snapshot_cached():
    now = time.monotonic()
    with _ec_cache_lock:
        if now - _ec_cache["t"] < 3.0 and _ec_cache["data"]:
            return dict(_ec_cache["data"])
        need_hold = (now - _ec_hold_cache["t"] >= 15.0) or (_ec_hold_cache["data"] is None)
        need_volt = (now - _ec_volt_cache["t"] >= 60.0) or (_ec_volt_cache["data"] is None)
        cached_hold = _ec_hold_cache["data"]
        cached_volt = _ec_volt_cache["data"]

    prof = get_profile()
    t_raw = ec_read(EC_REG_CPU_TEMP_R)
    hold_d = charge_mgr.status_dict() if need_hold else cached_hold
    volt_d = read_charge_voltage() if need_volt else cached_volt
    snap = {
        "profile": prof,
        "tpp_w": ec_read(EC_REG_ETPP),
        "db_w": ec_read(EC_REG_DBAP),
        "ctgp_base_w": ec_read(EC_REG_CTWA),
        "cpu_temp_limit_c": (t_raw & 0x7F) if t_raw is not None else None,
        "turbo_silent": bool((ec_read(EC_REG_TURBO_SUB) or 0) & 1),
        "fan_curve_latched": bool((ec_read(EC_REG_FAN_LATCH) or 0) & FAN_LATCH_BIT),
        "charge_hold": hold_d,
        "charge_voltage": volt_d,
    }
    with _ec_cache_lock:
        _ec_cache["data"] = snap
        _ec_cache["t"] = now
        if need_hold:
            _ec_hold_cache["data"] = hold_d
            _ec_hold_cache["t"] = now
        if need_volt:
            _ec_volt_cache["data"] = volt_d
            _ec_volt_cache["t"] = now
    return dict(snap)


def status():
    _sync_kbd_from_sysfs()
    snap = _read_ec_snapshot_cached()
    profile = snap["profile"]
    st_saved = load_state()
    cp = sanitize_custom_power(st_saved.get("custom_power") or {})
    fc = sanitize_fan_curve_cfg(st_saved.get("fan_curve") if isinstance(st_saved.get("fan_curve"), dict) else {})
    ppt_table = FEATURES_CACHE.get("cpu_ppt_table") or {}
    cpu_ppt_w = cp["pl1"] if profile == "custom" else ppt_table.get(profile)

    bat = battery_info()
    bat["charge_voltage"] = snap["charge_voltage"]
    ch = snap["charge_hold"]

    return {
        "version": VERSION,
        "profile": profile,
        "turbo_silent": snap["turbo_silent"],
        "office_no_boost": get_office_no_boost(),
        "custom_power": cp,
        "fan_curve": {**fc, "latched": snap["fan_curve_latched"],
                      "watchdog_tripped": bool(guard and guard.watchdog_tripped)},
        "platform": {
            "tpp_w": snap["tpp_w"],
            "db_w": snap["db_w"],
            "ctgp_base_w": snap["ctgp_base_w"],
            "cpu_ppt_w": cpu_ppt_w,
            "cpu_temp_limit_c": snap["cpu_temp_limit_c"],
            "cpu_ppt_source": "custom" if profile == "custom" else FEATURES_CACHE.get("cpu_ppt_source"),
        },
        "cpu_boost": read_text(CPU_BOOST_PATH) == "1" if os.path.exists(CPU_BOOST_PATH) else None,
        "gpu": gpu_info(),
        "cpu": cpu_info(),
        "fan1_rpm": hw_int("fan1_input"),
        "fan2_rpm": hw_int("fan2_input"),
        "pwm1": hw_int("pwm1"),
        "pwm2": hw_int("pwm2"),
        "cpu_temp": hw_temp_c("temp1_input"),
        "gpu_temp": hw_temp_c("temp2_input"),
        "charge_limit_pct": ch["limit_pct"],
        "charge_hold": ch,
        "fan_mode": guard.mode(),
        "fan_boost_ec": guard.ec_boost,
        "fan_guard": guard.guard,
        "overheat_guard": guard.auto_active,
        "kbd_rgb": " ".join(str(x) for x in (_kbd_live.get("rgb") or [120, 200, 160])),
        "kbd_brightness": str(0 if _kbd_live.get("effect") == "off" else _kbd_live.get("brightness", 80)),
        "kbd_rainbow": _kbd_live.get("effect") == "rainbow",
        "toggles": {n: read_text(f"{INOU_DIR}/{n}") == "1" for n in TOGGLES
                    if os.path.exists(f"{INOU_DIR}/{n}")},
        "battery": bat,
        "ac_led_off": ac_led_guard.enabled if ac_led_guard else False,
        "calibration": calibrator.state if calibrator else None,
        "features": FEATURES_CACHE,
    }


# ================================================================ 后台守护循环
def _boottime_gap():
    try:
        return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)
    except Exception:
        return 0.0


def profile_watch_loop():
    """睡眠唤醒自愈 + 外部档位同步 + 定时充电保持周期巡检"""
    global _profile_seen
    last_gap = _boottime_gap()
    charge_tick = 0
    while True:
        try:
            cur_gap = _boottime_gap()
            if cur_gap - last_gap > 2.0:
                log(f"检测到系统睡眠唤醒 (休眠时长 ≈{cur_gap - last_gap:.0f}s), 正在恢复硬件状态...")
                last_gap = cur_gap
                time.sleep(2)
                ensure_ap_exist()
                st = load_state()
                prof = st.get("profile")
                if prof in ALL_PROFILES:
                    set_profile(prof, persist=False, apply_curve=False)
                _restore_extras()
                if ac_led_guard:
                    with ac_led_guard.lock:
                        ac_led_guard.last_ac = None
                    ac_led_guard.poll()
            else:
                last_gap = cur_gap

            with _profile_lock:
                cur = get_profile()
                if cur != _profile_seen:
                    if _profile_seen is not None and cur in ALL_PROFILES:
                        log(f"检测到档位变化 {_profile_seen} -> {cur} (外部), 同步联动")
                        state_update(profile=cur)
                        _invalidate_gpu_limits()
                        apply_profile_actions(cur)
                    _profile_seen = cur

            charge_tick += 1
            if charge_tick >= 6:        # 每 30 秒巡检一次 Charge Hold
                charge_tick = 0
                charge_mgr.enforce(force=False)
        except Exception as e:
            log(f"WARN profile watch: {e}")
        time.sleep(5)


def ac_poll_loop():
    while True:
        try:
            ac_led_guard.poll()
        except Exception as e:
            log(f"WARN AcLedGuard: {e}")
        time.sleep(5)


# ================================================================ IPC
def handle_cmd(cmd):
    op = cmd.get("op")
    if op == "status":
        return status()
    if op == "profile":
        val = cmd.get("value", "")
        return cycle_profile() if val in ("cycle", "next") else set_profile(val)
    if op == "turbo_silent":
        return set_turbo_silent(bool(cmd.get("value")))
    if op == "custom_power":
        return set_custom_power(cmd)
    if op == "office_no_boost":
        val = bool(cmd.get("value"))
        state_update(office_no_boost=val)
        if get_profile() == "office":
            apply_profile_actions("office")
        return {"ok": True, "office_no_boost": val}
    if op == "fan_curve":
        return set_fan_curve(cmd)
    if op == "charge":
        return charge_mgr.set_limit(int(cmd.get("value", 100)))
    if op == "battery_mode":
        return set_battery_mode(str(cmd.get("value", "")))
    if op == "kbd":
        return kbd_set(cmd.get("brightness"), cmd.get("rgb"), cmd.get("effect"))
    if op == "fan":
        val = cmd.get("value", "auto")
        if val in ("auto", "boost"):
            return guard.set_user(val == "boost")
        return {"ok": False, "error": "fan 取值: auto | boost"}
    if op == "fan_guard":
        return guard.set_guard(cmd.get("enabled"), cmd.get("on"), cmd.get("off"))
    if op == "mux":
        sub = cmd.get("value", "query")
        if sub == "query":
            return mux_query()
        if sub == "igpu":
            return {"ok": False, "error": "纯集显模式本机尚未实现"}
        if sub in ("dgpu", "standard"):
            if not cmd.get("confirm"):
                return {"ok": False, "error": "Mux 切换需要 confirm:true 并准备重启"}
            return mux_switch(1 if sub == "dgpu" else 0)
        return {"ok": False, "error": "mux 子命令: query|dgpu|standard"}
    if op == "toggle":
        return toggle_sysfs(cmd.get("name", ""), bool(cmd.get("value")))
    if op == "calibrate":
        return start_calibration()
    if op == "ac_led_off":
        enable = bool(cmd.get("value"))
        state_update(ac_led_off=enable)
        ac_led_guard.set_enabled(enable)
        return {"ok": True, "ac_led_off": enable}
    return {"ok": False, "error": f"未知操作 {op}"}


WRITE_GROUPS = ("sudo", "admin", "wheel", "mrv")


def is_read_only(cmd) -> bool:
    op = cmd.get("op")
    return op == "status" or (op == "mux" and cmd.get("value", "query") == "query")


def uid_may_write(uid: int) -> bool:
    if uid == 0:
        return True
    try:
        pw = pwd.getpwuid(uid)
    except KeyError:
        return False
    for name in WRITE_GROUPS:
        try:
            g = grp.getgrnam(name)
        except KeyError:
            continue
        if pw.pw_gid == g.gr_gid or pw.pw_name in g.gr_mem:
            return True
    return False


def recv_json(conn):
    buf = b""
    while True:
        chunk = conn.recv(65536)
        if not chunk:
            raise ValueError("请求不完整")
        buf += chunk
        try:
            return json.loads(buf.decode())
        except ValueError:
            if len(buf) > 1 << 20:
                raise ValueError("请求过大")


def handle_conn(conn):
    try:
        conn.settimeout(15)
        creds = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _pid, uid, _gid = struct.unpack("3i", creds)
        try:
            cmd = recv_json(conn)
            if not isinstance(cmd, dict):
                raise ValueError("请求格式错误")
            if not is_read_only(cmd) and not uid_may_write(uid):
                resp = {"ok": False, "error": "权限不足: 需要 root 或 sudo/mrv 组成员"}
                log(f"REFUSE uid={uid} op={cmd.get('op')}")
            else:
                resp = handle_cmd(cmd)
        except Exception as e:
            resp = {"ok": False, "error": str(e)}
        conn.sendall(json.dumps(resp).encode())
    except OSError:
        pass
    finally:
        conn.close()


def serve():
    os.makedirs(RUN_DIR, exist_ok=True)
    if os.path.exists(SOCK_PATH):
        os.unlink(SOCK_PATH)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(SOCK_PATH)
    os.chmod(SOCK_PATH, 0o666)
    srv.listen(16)
    log(f"IPC 就绪: {SOCK_PATH} (mrvd v{VERSION})")
    while True:
        conn, _ = srv.accept()
        threading.Thread(target=handle_conn, args=(conn,), daemon=True).start()


# ================================================================ 启动恢复 & main
guard = None
FEATURES_CACHE = {}


def _restore_extras():
    st = load_state()
    # 官方三档电池护航
    bm = st.get("battery_mode")
    if bm in VALID_BAT_MODES:
        set_battery_mode(bm, persist=False)
    # 定时充电保持 / 限充上限
    cl = st.get("charge_limit")
    if isinstance(cl, int) and 40 <= cl <= 100:
        charge_mgr.set_limit(cl, persist=False)
    else:
        charge_mgr.enforce(force=True)
    # 自定义风扇曲线
    fc = st.get("fan_curve")
    if isinstance(fc, dict) and fc.get("enabled") and FEATURES_CACHE.get("ramfan1"):
        with _profile_lock:
            _apply_fan_curve_ec(sanitize_fan_curve_cfg(fc))
    # INOU 硬件开关
    saved_toggles = st.get("toggles")
    if isinstance(saved_toggles, dict) and saved_toggles:
        for t_name, t_val in saved_toggles.items():
            if t_name in TOGGLES and os.path.exists(f"{INOU_DIR}/{t_name}"):
                toggle_sysfs(t_name, bool(t_val), persist=False)
    else:
        cur_toggles = {n: read_text(f"{INOU_DIR}/{n}") == "1" for n in TOGGLES
                       if os.path.exists(f"{INOU_DIR}/{n}")}
        if cur_toggles:
            state_update(toggles=cur_toggles)
    # 键盘灯 (若启用了离电关灯且当前离电，直接保持熄灭不闪烁)
    try:
        if ac_led_guard and ac_led_guard.enabled and is_ac_online() is False:
            kbd_set(effect="off", brightness=0, persist=False)
        else:
            kv = {}
            eff = st.get("kbd_effect")
            if st.get("kbd_rgb"):
                kv["rgb"] = st["kbd_rgb"]
            if eff == "off":
                kv["effect"] = "off"
                kv["brightness"] = 0
            else:
                if eff:
                    kv["effect"] = eff
                if st.get("kbd_brightness") is not None:
                    kv["brightness"] = st["kbd_brightness"]
            if kv:
                kbd_set(**kv, persist=False)
    except Exception as e:
        log(f"WARN 恢复键盘灯: {e}")


def restore_on_boot():
    st = load_state()
    time.sleep(2.5)
    ensure_ap_exist()
    ac = is_ac_online()
    prof = st.get("profile")
    if ac is False and prof in ("boost", "custom"):
        prof = st.get("profile_dc") or "office"
    if prof in ALL_PROFILES:
        r = set_profile(prof, persist=False, apply_curve=False)
        log(f"开机恢复性能模式 {prof}: {r.get('ok')}")
    elif (ec_read(EC_REG_CUSTOM) or 0) & CUME_BIT:
        r = set_profile("balanced", persist=False, apply_curve=False)
        log(f"开机清除 Windows 自定义模式残留: {r.get('ok')}")
    _restore_extras()
    if ac_led_guard:
        with ac_led_guard.lock:
            ac_led_guard.last_ac = None
        ac_led_guard.poll()


def main():
    global HW, guard, ac_led_guard, EC_VIA_WKBC
    if os.geteuid() != 0:
        print("mrvd 需要 root 运行", file=sys.stderr)
        sys.exit(1)
    HW = find_uniwill_hwmon()
    log(f"hwmon: {HW}" if HW else "WARN 未找到 uniwill hwmon")
    dsdt = mrvmodel.dsdt_methods()
    EC_VIA_WKBC = bool(dsdt.get("WKBC"))
    log(f"EC 写入通道: {'WKBC 命令通道' if EC_VIA_WKBC else 'MMIO 直写'}")

    FEATURES_CACHE.update(probe_features(dsdt))
    charge_mgr.detect()

    guard = ThermalGuard()
    ac_led_guard = AcLedGuard()
    st_init = load_state()
    if st_init.get("kbd_rgb"):
        _kbd_live["rgb"] = list(st_init["kbd_rgb"])
    if st_init.get("kbd_effect"):
        _kbd_live["effect"] = st_init["kbd_effect"]
    if st_init.get("kbd_brightness") is not None:
        _kbd_live["brightness"] = 0 if _kbd_live["effect"] == "off" else int(st_init["kbd_brightness"])

    def on_term(sig, frame):
        log(f"收到信号 {sig}, 收尾...")
        guard.shutdown()
        sys.exit(0)

    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGINT, on_term)

    m = FEATURES_CACHE.get("model")
    log(f"机型: {m['name'] if m else '未收录'}; EC: {FEATURES_CACHE.get('ec_version')}; "
        f"CPU 功耗墙来源: {FEATURES_CACHE.get('cpu_ppt_source') or '无'}")

    guard.start()
    threading.Thread(target=restore_on_boot, daemon=True).start()
    threading.Thread(target=ac_poll_loop, daemon=True).start()
    threading.Thread(target=profile_watch_loop, daemon=True).start()
    threading.Thread(target=mode_key_loop, daemon=True).start()
    serve()


if __name__ == "__main__":
    main()
