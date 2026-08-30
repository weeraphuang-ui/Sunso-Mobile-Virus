# -*- coding: utf-8 -*-
"""
adb_manager.py
จัดการการเชื่อมต่อกับโทรศัพท์ Android ผ่าน ADB (Android Debug Bridge)
- ดึงรายชื่อแอปที่ติดตั้งทั้งหมด
- แยกประเภทแหล่งที่มา: ติดมากับเครื่อง (System) / Play Store / แหล่งอื่น (Sideload)
- ตรวจสอบ CPU / โปรเซสที่กำลังรัน
- วิเคราะห์ความน่าสงสัยแบบ heuristic (ไม่ใช่ฐานข้อมูลไวรัสจริง)
- ถอนการติดตั้งแอป (พร้อม fallback สำหรับแอประบบ)
"""

import subprocess
import re
import shutil
from dataclasses import dataclass, field
from typing import List, Optional


ADB_BIN = shutil.which("adb") or "adb"


def _run(cmd: List[str], timeout: int = 15) -> str:
    """รันคำสั่ง adb และคืนค่า stdout เป็นข้อความ (ไม่ throw ถ้า error แต่คืนค่าว่าง)"""
    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            text=True,
            encoding="utf-8",
            errors="ignore",
        )
        return result.stdout or ""
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return ""


@dataclass
class AppInfo:
    package: str
    label: str
    source: str  # "system" | "store" | "sideload"
    is_running: bool = False
    cpu_percent: float = 0.0
    suspicious: bool = False
    reasons: List[str] = field(default_factory=list)


