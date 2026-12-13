# -*- coding: utf-8 -*-
"""mrv-gui v4.1 — PySide6 QtQuick (QML) OpenRevo-style Bento Glass Control Center."""

from collections import deque
import json
import os
import socket
import sys
import threading

from PySide6 import QtQuick
from PySide6.QtCore import Qt, QTimer, Signal, Slot, Property, QObject, QUrl
from PySide6.QtGui import QColor, QIcon, QAction, QPainter, QPixmap
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import (
    QApplication, QColorDialog, QFrame, QHBoxLayout, QLabel, QMenu,
    QSystemTrayIcon, QVBoxLayout,
)

SOCK_PATH = "/run/mrvd/mrvd.sock"
GUI_SOCK = f"/run/user/{os.getuid()}/mrv-gui.sock"
CFG_DIR = os.path.expanduser("~/.config/mrv-ctl")
CFG_FILE = os.path.join(CFG_DIR, "gui_qt.json")

MODE_NAMES = {
    "office": "静音办公",
    "balanced": "均衡模式",
    "boost": "狂暴性能",
    "custom": "自定义档",
}
MODE_COLORS = {
    "office": "#10B981",
    "balanced": "#38BDF8",
    "boost": "#F43F5E",
    "custom": "#7C6AF6",
}

FAN_PRESETS = {
    "quiet": [
        {"temp": 30, "duty": 0}, {"temp": 48, "duty": 20}, {"temp": 56, "duty": 26},
        {"temp": 64, "duty": 34}, {"temp": 70, "duty": 44}, {"temp": 76, "duty": 56},
        {"temp": 82, "duty": 70}, {"temp": 88, "duty": 84}, {"temp": 92, "duty": 94},
        {"temp": 96, "duty": 100},
    ],
    "balanced": [
        {"temp": 30, "duty": 0}, {"temp": 45, "duty": 28}, {"temp": 52, "duty": 35},
        {"temp": 58, "duty": 42}, {"temp": 64, "duty": 50}, {"temp": 70, "duty": 60},
        {"temp": 76, "duty": 72}, {"temp": 82, "duty": 84}, {"temp": 88, "duty": 94},
        {"temp": 94, "duty": 100},
    ],
    "cool": [
        {"temp": 28, "duty": 0}, {"temp": 42, "duty": 36}, {"temp": 48, "duty": 46},
        {"temp": 54, "duty": 56}, {"temp": 60, "duty": 66}, {"temp": 66, "duty": 76},
        {"temp": 72, "duty": 84}, {"temp": 78, "duty": 92}, {"temp": 84, "duty": 98},
        {"temp": 90, "duty": 100},
    ],
}


def ipc_call(cmd: dict, timeout: float = 20.0) -> dict:
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect(SOCK_PATH)
        s.sendall(json.dumps(cmd).encode())
        buf = b""
        while chunk := s.recv(65536):
            buf += chunk
        s.close()
        return json.loads(buf.decode())
    except Exception as e:
        return {"ok": False, "error": str(e)}


def load_cfg() -> dict:
    try:
        with open(CFG_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def save_cfg(cfg: dict):
    try:
        os.makedirs(CFG_DIR, exist_ok=True)
        with open(CFG_FILE, "w") as f:
            json.dump(cfg, f, indent=2)
    except OSError:
        pass


def make_app_icon() -> QIcon:
    for p in (
        "/usr/share/icons/hicolor/256x256/apps/mrv-ctl.png",
        "/usr/share/pixmaps/mrv-ctl.png",
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons", "mrv-ctl.png"),
    ):
        if os.path.exists(p):
            return QIcon(p)
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#5657F5"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(4, 4, 56, 56, 14, 14)
    p.setPen(QColor("#FFFFFF"))
    f = p.font()
    f.setPointSize(24)
    f.setBold(True)
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, "M")
    p.end()
    return QIcon(pm)


