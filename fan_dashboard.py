#!/usr/bin/env python3
"""
Fan Dashboard - Monitor y control de ventiladores ASUS en tiempo real
Requiere sudo para cambiar el perfil térmico.
Uso: sudo python3 fan_dashboard.py
"""

import curses
import time
import os
import sys
from pathlib import Path

# --- Rutas del sistema ---
HWMON_ASUS       = Path("/sys/class/hwmon/hwmon5")
HWMON_CORETEMP   = Path("/sys/class/hwmon/hwmon6")
HWMON_ACPITZ     = Path("/sys/class/hwmon/hwmon0")
HWMON_NVME       = Path("/sys/class/hwmon/hwmon3")
THERMAL_POLICY   = Path("/sys/devices/platform/asus-nb-wmi/throttle_thermal_policy")
PWM1_ENABLE      = HWMON_ASUS / "pwm1_enable"
PWM2_ENABLE      = HWMON_ASUS / "pwm2_enable"

PROFILES = {0: ("Balanceado", "Velocidad normal, balance consumo/rendimiento"),
             1: ("Turbo",     "Máxima velocidad, mayor ruido y consumo"),
             2: ("Silencioso","Mínima velocidad, puede subir temperatura")}

FAN_MAX_RPM = 5500   # RPM de referencia para la barra de progreso


def read(path, default=None):
    try:
        return Path(path).read_text().strip()
    except Exception:
        return default


def read_int(path, default=0):
    v = read(path, None)
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def get_fans():
    return {
        "CPU": read_int(HWMON_ASUS / "fan1_input"),
        "GPU": read_int(HWMON_ASUS / "fan2_input"),
    }


def get_temps():
    sensors = {}
    # Núcleos CPU
    pkg = read_int(HWMON_CORETEMP / "temp1_input") // 1000
    sensors["CPU Package"] = pkg
    for i in range(2, 10):
        p = HWMON_CORETEMP / f"temp{i}_input"
        if p.exists():
            label_p = HWMON_CORETEMP / f"temp{i}_label"
            label = read(label_p, f"Core {i-2}")
            sensors[label] = read_int(p) // 1000
    # Otros
    acpi = read_int(HWMON_ACPITZ / "temp1_input") // 1000
    if acpi:
        sensors["Placa base"] = acpi
    nvme = read_int(HWMON_NVME / "temp1_input") // 1000
    if nvme:
        sensors["NVMe SSD"] = nvme
    return sensors


def get_profile():
    return read_int(THERMAL_POLICY, 0)


def set_profile(val):
    try:
        THERMAL_POLICY.write_text(str(val))
        return True
    except PermissionError:
        return False


def bar(value, max_val, width=20, fill="█", empty="░"):
    filled = int(round(value / max_val * width))
    filled = max(0, min(filled, width))
    return fill * filled + empty * (width - filled)


def temp_color(t):
    if t < 55:
        return curses.color_pair(2)   # verde
    elif t < 75:
        return curses.color_pair(3)   # amarillo
    else:
        return curses.color_pair(4)   # rojo


def rpm_color(rpm):
    if rpm == 0:
        return curses.color_pair(5)   # gris
    elif rpm < 2000:
        return curses.color_pair(2)
    elif rpm < 3500:
        return curses.color_pair(3)
    else:
        return curses.color_pair(4)


