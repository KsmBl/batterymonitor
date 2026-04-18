from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, TypeVar

T = TypeVar("T")

@dataclass
class BatteryData:
    capacity_pct: float           # 0–100
    voltage_now_uv: int           # microvolts
    current_now_ua: int           # microamps (sign varies by driver)
    status: str                   # "Charging" | "Discharging" | "Full" | "Unknown"
    energy_now_uwh: int | None    # microwatt-hours
    energy_full_uwh: int | None
    charge_now_uah: int | None    # microamp-hours (fallback)
    charge_full_uah: int | None
    temp_tenths_c: int | None     # tenths of °C
    time_to_empty_s: int | None   # kernel-provided seconds
    time_to_full_s: int | None

    # Derived fields — populated by BatteryReader.enrich()
    voltage_v: float = field(default=0.0, init=False)
    voltage_per_cell_v: float = field(default=0.0, init=False)
    temp_c: float | None = field(default=None, init=False)
    time_remaining_s: int | None = field(default=None, init=False)
    time_remaining_label: str = field(default="–", init=False)


# Li-ion / LiPo open-circuit voltage curve: (soc_pct, v_per_cell)
# Piecewise-linear approximation — good enough for cell-count estimation.
_LIPO_CURVE: list[tuple[float, float]] = [
    (100, 4.20), (90, 4.10), (80, 3.98), (70, 3.88), (60, 3.80),
    ( 50, 3.73), (40, 3.65), (30, 3.58), (20, 3.50), (10, 3.40), (0, 3.00),
]


def _interpolate_curve(soc: float) -> float:
    soc = max(0.0, min(100.0, soc))
    for i in range(len(_LIPO_CURVE) - 1):
        s0, v0 = _LIPO_CURVE[i]
        s1, v1 = _LIPO_CURVE[i + 1]
        if s1 <= soc <= s0:
            t = (soc - s1) / (s0 - s1)
            return v1 + t * (v0 - v1)
    return _LIPO_CURVE[-1][1]


def estimate_cell_count(voltage_v: float, capacity_pct: float) -> int:
    """Estimate series cell count from pack voltage and state-of-charge.

    Interpolates the Li-ion discharge curve to find the expected per-cell
    voltage at the given SOC, then rounds (pack_voltage / v_per_cell).
    Result is clamped to [1, 12].
    """
    if voltage_v <= 0:
        return 1
    count = round(voltage_v / _interpolate_curve(capacity_pct))
    return max(1, min(12, count))


def _format_time(seconds: int | None) -> str:
    if seconds is None or seconds <= 0:
        return "–"
    h, rem = divmod(int(seconds), 3600)
    m = rem // 60
    return f"{h}h {m:02d}m" if h > 0 else f"{m}m"