class MiniCapsule(QFrame):
    """Floating compact glass HUD pill."""
    clicked = Signal()

    def __init__(self):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._drag_pos = None
        self._press_global = None
        self._moved = False

        self.box = QFrame(self)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.box)

        lay = QHBoxLayout(self.box)
        lay.setContentsMargins(13, 6, 13, 6)
        lay.setSpacing(9)
        self.dot = QLabel()
        self.dot.setFixedSize(8, 8)
        self.lbl = QLabel("MRV · --")
        lay.addWidget(self.dot)
        lay.addWidget(self.lbl)
        self.apply_theme(True)
        self.adjustSize()

    def apply_theme(self, dark: bool):
        if dark:
            self.box.setStyleSheet("QFrame { background: rgba(26, 29, 38, 236); border: 1px solid rgba(255,255,255,36); border-radius: 15px; }")
            self.lbl.setStyleSheet("color:#F8FAFC; font-size:12px; font-weight:600; background:transparent; border:none;")
        else:
            self.box.setStyleSheet("QFrame { background: rgba(250, 251, 254, 242); border: 1px solid rgba(15,23,42,26); border-radius: 15px; }")
            self.lbl.setStyleSheet("color:#181A22; font-size:12px; font-weight:600; background:transparent; border:none;")

    def update_status(self, st: dict):
        prof = st.get("profile", "office")
        c = MODE_COLORS.get(prof, "#5657F5")
        self.dot.setStyleSheet(f"background:{c}; border-radius:4px;")
        cpu_w = (st.get("cpu") or {}).get("power_w")
        cpu_t = st.get("cpu_temp")
        gpu = st.get("gpu") or {}
        gpu_w = gpu.get("draw_w")
        gpu_t = st.get("gpu_temp")
        mname = {"office": "静音", "balanced": "均衡", "boost": "狂暴", "custom": "自定义"}.get(prof, prof)
        cw = "--" if cpu_w is None else f"{cpu_w:.0f}W"
        ct = "--" if cpu_t is None else f"{cpu_t:.0f}°"
        gw = "休眠" if gpu.get("suspended") else ("--" if gpu_w is None else f"{gpu_w:.0f}W")
        gt = "--" if gpu_t is None else f"{gpu_t:.0f}°"
        self.lbl.setText(f"{mname}  |  CPU {cw} {ct}  |  GPU {gw} {gt}")
        self.adjustSize()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press_global = event.globalPosition().toPoint()
            self._drag_pos = self._press_global - self.frameGeometry().topLeft()
            self._moved = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and (event.buttons() & Qt.LeftButton):
            gp = event.globalPosition().toPoint()
            if not self._moved and self._press_global is not None and (gp - self._press_global).manhattanLength() < 6:
                return
            self._moved = True
            if self.windowHandle():
                self.windowHandle().startSystemMove()
            else:
                self.move(gp - self._drag_pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and not self._moved:
            self.clicked.emit()
        self._drag_pos = None
        self._press_global = None
        super().mouseReleaseEvent(event)


class MrvBridge(QObject):
    """Reactive QML ↔ mrvd IPC bridge with zero-wakeup tray hibernation."""

    statusUpdated = Signal()
    wakeRequested = Signal()
    themeChanged = Signal()
    toastChanged = Signal()
    busyChanged = Signal()
    muxChanged = Signal()

    # Internal thread-safe marshalling signals
    _sigStatus = Signal(dict)
    _sigCmdDone = Signal(str, str, dict)
    _sigMux = Signal(dict)

    def __init__(self, capsule: MiniCapsule, parent=None):
        super().__init__(parent)
        self._cfg = load_cfg()
        self._dark = bool(self._cfg.get("dark_theme", True))
        self._capsule = capsule
        self._capsule.apply_theme(self._dark)
        self._main_visible = False

        self._st = {}
        self._connected = False
        self._polling = False
        self._inflight = set()
        self._toast = ""
        self._mux_state = "查询中..."
        self._mux_key = "standard"
        self._kbd_rgb = [200, 200, 200]
        self._last_limit_nonzero = 80
        self._cpu_hist = deque(maxlen=40)
        self._gpu_hist = deque(maxlen=40)

        self._sigStatus.connect(self._on_status)
        self._sigCmdDone.connect(self._on_cmd_done)
        self._sigMux.connect(self._on_mux)

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._clear_toast)

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(2500)
        self._poll_timer.timeout.connect(self.request_status)

        self.tray_boost_action = None

    # ---- Lifecycle & Zero-Wakeup Tray Polling
    def _sync_poll_state(self, immediate: bool = False):
        active = self._main_visible or self._capsule.isVisible()
        if active:
            if not self._poll_timer.isActive():
                self._poll_timer.start(2500)
            if immediate:
                self.request_status()
        else:
            if self._poll_timer.isActive():
                self._poll_timer.stop()

    @Slot(bool)
    def onMainWindowVisibleChanged(self, vis: bool):
        self._main_visible = bool(vis)
        self._sync_poll_state(immediate=self._main_visible)

    def request_status(self):
        if self._polling:
            return
        self._polling = True

        def _work():
            res = ipc_call({"op": "status"}, timeout=8.0)
            try:
                self._sigStatus.emit(res)
            except RuntimeError:
                pass

        threading.Thread(target=_work, daemon=True).start()

    def query_mux_async(self):
        def _work():
            res = ipc_call({"op": "mux", "value": "query"}, timeout=6.0)
            try:
                self._sigMux.emit(res)
            except RuntimeError:
                pass

        threading.Thread(target=_work, daemon=True).start()

    def send_cmd(self, label: str, cmd: dict):
        op = cmd.get("op") or ""
        if op in ("fan_curve", "custom_power") and op in self._inflight:
            self.showToast(f"{label} 正在执行中，请稍候...")
            return
        if op:
            self._inflight.add(op)
            if op in ("fan_curve", "custom_power"):
                self.busyChanged.emit()
        self.showToast(f"正在下发：{label}...", 10000)

        def _work():
            res = ipc_call(cmd, timeout=25.0)
            try:
                self._sigCmdDone.emit(op, label, res)
            except RuntimeError:
                pass

        threading.Thread(target=_work, daemon=True).start()

    def _on_status(self, st: dict):
        self._polling = False
        if "profile" not in st:
            self._connected = False
            self.statusUpdated.emit()
            return
        self._connected = True
        self._st = st

        pw = (st.get("cpu") or {}).get("power_w")
        if pw is not None:
            self._cpu_hist.append(float(pw))
        gpu = st.get("gpu") or {}
        if not gpu.get("suspended") and gpu.get("draw_w") is not None:
            self._gpu_hist.append(float(gpu["draw_w"]))

        rgb_s = (st.get("kbd_rgb") or "").split()
        if len(rgb_s) == 3:
            self._kbd_rgb = [int(x) for x in rgb_s]
        lim = int((st.get("charge_hold") or {}).get("limit_pct") or st.get("charge_limit_pct") or 100)
        if lim < 100:
            self._last_limit_nonzero = lim

        if self._capsule.isVisible():
            self._capsule.update_status(st)
        if self.tray_boost_action is not None:
            self.tray_boost_action.setChecked(st.get("fan_mode") == "boost")
        self.statusUpdated.emit()

    def _on_cmd_done(self, op: str, label: str, res: dict):
        self._inflight.discard(op)
        if op in ("fan_curve", "custom_power"):
            self.busyChanged.emit()
        if res.get("ok"):
            self.showToast(f"✓ {label} 已生效", 2400)
        else:
            self.showToast(f"✗ {label} 失败：{res.get('error') or res.get('raw')}", 4500)
        self.request_status()

    def _on_mux(self, res: dict):
        self._mux_state = res.get("state") or "--"
        raw = res.get("raw")
        if raw == "0x0":
            self._mux_key = "dgpu"
        elif raw == "0x1":
            self._mux_key = "standard"
        self.muxChanged.emit()

    def _clear_toast(self):
        self._toast = ""
        self.toastChanged.emit()

    @Slot(str)
    def showToast(self, text: str, ms: int = 2800):
        self._toast = text
        self.toastChanged.emit()
        self._toast_timer.start(ms)

    # ---- Theme & Window Slots
    @Property(bool, notify=themeChanged)
    def darkTheme(self) -> bool:
        return self._dark

    @Slot()
    def toggleDarkTheme(self):
        self._dark = not self._dark
        self._cfg["dark_theme"] = self._dark
        save_cfg(self._cfg)
        self._capsule.apply_theme(self._dark)
        self.themeChanged.emit()

    @Slot()
    def toggleCapsule(self):
        vis = not self._capsule.isVisible()
        self._capsule.setVisible(vis)
        if vis and self._st:
            self._capsule.update_status(self._st)
        self._cfg["capsule"] = vis
        save_cfg(self._cfg)
        self._sync_poll_state(immediate=vis)

    # ---- Action Slots for QML
    @Slot(str)
    def setProfile(self, key: str):
        self.send_cmd(f"切换至 {MODE_NAMES.get(key, key)}", {"op": "profile", "value": key})

    @Slot(bool)
    def setOfficeNoBoost(self, on: bool):
        self.send_cmd("静音档睿频策略", {"op": "office_no_boost", "value": bool(on)})

    @Slot(bool)
    def setTurboSilent(self, silent: bool):
        self.send_cmd("狂暴子模式", {"op": "turbo_silent", "value": bool(silent)})

    @Slot()
    def toggleFanBoost(self):
        cur = self._st.get("fan_mode") == "boost"
        self.send_cmd("风扇强冷", {"op": "fan", "value": "auto" if cur else "boost"})

    @Slot(str)
    def setFanMode(self, mode: str):
        self.send_cmd("风扇模式", {"op": "fan", "value": mode})

    @Slot(str)
    def setFanStrategy(self, strat: str):
        if strat == "auto":
            if self._st.get("fan_mode") == "boost":
                self.send_cmd("关闭强冷", {"op": "fan", "value": "auto"})
            if (self._st.get("fan_curve") or {}).get("enabled"):
                self.send_cmd("释放风扇曲线", {"op": "fan_curve", "enabled": False})
        elif strat == "boost":
            self.send_cmd("风扇强冷", {"op": "fan", "value": "boost"})

    @Slot(int, int, int, int, bool, int, int)
    def applyCustomPower(self, pl1: int, pl2: int, pl4: int, temp_limit: int, db_en: bool, db_w: int, ctgp: int):
        self.send_cmd("自定义功耗墙", {
            "op": "custom_power",
            "pl1": pl1, "pl2": pl2, "pl4": pl4, "temp_limit": temp_limit,
            "gpu_db_enabled": bool(db_en), "gpu_db_watts": db_w, "gpu_ctgp_offset": ctgp,
            "apply_now": True,
        })

    @Slot(str, result="QVariantList")
    def fanPreset(self, key: str):
        return [dict(p) for p in FAN_PRESETS.get(key, FAN_PRESETS["balanced"])]

    @Slot(bool, int, "QVariantList", "QVariantList")
    def applyFanCurve(self, linked: bool, ramp_ms: int, cpu_pts, gpu_pts):
        self.send_cmd("写入 RamFan1 风扇曲线 (约 6 秒)", {
            "op": "fan_curve",
            "enabled": True,
            "linked": bool(linked),
            "ramp_ms": int(ramp_ms),
            "cpu_curve": [{"temp": int(p["temp"]), "duty": int(p["duty"])} for p in cpu_pts],
            "gpu_curve": [{"temp": int(p["temp"]), "duty": int(p["duty"])} for p in gpu_pts],
        })

    @Slot(bool, int, int)
    def setFanGuard(self, enabled: bool, on_t: int, off_t: int):
        self.send_cmd("高温强冷保护", {"op": "fan_guard", "enabled": bool(enabled), "on": int(on_t), "off": int(off_t)})

    @Slot(bool)
    def toggleChargeLimit(self, on: bool):
        pct = max(40, min(95, self._last_limit_nonzero)) if on else 100
        self.setChargeLimit(pct)

    @Slot(int)
    def setChargeLimit(self, pct: int):
        if pct < 100:
            self._last_limit_nonzero = pct
        self.send_cmd(f"电池限充 {pct}%" if pct < 100 else "取消充电上限", {"op": "charge", "value": int(pct)})

    @Slot(str)
    def setBatteryMode(self, mode: str):
        self.send_cmd("官方电池护航", {"op": "battery_mode", "value": mode})

    @Slot(str)
    def setKbdEffect(self, eff: str):
        self.send_cmd("键盘灯效", {"op": "kbd", "effect": eff})

    @Slot(int)
    def setKbdBrightness(self, br: int):
        self.send_cmd("键盘亮度", {"op": "kbd", "brightness": int(br)})

    @Slot(int, int, int)
    def setKbdColor(self, r: int, g: int, b: int):
        self._kbd_rgb = [int(r), int(g), int(b)]
        self.send_cmd("键盘配色", {"op": "kbd", "rgb": self._kbd_rgb, "effect": "solid"})

    @Slot()
    def openColorDialog(self):
        r, g, b = [round(c * 255 / 200) for c in self._kbd_rgb]
        col = QColorDialog.getColor(QColor(r, g, b), None, "选择键盘背光颜色")
        if col.isValid():
            self.setKbdColor(round(col.red() * 200 / 255), round(col.green() * 200 / 255), round(col.blue() * 200 / 255))

    @Slot(bool)
    def setAcLedOff(self, on: bool):
        self.send_cmd("离电自动关灯", {"op": "ac_led_off", "value": bool(on)})

    @Slot(str, str, bool)
    def setToggle(self, key: str, title: str, val: bool):
        self.send_cmd(title, {"op": "toggle", "name": key, "value": bool(val)})

    @Slot(str)
    def commitMux(self, key: str):
        self.send_cmd("MUX 切换", {"op": "mux", "value": key, "confirm": True})

    # ---- Reactive Properties for QML
    @Property(str, notify=toastChanged)
    def toastText(self) -> str:
        return self._toast

    @Property(bool, notify=busyChanged)
    def customBusy(self) -> bool:
        return "custom_power" in self._inflight

    @Property(bool, notify=busyChanged)
    def curveBusy(self) -> bool:
        return "fan_curve" in self._inflight

    @Property(bool, notify=statusUpdated)
    def connected(self) -> bool:
        return self._connected

    @Property(str, notify=statusUpdated)
    def daemonText(self) -> str:
        if not self._connected:
            return "mrvd 未连接"
        return f"mrvd v{self._st.get('version') or '4.0'} 运行中"

    @Property(str, notify=statusUpdated)
    def modelShort(self) -> str:
        name = ((self._st.get("features") or {}).get("model") or {}).get("name") or "苍龙 16X Pro"
        return name.replace("机械革命 ", "").split("(")[0].strip()

    @Property(str, notify=statusUpdated)
    def profile(self) -> str:
        p = self._st.get("profile", "office")
        return p if p in MODE_NAMES else "office"

    @Property(str, notify=statusUpdated)
    def profileLabel(self) -> str:
        return MODE_NAMES.get(self.profile, self.profile)

    def _presets(self) -> dict:
        return (self._st.get("features") or {}).get("ec_presets") or {}

    @Property(str, notify=statusUpdated)
    def officeSub(self) -> str:
        e = self._presets().get("office") or {"pl1": 45, "temp_c": 80}
        nb = "关睿频" if self._st.get("office_no_boost", True) else "开睿频"
        return f"{e['pl1']}W · {e.get('temp_c') or 80}°C · {nb}"

    @Property(str, notify=statusUpdated)
    def balancedSub(self) -> str:
        e = self._presets().get("balanced") or {"pl1": 75, "pl2": 85, "temp_c": 95}
        return f"{e['pl1']}/{e['pl2']}W · {e.get('temp_c') or 95}°C"

    @Property(str, notify=statusUpdated)
    def boostSub(self) -> str:
        e = self._presets().get("boost") or {"pl1": 145}
        sub = "静音狂暴" if self._st.get("turbo_silent") else "高能狂暴"
        return f"{e['pl1']}W · {sub}"

    @Property(str, notify=statusUpdated)
    def customSub(self) -> str:
        cp = self._st.get("custom_power") or {}
        if cp:
            return f"{cp.get('pl1', 65)}/{cp.get('pl2', 85)}W · {cp.get('temp_limit', 88)}°C"
        return "独立功耗与温度墙"

    @Property(str, notify=statusUpdated)
    def officeSpec(self) -> str:
        e = self._presets().get("office") or {"pl1": 45, "temp_c": 80}
        return f"EC 出厂预设：PL1/PL2 {e['pl1']}W · 温度墙 {e.get('temp_c') or 80}°C"

    @Property(str, notify=statusUpdated)
    def balancedSpec(self) -> str:
        e = self._presets().get("balanced") or {"pl1": 75, "pl2": 85, "temp_c": 95}
        return f"EC 出厂预设：PL1 {e['pl1']}W / PL2 {e['pl2']}W · 温度墙 {e.get('temp_c') or 95}°C · 睿频开启"

    @Property(str, notify=statusUpdated)
    def boostSpec(self) -> str:
        e = self._presets().get("boost") or {"pl1": 145, "pl4": 174}
        return f"EC 出厂预设：PL1/PL2 {e['pl1']}W · 峰值 PL4 {e.get('pl4') or 174}W · 睿频开启"

    @Property(str, notify=statusUpdated)
    def platformSummary(self) -> str:
        plat = self._st.get("platform") or {}
        return f"平台 TPP {plat.get('tpp_w') or '--'}W  ·  GPU DB {plat.get('db_w') or '--'}W  ·  温度墙 {plat.get('cpu_temp_limit_c') or '--'}°C"

    @Property(bool, notify=statusUpdated)
    def officeNoBoost(self) -> bool:
        return bool(self._st.get("office_no_boost", True))

    @Property(bool, notify=statusUpdated)
    def capTurboSub(self) -> bool:
        return bool((self._st.get("features") or {}).get("turbo_submode", True))

    @Property(bool, notify=statusUpdated)
    def turboSilent(self) -> bool:
        return bool(self._st.get("turbo_silent", False))

    @Property(str, notify=statusUpdated)
    def cpuName(self) -> str:
        cm = ((self._st.get("features") or {}).get("cpu_model") or "CPU 处理器")
        return cm.replace("AMD ", "").replace(" 16-Core Processor", "")

    @Property(bool, notify=statusUpdated)
    def cpuBoost(self) -> bool:
        return bool(self._st.get("cpu_boost", False))

    @Property(float, notify=statusUpdated)
    def cpuTemp(self) -> float:
        t = self._st.get("cpu_temp")
        return float(t) if t is not None else -1.0

    @Property(str, notify=statusUpdated)
    def cpuPowerText(self) -> str:
        pw = (self._st.get("cpu") or {}).get("power_w")
        return "-- W" if pw is None else f"{pw:.1f} W"

    @Property(str, notify=statusUpdated)
    def cpuFreqText(self) -> str:
        c = self._st.get("cpu") or {}
        return f"均频 {c.get('freq_avg_mhz') or '--'} MHz · 峰值 {c.get('freq_max_mhz') or '--'} MHz"

    @Property(str, notify=statusUpdated)
    def cpuLimitText(self) -> str:
        plat = self._st.get("platform") or {}
        return f"功耗墙 {plat.get('cpu_ppt_w') or '--'} W · 温度墙 {plat.get('cpu_temp_limit_c') or '--'}°C"

    @Property("QVariantList", notify=statusUpdated)
    def cpuHistory(self):
        return list(self._cpu_hist)

    @Property(str, notify=statusUpdated)
    def gpuName(self) -> str:
        return (self._st.get("features") or {}).get("gpu_name") or "NVIDIA GPU"

    @Property(float, notify=statusUpdated)
    def gpuTemp(self) -> float:
        t = self._st.get("gpu_temp")
        return float(t) if t is not None else -1.0

    @Property(str, notify=statusUpdated)
    def gpuBadge(self) -> str:
        g = self._st.get("gpu") or {}
        if g.get("suspended"):
            return "D3cold 休眠"
        if g.get("error"):
            return "离线"
        lim = g.get("current_limit_w") or g.get("max_limit_w")
        return f"上限 {lim:.0f}W" if lim else "--"

    @Property(str, notify=statusUpdated)
    def gpuPowerText(self) -> str:
        g = self._st.get("gpu") or {}
        if g.get("suspended"):
            return "休眠中"
        gw = g.get("draw_w")
        return "-- W" if gw is None else f"{gw:.1f} W"

    @Property(str, notify=statusUpdated)
    def gpuClockText(self) -> str:
        g = self._st.get("gpu") or {}
        if g.get("suspended"):
            return "独显深度省电已下电"
        if g.get("error"):
            return str(g["error"])
        return f"核心 {g.get('clock_mhz') or 0:.0f} MHz · 占用 {g.get('util_pct') or 0:.0f}%"

    @Property(str, notify=statusUpdated)
    def gpuVramText(self) -> str:
        g = self._st.get("gpu") or {}
        if g.get("suspended"):
            return "显存已释放"
        if g.get("error"):
            return "显存: --"
        return f"显存 {g.get('mem_used_mb') or 0:.0f} / {g.get('mem_total_mb') or 0:.0f} MB"

    @Property("QVariantList", notify=statusUpdated)
    def gpuHistory(self):
        return list(self._gpu_hist)

    @Property(int, notify=statusUpdated)
    def fan1Rpm(self) -> int:
        return int(self._st.get("fan1_rpm") or 0)

    @Property(int, notify=statusUpdated)
    def fan2Rpm(self) -> int:
        return int(self._st.get("fan2_rpm") or 0)

    @Property(int, notify=statusUpdated)
    def fan1Pct(self) -> int:
        v = self._st.get("pwm1")
        return min(100, round(v * 100 / 255)) if isinstance(v, (int, float)) else 0

    @Property(int, notify=statusUpdated)
    def fan2Pct(self) -> int:
        v = self._st.get("pwm2")
        return min(100, round(v * 100 / 255)) if isinstance(v, (int, float)) else 0

    @Property(str, notify=statusUpdated)
    def fanMode(self) -> str:
        return self._st.get("fan_mode", "auto")

    @Property(str, notify=statusUpdated)
    def fanStrategy(self) -> str:
        fm = self.fanMode
        fc = self._st.get("fan_curve") or {}
        if fm == "boost":
            return "boost"
        if fc.get("latched") or fc.get("enabled"):
            return "curve"
        return "auto"

    @Property(str, notify=statusUpdated)
    def fanBadge(self) -> str:
        fm = self.fanMode
        fc = self._st.get("fan_curve") or {}
        if fm == "boost":
            return "全速强冷"
        if fm == "auto-boost":
            return "高温自动强冷"
        if fc.get("watchdog_tripped"):
            return "看门狗已回退 EC"
        if fc.get("latched") or fc.get("enabled"):
            return "RamFan1 曲线"
        return "EC 自动温控"

    @Property("QVariantMap", notify=statusUpdated)
    def customPower(self):
        return dict(self._st.get("custom_power") or {})

    @Property("QVariantMap", notify=statusUpdated)
    def fanCurve(self):
        return dict(self._st.get("fan_curve") or {})

    @Property("QVariantList", constant=True)
    def defaultCurve(self):
        return [dict(p) for p in FAN_PRESETS["balanced"]]

    @Property(bool, notify=statusUpdated)
    def guardEnabled(self) -> bool:
        return bool((self._st.get("fan_guard") or {}).get("enabled", True))

    @Property(int, notify=statusUpdated)
    def guardOn(self) -> int:
        return int((self._st.get("fan_guard") or {}).get("on", 88))

    @Property(int, notify=statusUpdated)
    def guardOff(self) -> int:
        return int((self._st.get("fan_guard") or {}).get("off", 78))

    @Property(int, notify=statusUpdated)
    def chargeLimit(self) -> int:
        ch = self._st.get("charge_hold") or {}
        return int(ch.get("limit_pct") or self._st.get("charge_limit_pct") or 100)

    @Property(bool, notify=statusUpdated)
    def chargeBlocked(self) -> bool:
        return bool((self._st.get("charge_hold") or {}).get("blocked", False))

    @Property(str, notify=statusUpdated)
    def chargeBadgeShort(self) -> str:
        lim = self.chargeLimit
        if self.chargeBlocked:
            return f"已拦截 ({lim}%)"
        return f"限充 {lim}%" if lim < 100 else "不限充"

    @Property(str, notify=statusUpdated)
    def chargeBadgeLong(self) -> str:
        ch = self._st.get("charge_hold") or {}
        lim = self.chargeLimit
        if self.chargeBlocked:
            hrs = int(ch.get("minutes_left") or 0) // 60
            return f"正在拦截 · 剩余 {hrs}h 自动续期"
        if lim < 100:
            return f"充至 {lim}% 停充 · 低于 {ch.get('resume_pct', lim - 5)}% 复充"
        return "不限制充电"

    @Property(str, notify=statusUpdated)
    def batHeroText(self) -> str:
        bat = self._st.get("battery") or {}
        soc = bat.get("capacity_pct")
        st_cn = {
            "Not charging": "已停止充电", "Charging": "充电中",
            "Discharging": "电池放电中", "Full": "已充满",
        }.get(bat.get("status") or "", bat.get("status") or "--")
        return f"电量 {soc if soc is not None else '--'}%  ·  {st_cn}"

    @Property(str, notify=statusUpdated)
    def batSubText(self) -> str:
        bat = self._st.get("battery") or {}
        vv = bat.get("voltage_v")
        cv = bat.get("charge_voltage") or {}
        ac = "交流供电" if bat.get("ac_online") else "电池供电"
        if cv.get("recognized"):
            return f"实时 {vv or '--'}V · 目标 {cv['target_mv']/1000:.2f}V · {ac}"
        return f"实时 {vv or '--'}V · {ac}"

    @Property(str, notify=statusUpdated)
    def batHealthLine(self) -> str:
        bat = self._st.get("battery") or {}
        h = bat.get("health_pct")
        cyc = bat.get("cycles")
        vv = bat.get("voltage_v")
        return f"健康度 {h if h is not None else '--'}%  ·  循环 {cyc if cyc is not None else '--'} 次  ·  实时电压 {vv or '--'} V"

    @Property(str, notify=statusUpdated)
    def batVoltBadge(self) -> str:
        cv = (self._st.get("battery") or {}).get("charge_voltage") or {}
        if cv.get("recognized"):
            return f"目标 {cv['target_mv']/1000:.2f}V / 满压 {cv['request_mv']/1000:.2f}V ({cv['cells']}S)"
        return "--"

    @Property(str, notify=statusUpdated)
    def batteryMode(self) -> str:
        return (self._st.get("battery") or {}).get("battery_mode") or "Standard"

    @Property(str, notify=statusUpdated)
    def kbdEffect(self) -> str:
        br = int(self._st.get("kbd_brightness") or 0)
        if br == 0:
            return "off"
        return "rainbow" if self._st.get("kbd_rainbow") else "solid"

    @Property(int, notify=statusUpdated)
    def kbdBrightness(self) -> int:
        return int(self._st.get("kbd_brightness") or 0)

    @Property(bool, notify=statusUpdated)
    def acLedOff(self) -> bool:
        return bool(self._st.get("ac_led_off", False))

    @Property("QVariantMap", notify=statusUpdated)
    def toggles(self):
        return dict(self._st.get("toggles") or {})

    @Property(str, notify=muxChanged)
    def muxState(self) -> str:
        return self._mux_state

    @Property(str, notify=muxChanged)
    def muxKey(self) -> str:
        return self._mux_key

    @Property(str, notify=statusUpdated)
    def sysInfoLine(self) -> str:
        feats = self._st.get("features") or {}
        model = feats.get("model") or {}
        ident = feats.get("identity") or {}
        caps = [
            f"定时限充(0x07F4){'✓' if feats.get('charge_hold') else '✗'}",
            f"三档护电池{'✓' if feats.get('battery_modes') else '✗'}",
            f"狂暴子模式{'✓' if feats.get('turbo_submode') else '✗'}",
            f"自定义功耗{'✓' if feats.get('custom_power') else '✗'}",
            f"RamFan1曲线{'✓' if feats.get('ramfan1') else '✗'}",
            f"MUX直连{'✓' if feats.get('mux') else '✗'}",
        ]
        return (
            f"机型档案：{model.get('name') or '未收录'}  ·  EC {feats.get('ec_version') or '--'} (GFID={ident.get('gfid')}, {feats.get('ec_channel', '--').upper()})\n"
            f"能力矩阵：{'   '.join(caps)}"
        )