class AdbManager:
    def __init__(self):
        self.device_id: Optional[str] = None

    # ---------- การเชื่อมต่อ ----------

    def is_adb_installed(self) -> bool:
        return shutil.which("adb") is not None

    def list_devices(self) -> List[str]:
        """คืนรายชื่อ serial ของอุปกรณ์ที่เชื่อมต่อและอนุญาต debug แล้ว"""
        out = _run([ADB_BIN, "devices"])
        devices = []
        for line in out.splitlines()[1:]:
            line = line.strip()
            if not line:
                continue
            parts = line.split("\t")
            if len(parts) == 2 and parts[1].strip() == "device":
                devices.append(parts[0])
        return devices

    def connect(self, device_id: str) -> bool:
        self.device_id = device_id
        return True

    def _adb(self, *args: str) -> List[str]:
        base = [ADB_BIN]
        if self.device_id:
            base += ["-s", self.device_id]
        return base + list(args)

    def get_device_info(self) -> dict:
        model = _run(self._adb("shell", "getprop", "ro.product.model")).strip()
        android_ver = _run(self._adb("shell", "getprop", "ro.build.version.release")).strip()
        battery_raw = _run(self._adb("shell", "dumpsys", "battery"))
        battery = "?"
        m = re.search(r"level:\s*(\d+)", battery_raw)
        if m:
            battery = m.group(1)
        return {"model": model or "Unknown", "android": android_ver or "?", "battery": battery}

    # ---------- ดึงรายชื่อแอป ----------

    def list_packages(self, include_system: bool = True) -> List[str]:
        flags = ["-f"]
        out = _run(self._adb("shell", "pm", "list", "packages", *flags), timeout=25)
        packages = []
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("package:"):
                # รูปแบบ: package:/path/to/base.apk=com.example.app
                m = re.search(r"=([\w\.]+)\s*$", line)
                if m:
                    packages.append(m.group(1))
        return sorted(set(packages))

    def list_system_packages(self) -> set:
        out = _run(self._adb("shell", "pm", "list", "packages", "-s"))
        pkgs = set()
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("package:"):
                pkgs.add(line.replace("package:", "").strip())
        return pkgs

    def get_installer(self, package: str) -> str:
        """ตรวจสอบว่าแอปติดตั้งมาจากไหน คืนค่า 'store' หรือ 'sideload'"""
        out = _run(self._adb("shell", "pm", "list", "packages", "-i", package))
        # รูปแบบ: package:com.example  installer=com.android.vending
        m = re.search(r"installer=([\w\.]*)", out)
        installer = m.group(1) if m else ""
        if installer in ("com.android.vending", "com.google.android.packageinstaller"):
            return "store"
        if installer == "" or installer == "null":
            return "sideload"
        return "sideload"

    def get_running_packages(self) -> set:
        """ดึงรายชื่อ package ที่กำลังรันอยู่ตอนนี้ (จาก ps)"""
        out = _run(self._adb("shell", "ps", "-A"))
        running = set()
        for line in out.splitlines()[1:]:
            parts = line.split()
            if parts:
                proc_name = parts[-1]
                if "." in proc_name and not proc_name.startswith("["):
                    # ตัด process ย่อย เช่น com.example:service -> com.example
                    running.add(proc_name.split(":")[0])
        return running

    def get_cpu_usage(self) -> dict:
        """ดึง % CPU ต่อ process จาก dumpsys cpuinfo (snapshot ช่วง 5 วิ ล่าสุด)"""
        out = _run(self._adb("shell", "dumpsys", "cpuinfo"), timeout=20)
        usage = {}
        for line in out.splitlines():
            m = re.match(r"\s*([\d.]+)%\s+\d+/([\w\.]+):", line)
            if m:
                percent = float(m.group(1))
                name = m.group(2).split(":")[0]
                usage[name] = usage.get(name, 0.0) + percent
        return usage

    # ---------- การวิเคราะห์ความน่าสงสัย (heuristic) ----------

    @staticmethod
    def _looks_like_random_package_name(package: str) -> bool:
        """เดาว่า package name 'ดูแปลก' หรือไม่ เช่น สุ่มตัวอักษรไม่มีความหมาย"""
        last_segment = package.split(".")[-1]
        if len(last_segment) < 3:
            return False
        # สัดส่วนพยัญชนะติดกันเยอะผิดปกติ หรือมีตัวเลขปนเยอะ = น่าสงสัย
        digit_ratio = sum(c.isdigit() for c in last_segment) / max(len(last_segment), 1)
        consonant_run = re.search(r"[bcdfghjklmnpqrstvwxyz]{5,}", last_segment.lower())
        return digit_ratio > 0.35 or bool(consonant_run)

    def build_app_list(self, progress_cb=None) -> List[AppInfo]:
        """
        รวบรวมข้อมูลแอปทั้งหมดพร้อมวิเคราะห์ความน่าสงสัย
        progress_cb(current, total, message) ใช้รายงานความคืบหน้ากลับ UI
        """
        all_pkgs = self.list_packages()
        system_pkgs = self.list_system_packages()
        running_pkgs = self.get_running_packages()
        cpu_usage = self.get_cpu_usage()

        total = len(all_pkgs)
        results: List[AppInfo] = []

        for idx, pkg in enumerate(all_pkgs):
            if progress_cb:
                progress_cb(idx + 1, total, pkg)

            if pkg in system_pkgs:
                source = "system"
            else:
                source = self.get_installer(pkg)

            is_running = pkg in running_pkgs
            cpu = cpu_usage.get(pkg, 0.0)

            reasons = []
            if source == "sideload":
                reasons.append("ติดตั้งจากแหล่งนอก Play Store")
            if self._looks_like_random_package_name(pkg):
                reasons.append("ชื่อแพ็กเกจดูสุ่ม/ไม่เป็นธรรมชาติ")
            if is_running and cpu > 8.0:
                reasons.append(f"ใช้ CPU สูง ({cpu:.1f}%) ขณะรันอยู่เบื้องหลัง")
            if is_running and source == "sideload":
                reasons.append("รันอยู่เบื้องหลังและไม่ได้มาจาก Play Store")

            # นับเป็นน่าสงสัยเมื่อเข้าเงื่อนไขตั้งแต่ 2 ข้อขึ้นไป (ลด false positive)
            suspicious = len(reasons) >= 2 and source != "system"

            results.append(
                AppInfo(
                    package=pkg,
                    label=pkg.split(".")[-1],
                    source=source,
                    is_running=is_running,
                    cpu_percent=cpu,
                    suspicious=suspicious,
                    reasons=reasons,
                )
            )
        return results

    # ---------- การลบแอป ----------

    def uninstall(self, package: str, is_system: bool) -> tuple:
        """ถอนการติดตั้งแอป คืนค่า (success: bool, message: str)"""
        if is_system:
            # แอประบบทั่วไปลบไม่ได้ตรงๆ ต้อง disable ให้ user ปัจจุบันแทน
            out = _run(self._adb("shell", "pm", "uninstall", "--user", "0", package), timeout=20)
        else:
            out = _run(self._adb("uninstall", package), timeout=20)
        success = "Success" in out
        return success, out.strip() or "ไม่มีข้อความตอบกลับจากอุปกรณ์"