class BatteryReader:
    BASE_PATH = Path("/sys/class/power_supply")

    def __init__(self, cell_count: int = 4) -> None:
        self.cell_count = cell_count
        self._bat_path: Path | None = None

    def detect_battery(self) -> Path | None:
        try:
            for entry in sorted(self.BASE_PATH.iterdir()):
                try:
                    if (entry / "type").read_text().strip() == "Battery":
                        return entry
                except OSError:
                    continue
        except OSError:
            pass
        return None

    def _read(self, filename: str, convert: Callable[[str], T]) -> T | None:
        if self._bat_path is None:
            return None
        try:
            return convert((self._bat_path / filename).read_text().strip())
        except (OSError, ValueError):
            return None

    def _read_int(self, filename: str) -> int | None:
        return self._read(filename, int)

    def _read_str(self, filename: str) -> str | None:
        return self._read(filename, str)

    def read(self) -> BatteryData | None:
        if self._bat_path is None:
            self._bat_path = self.detect_battery()
        if self._bat_path is None:
            return None
        try:
            return self._read_all()
        except OSError:
            self._bat_path = None  # re-detect next time (suspend/resume, hot-swap)
            return None

    def _read_all(self) -> BatteryData:
        voltage_now_uv = self._read_int("voltage_now") or 0
        current_now_ua = self._read_int("current_now") or 0
        status         = self._read_str("status") or "Unknown"

        energy_now_uwh  = self._read_int("energy_now")
        energy_full_uwh = self._read_int("energy_full")
        charge_now_uah  = self._read_int("charge_now")
        charge_full_uah = self._read_int("charge_full")
        temp_tenths_c   = self._read_int("temp")
        time_to_empty_s = self._read_int("time_to_empty_now")
        time_to_full_s  = self._read_int("time_to_full_now")

        # Synthesise energy from charge when energy_* files are absent
        if energy_now_uwh is None and charge_now_uah is not None and voltage_now_uv:
            v = voltage_now_uv / 1_000_000
            energy_now_uwh  = int(charge_now_uah * v)
            energy_full_uwh = int(charge_full_uah * v) if charge_full_uah else None

        capacity_pct_raw = self._read_int("capacity")
        if capacity_pct_raw is None:
            capacity_pct_raw = (
                int(energy_now_uwh * 100 / energy_full_uwh)
                if energy_now_uwh and energy_full_uwh
                else 0
            )
        capacity_pct = float(max(0, min(100, capacity_pct_raw)))

        # Discard implausibly large kernel time values (e.g. 0xFFFFFFFF)
        _week_s = 86400 * 7
        if time_to_empty_s is not None and time_to_empty_s > _week_s:
            time_to_empty_s = None
        if time_to_full_s is not None and time_to_full_s > _week_s:
            time_to_full_s = None

        return self.enrich(BatteryData(
            capacity_pct=capacity_pct,
            voltage_now_uv=voltage_now_uv,
            current_now_ua=current_now_ua,
            status=status,
            energy_now_uwh=energy_now_uwh,
            energy_full_uwh=energy_full_uwh,
            charge_now_uah=charge_now_uah,
            charge_full_uah=charge_full_uah,
            temp_tenths_c=temp_tenths_c,
            time_to_empty_s=time_to_empty_s,
            time_to_full_s=time_to_full_s,
        ))

    def enrich(self, data: BatteryData) -> BatteryData:
        data.voltage_v = data.voltage_now_uv / 1_000_000
        data.voltage_per_cell_v = data.voltage_v / self.cell_count if self.cell_count > 0 else 0.0
        data.temp_c = data.temp_tenths_c / 10.0 if data.temp_tenths_c is not None else None
        data.time_remaining_s = self._compute_time_remaining(data)
        data.time_remaining_label = _format_time(data.time_remaining_s)
        return data

    def _compute_time_remaining(self, data: BatteryData) -> int | None:
        if data.status == "Charging" and data.time_to_full_s:
            return data.time_to_full_s
        if data.status == "Discharging" and data.time_to_empty_s:
            return data.time_to_empty_s

        if data.status not in ("Charging", "Discharging"):
            return None

        current_a = abs(data.current_now_ua) / 1_000_000
        if current_a <= 0:
            return None

        power_w = current_a * (data.voltage_v if data.voltage_v > 0 else 1.0)

        if data.energy_now_uwh is not None and data.energy_full_uwh:
            now_wh  = data.energy_now_uwh  / 1_000_000
            full_wh = data.energy_full_uwh / 1_000_000
            if data.status == "Discharging":
                return int(now_wh / power_w * 3600) if now_wh > 0 else None
            remaining = full_wh - now_wh
            return int(remaining / power_w * 3600) if remaining > 0 else 0

        if data.charge_now_uah is not None and data.charge_full_uah:
            now_ah  = data.charge_now_uah  / 1_000_000
            full_ah = data.charge_full_uah / 1_000_000
            if data.status == "Discharging":
                return int(now_ah / current_a * 3600) if now_ah > 0 else None
            remaining = full_ah - now_ah
            return int(remaining / current_a * 3600) if remaining > 0 else 0

        return None