def _try_wake_existing() -> bool:
    if not os.path.exists(GUI_SOCK):
        return False
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(1.0)
        s.connect(GUI_SOCK)
        s.close()
        return True
    except OSError:
        return False


def _start_single_instance_server(bridge: MrvBridge):
    def _serve():
        try:
            if os.path.exists(GUI_SOCK):
                os.unlink(GUI_SOCK)
            srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            srv.bind(GUI_SOCK)
            srv.listen(4)
            while True:
                c, _ = srv.accept()
                c.close()
                try:
                    bridge.wakeRequested.emit()
                except RuntimeError:
                    pass
        except OSError:
            pass
    threading.Thread(target=_serve, daemon=True).start()


def main():
    if _try_wake_existing():
        return
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(make_app_icon())

    capsule = MiniCapsule()
    bridge = MrvBridge(capsule, parent=app)
    capsule.clicked.connect(bridge.wakeRequested.emit)
    if bridge._cfg.get("capsule"):
        capsule.show()

    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("bridge", bridge)
    qml_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "qml", "Main.qml")
    engine.load(QUrl.fromLocalFile(qml_path))
    if not engine.rootObjects():
        sys.exit(1)

    win = engine.rootObjects()[0]

    # System tray menu
    tray = QSystemTrayIcon(make_app_icon())
    menu = QMenu()
    menu.addAction("打开控制台", bridge.wakeRequested.emit)
    menu.addSeparator()
    for k, name in (("office", "静音办公"), ("balanced", "均衡模式"), ("boost", "狂暴性能"), ("custom", "自定义档")):
        menu.addAction(f"切换 · {name}", lambda key=k: bridge.setProfile(key))
    menu.addSeparator()
    act_boost = QAction("风扇强冷", checkable=True)
    act_boost.triggered.connect(lambda checked: bridge.setFanMode("boost" if checked else "auto"))
    bridge.tray_boost_action = act_boost
    menu.addAction(act_boost)
    menu.addAction("显示/隐藏悬浮窗", bridge.toggleCapsule)
    menu.addSeparator()

    def _quit():
        bridge._poll_timer.stop()
        tray.hide()
        capsule.close()
        win.close()
        app.quit()

    menu.addAction("退出", _quit)
    menu.aboutToShow.connect(bridge.request_status)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: bridge.wakeRequested.emit() if reason == QSystemTrayIcon.Trigger else None)
    tray.show()

    _start_single_instance_server(bridge)
    bridge.query_mux_async()

    start_min = "--minimized" in sys.argv or "--tray" in sys.argv
    if not start_min:
        win.show()
    bridge._sync_poll_state(immediate=not start_min or capsule.isVisible())

    rc = app.exec()
    del engine
    sys.exit(rc)