def draw(stdscr):
    curses.curs_set(0)
    stdscr.nodelay(True)
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN,    -1)  # título
    curses.init_pair(2, curses.COLOR_GREEN,   -1)  # ok
    curses.init_pair(3, curses.COLOR_YELLOW,  -1)  # advertencia
    curses.init_pair(4, curses.COLOR_RED,     -1)  # caliente
    curses.init_pair(5, curses.COLOR_WHITE,   -1)  # gris/apagado
    curses.init_pair(6, curses.COLOR_BLACK,   curses.COLOR_CYAN)   # seleccionado

    can_write = os.access(THERMAL_POLICY, os.W_OK)
    selected_profile = get_profile()
    refresh_rate = 1.0   # segundos entre actualizaciones
    last_update = 0.0
    fans = {}
    temps = {}
    current_profile = 0
    rpm_history = {"CPU": [], "GPU": []}
    HISTORY = 30

    while True:
        key = stdscr.getch()
        if key in (ord('q'), ord('Q')):
            break
        if can_write and key in (ord('0'), ord('1'), ord('2')):
            selected_profile = int(chr(key))
            set_profile(selected_profile)
        if key == ord('+'):
            refresh_rate = max(0.2, refresh_rate - 0.2)
        if key == ord('-'):
            refresh_rate = min(5.0, refresh_rate + 0.2)

        now = time.monotonic()
        if now - last_update >= refresh_rate:
            fans = get_fans()
            temps = get_temps()
            current_profile = get_profile()
            for name, rpm in fans.items():
                rpm_history[name].append(rpm)
                if len(rpm_history[name]) > HISTORY:
                    rpm_history[name].pop(0)
            last_update = now

        stdscr.erase()
        h, w = stdscr.getmaxyx()
        col = 0

        # --- Título ---
        title = "  FAN DASHBOARD — ASUS  "
        stdscr.addstr(0, max(0, (w - len(title)) // 2), title,
                      curses.color_pair(1) | curses.A_BOLD | curses.A_REVERSE)
        ts = time.strftime("%H:%M:%S")
        if w > len(ts) + 2:
            stdscr.addstr(0, w - len(ts) - 1, ts, curses.color_pair(5))

        row = 2

        # --- Ventiladores ---
        stdscr.addstr(row, col, "VENTILADORES", curses.color_pair(1) | curses.A_BOLD)
        row += 1
        stdscr.addstr(row, col, "─" * min(48, w - 1), curses.color_pair(5))
        row += 1

        for fan_name, rpm in fans.items():
            if row >= h - 2:
                break
            pct = rpm / FAN_MAX_RPM * 100
            b = bar(rpm, FAN_MAX_RPM, width=24)
            color = rpm_color(rpm)
            label = f"  {fan_name:<5}"
            stdscr.addstr(row, col, label)
            stdscr.addstr(f" {b} ", color)
            stdscr.addstr(f"{rpm:>5} RPM  ({pct:>4.0f}%)", color | curses.A_BOLD)
            row += 1

            # mini sparkline de historial
            hist = rpm_history.get(fan_name, [])
            if len(hist) > 2:
                bars = " ▁▂▃▄▅▆▇█"
                spark = ""
                for v in hist[-HISTORY:]:
                    idx = int(v / FAN_MAX_RPM * (len(bars) - 1))
                    spark += bars[max(0, min(idx, len(bars) - 1))]
                if col + len(spark) + 10 < w:
                    stdscr.addstr(row, col + 7, f"{'':>2}{spark}", curses.color_pair(5))
            row += 1

        row += 1

        # --- Temperaturas ---
        stdscr.addstr(row, col, "TEMPERATURAS", curses.color_pair(1) | curses.A_BOLD)
        row += 1
        stdscr.addstr(row, col, "─" * min(48, w - 1), curses.color_pair(5))
        row += 1

        for sensor, t in temps.items():
            if row >= h - 6:
                break
            b = bar(t, 100, width=20)
            color = temp_color(t)
            label = f"  {sensor:<16}"
            stdscr.addstr(row, col, label)
            stdscr.addstr(f" {b} ", color)
            stdscr.addstr(f"{t:>3}°C", color | curses.A_BOLD)
            row += 1

        row += 1

        # --- Perfil térmico ---
        stdscr.addstr(row, col, "PERFIL TÉRMICO", curses.color_pair(1) | curses.A_BOLD)
        row += 1
        stdscr.addstr(row, col, "─" * min(48, w - 1), curses.color_pair(5))
        row += 1

        for pid, (pname, pdesc) in PROFILES.items():
            if row >= h - 2:
                break
            active = (pid == current_profile)
            marker = "►" if active else " "
            if active:
                attr = curses.color_pair(6) | curses.A_BOLD
            else:
                attr = curses.color_pair(5)
            line = f"  {marker} [{pid}] {pname:<12}  {pdesc}"
            stdscr.addstr(row, col, line[:w - 1], attr)
            row += 1

        row += 1

        # --- Barra de estado ---
        mode_str = "CONTROL ACTIVO (sudo)" if can_write else "SOLO LECTURA (ejecuta con sudo para controlar)"
        rate_str = f"Actualización: {refresh_rate:.1f}s  [+/-]"
        status = f"  {mode_str}   {rate_str}   [0/1/2] Perfil   [q] Salir"
        attr = curses.color_pair(2) if can_write else curses.color_pair(3)
        if h - 1 >= 0:
            stdscr.addstr(h - 1, 0, status[:w - 1], attr | curses.A_REVERSE)

        stdscr.refresh()
        time.sleep(0.05)


def main():
    if not HWMON_ASUS.exists():
        print("ERROR: No se encontró el driver ASUS (hwmon5).")
        print("Verifica que el módulo 'asus_wmi' esté cargado: sudo modprobe asus_wmi")
        sys.exit(1)
    try:
        curses.wrapper(draw)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
