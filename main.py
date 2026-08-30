# -*- coding: utf-8 -*-
"""
Sunso Mobile Auto Virus Detection
โปรแกรมสแกนแอปที่น่าสงสัยบนมือถือ Android ผ่าน ADB
"""

import os
import sys
import threading
import queue
import customtkinter as ctk
from adb_manager import AdbManager, AppInfo


def resource_path(relative_path: str) -> str:
    """หา path ของไฟล์ asset ให้ถูกต้องทั้งตอนรันปกติและตอนแพ็กเป็น .exe (PyInstaller)"""
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

COLOR_BG = "#0f1117"
COLOR_CARD = "#1a1d29"
COLOR_ACCENT = "#4f7cff"
COLOR_DANGER = "#ff5c5c"
COLOR_WARN = "#ffb84f"
COLOR_OK = "#3ddc84"

SOURCE_LABEL = {
    "system": ("ติดมากับเครื่อง", "#6c7ae0"),
    "store": ("Play Store", "#3ddc84"),
    "sideload": ("แหล่งอื่น", "#ffb84f"),
}


class ConfirmDialog(ctk.CTkToplevel):
    """หน้าต่างยืนยันก่อนลบแอปเสมอ"""

    def __init__(self, master, apps: list, on_confirm):
        super().__init__(master)
        self.title("ยืนยันการลบแอป")
        self.geometry("460x420")
        self.resizable(False, False)
        self.grab_set()
        self.on_confirm = on_confirm

        ctk.CTkLabel(
            self, text="⚠️  ยืนยันการถอนการติดตั้ง",
            font=ctk.CTkFont(size=18, weight="bold"), text_color=COLOR_DANGER
        ).pack(pady=(20, 5))

        ctk.CTkLabel(
            self,
            text=f"คุณกำลังจะลบแอปทั้งหมด {len(apps)} รายการ\nการกระทำนี้ไม่สามารถย้อนกลับได้",
            font=ctk.CTkFont(size=13), justify="center"
        ).pack(pady=(0, 10))

        list_frame = ctk.CTkScrollableFrame(self, width=400, height=220, fg_color=COLOR_CARD)
        list_frame.pack(padx=20, pady=5, fill="both", expand=True)
        for app in apps:
            ctk.CTkLabel(
                list_frame, text=f"• {app.package}", anchor="w",
                font=ctk.CTkFont(size=12)
            ).pack(fill="x", padx=10, pady=2)

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(pady=20)

        ctk.CTkButton(
            btn_frame, text="ยกเลิก", width=140, fg_color="#3a3d4a",
            hover_color="#4a4d5a", command=self.destroy
        ).grid(row=0, column=0, padx=10)

        ctk.CTkButton(
            btn_frame, text="ยืนยันลบ", width=140, fg_color=COLOR_DANGER,
            hover_color="#d94848", command=self._confirm
        ).grid(row=0, column=1, padx=10)

    def _confirm(self):
        self.destroy()
        self.on_confirm()


class AppRow(ctk.CTkFrame):
    """แถวแสดงข้อมูลแอปแต่ละตัว"""

    def __init__(self, master, app: AppInfo, on_toggle, on_delete_single):
        super().__init__(master, fg_color=COLOR_CARD, corner_radius=10, height=64)
        self.app = app
        self.on_toggle = on_toggle
        self.grid_propagate(False)
        self.columnconfigure(3, weight=1)

        self.checked = ctk.BooleanVar(value=False)
        self.checkbox = ctk.CTkCheckBox(
            self, text="", variable=self.checked, width=20,
            command=lambda: on_toggle(app, self.checked.get())
        )
        self.checkbox.grid(row=0, column=0, padx=(12, 8), pady=10)

        # โลโก้แอป (placeholder แบบวงกลมสี ตามแหล่งที่มา)
        label_text, color = SOURCE_LABEL[app.source]
        icon = ctk.CTkLabel(
            self, text=app.label[:1].upper() if app.label else "?",
            width=40, height=40, fg_color=color, corner_radius=20,
            font=ctk.CTkFont(size=16, weight="bold"), text_color="#0f1117"
        )
        icon.grid(row=0, column=1, padx=8, pady=10)

        info_frame = ctk.CTkFrame(self, fg_color="transparent")
        info_frame.grid(row=0, column=2, sticky="w", padx=8)
        name_row = ctk.CTkFrame(info_frame, fg_color="transparent")
        name_row.pack(anchor="w")
        ctk.CTkLabel(
            name_row, text=app.package, font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w"
        ).pack(side="left")
        if app.suspicious:
            ctk.CTkLabel(
                name_row, text=" ⚠ น่าสงสัย", font=ctk.CTkFont(size=11),
                text_color=COLOR_DANGER
            ).pack(side="left")

        sub_text = f"{label_text}"
        if app.is_running:
            sub_text += "  ·  กำลังรันอยู่"
        if app.cpu_percent > 0:
            sub_text += f"  ·  CPU {app.cpu_percent:.1f}%"
        ctk.CTkLabel(
            info_frame, text=sub_text, font=ctk.CTkFont(size=11),
            text_color="#9098b0", anchor="w"
        ).pack(anchor="w")

        del_btn = ctk.CTkButton(
            self, text="ลบ", width=60, height=28, fg_color="#3a3d4a",
            hover_color=COLOR_DANGER, font=ctk.CTkFont(size=12),
            command=lambda: on_delete_single(app)
        )
        del_btn.grid(row=0, column=4, padx=12)


class SunsoApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Sunso Mobile Auto Virus Detection")
        self.geometry("980x680")
        self.minsize(860, 600)
        self.configure(fg_color=COLOR_BG)
        try:
            icon_path = resource_path(os.path.join("assets", "app_icon.ico"))
            if os.path.exists(icon_path):
                self.iconbitmap(icon_path)
        except Exception:
            pass  # บาง OS (เช่น Linux) ไม่รองรับ .ico เป็น window icon ข้ามไปเงียบๆ

        self.adb = AdbManager()
        self.all_apps: list[AppInfo] = []
        self.selected_apps: set = set()
        self.result_queue = queue.Queue()
        self.filter_mode = "suspicious"  # suspicious | all

        self._build_layout()
        self._refresh_devices()

    # ---------------- UI LAYOUT ----------------

    def _build_layout(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ---------- Sidebar ----------
        sidebar = ctk.CTkFrame(self, width=220, fg_color=COLOR_CARD, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsw")
        sidebar.grid_propagate(False)

        ctk.CTkLabel(
            sidebar, text="🛡️ Sunso Mobile", font=ctk.CTkFont(size=20, weight="bold")
        ).pack(pady=(24, 0), padx=20, anchor="w")
        ctk.CTkLabel(
            sidebar, text="Auto Virus Detection", font=ctk.CTkFont(size=12),
            text_color="#9098b0"
        ).pack(pady=(0, 24), padx=20, anchor="w")

        self.btn_scan = ctk.CTkButton(
            sidebar, text="🔍  Auto Scan", height=44, fg_color=COLOR_ACCENT,
            font=ctk.CTkFont(size=14, weight="bold"), command=self.start_scan
        )
        self.btn_scan.pack(padx=16, pady=6, fill="x")

        self.btn_show_suspicious = ctk.CTkButton(
            sidebar, text="⚠  แอปน่าสงสัย", height=40, fg_color="transparent",
            border_width=1, border_color="#3a3d4a", anchor="w",
            command=lambda: self.set_filter("suspicious")
        )
        self.btn_show_suspicious.pack(padx=16, pady=4, fill="x")

        self.btn_show_all = ctk.CTkButton(
            sidebar, text="📱  แอปทั้งหมด", height=40, fg_color="transparent",
            border_width=1, border_color="#3a3d4a", anchor="w",
            command=lambda: self.set_filter("all")
        )
        self.btn_show_all.pack(padx=16, pady=4, fill="x")

        ctk.CTkFrame(sidebar, height=1, fg_color="#3a3d4a").pack(fill="x", padx=16, pady=16)

        self.select_all_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            sidebar, text="เลือกทั้งหมด", variable=self.select_all_var,
            command=self.toggle_select_all
        ).pack(padx=16, pady=4, anchor="w")

        self.btn_delete_selected = ctk.CTkButton(
            sidebar, text="🗑  ลบที่เลือก", height=40, fg_color=COLOR_DANGER,
            hover_color="#d94848", command=self.delete_selected
        )
        self.btn_delete_selected.pack(padx=16, pady=8, fill="x")

        # ---------- Dark mode toggle ----------
        theme_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        theme_frame.pack(side="bottom", pady=20, padx=16, fill="x")
        ctk.CTkLabel(theme_frame, text="โหมดมืด (Dark Mode)", font=ctk.CTkFont(size=12)).pack(side="left")
        self.theme_switch = ctk.CTkSwitch(theme_frame, text="", command=self.toggle_theme)
        self.theme_switch.select()
        self.theme_switch.pack(side="right")

        # ---------- Main area ----------
        main = ctk.CTkFrame(self, fg_color=COLOR_BG)
        main.grid(row=0, column=1, sticky="nsew", padx=20, pady=20)
        main.grid_rowconfigure(3, weight=1)
        main.grid_columnconfigure(0, weight=1)

        # Device status bar
        self.device_bar = ctk.CTkFrame(main, fg_color=COLOR_CARD, corner_radius=10, height=56)
        self.device_bar.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.device_status_label = ctk.CTkLabel(
            self.device_bar, text="🔌 กำลังตรวจสอบอุปกรณ์...", font=ctk.CTkFont(size=13)
        )
        self.device_status_label.pack(side="left", padx=16, pady=14)

        self.btn_reconnect = ctk.CTkButton(
            self.device_bar, text="เชื่อมต่อใหม่", width=110, height=30,
            command=self._refresh_devices
        )
        self.btn_reconnect.pack(side="right", padx=16, pady=13)

        # Progress bar + status text
        self.progress_label = ctk.CTkLabel(main, text="", font=ctk.CTkFont(size=12), text_color="#9098b0")
        self.progress_label.grid(row=1, column=0, sticky="w")

        self.progress_bar = ctk.CTkProgressBar(main)
        self.progress_bar.set(0)
        self.progress_bar.grid(row=2, column=0, sticky="ew", pady=(4, 12))

        # Scrollable app list
        self.list_frame = ctk.CTkScrollableFrame(main, fg_color="transparent")
        self.list_frame.grid(row=3, column=0, sticky="nsew")
        self.list_frame.grid_columnconfigure(0, weight=1)

        self.empty_label = ctk.CTkLabel(
            self.list_frame,
            text="กด 'Auto Scan' เพื่อเริ่มตรวจสอบแอปในเครื่อง",
            font=ctk.CTkFont(size=14), text_color="#9098b0"
        )
        self.empty_label.pack(pady=60)

    # ---------------- LOGIC ----------------

    def toggle_theme(self):
        mode = "Dark" if self.theme_switch.get() else "Light"
        ctk.set_appearance_mode(mode)

    def set_filter(self, mode: str):
        self.filter_mode = mode
        self._render_list()

    def _refresh_devices(self):
        self.device_status_label.configure(text="🔌 กำลังตรวจสอบอุปกรณ์...")
        threading.Thread(target=self._detect_device_thread, daemon=True).start()

    def _detect_device_thread(self):
        if not self.adb.is_adb_installed():
            self._safe_update(
                self.device_status_label,
                text="❌ ไม่พบ ADB บนเครื่องนี้ กรุณาติดตั้ง Android Platform Tools",
                text_color=COLOR_DANGER,
            )
            return
        devices = self.adb.list_devices()
        if not devices:
            self._safe_update(
                self.device_status_label,
                text="❌ ไม่พบมือถือที่เชื่อมต่อ (เปิด USB Debugging แล้วเสียบสาย USB)",
                text_color=COLOR_DANGER,
            )
            return
        self.adb.connect(devices[0])
        info = self.adb.get_device_info()
        self._safe_update(
            self.device_status_label,
            text=f"✅ เชื่อมต่อแล้ว: {info['model']}  ·  Android {info['android']}  ·  แบต {info['battery']}%",
            text_color=COLOR_OK,
        )

    def _safe_update(self, widget, **kwargs):
        self.after(0, lambda: widget.configure(**kwargs))

    def start_scan(self):
        if not self.adb.device_id:
            self.device_status_label.configure(text="⚠ กรุณาเชื่อมต่ออุปกรณ์ก่อนสแกน", text_color=COLOR_WARN)
            return
        self.btn_scan.configure(state="disabled", text="กำลังสแกน...")
        self.progress_bar.set(0)
        threading.Thread(target=self._scan_thread, daemon=True).start()

    def _scan_thread(self):
        def progress_cb(current, total, pkg):
            pct = current / max(total, 1)
            self.after(0, lambda: self.progress_bar.set(pct))
            self.after(0, lambda: self.progress_label.configure(
                text=f"กำลังตรวจสอบ {current}/{total}: {pkg}"
            ))

        apps = self.adb.build_app_list(progress_cb=progress_cb)
        self.all_apps = apps
        self.after(0, self._on_scan_done)

    def _on_scan_done(self):
        self.btn_scan.configure(state="normal", text="🔍  Auto Scan")
        suspicious_count = sum(1 for a in self.all_apps if a.suspicious)
        self.progress_label.configure(
            text=f"สแกนเสร็จสิ้น: พบ {len(self.all_apps)} แอปทั้งหมด, "
                 f"{suspicious_count} แอปน่าสงสัย"
        )
        self.filter_mode = "suspicious" if suspicious_count else "all"
        self._render_list()

    def _render_list(self):
        for widget in self.list_frame.winfo_children():
            widget.destroy()
        self.selected_apps.clear()

        if self.filter_mode == "suspicious":
            apps_to_show = [a for a in self.all_apps if a.suspicious]
        else:
            apps_to_show = self.all_apps

        if not apps_to_show:
            msg = ("ไม่พบแอปที่น่าสงสัย 🎉" if self.filter_mode == "suspicious"
                   else "กด 'Auto Scan' เพื่อเริ่มตรวจสอบแอปในเครื่อง")
            ctk.CTkLabel(self.list_frame, text=msg, font=ctk.CTkFont(size=14),
                         text_color="#9098b0").pack(pady=60)
            return

        for app in apps_to_show:
            row = AppRow(self.list_frame, app, self._on_toggle_app, self._delete_single)
            row.pack(fill="x", pady=4, padx=4)

    def _on_toggle_app(self, app: AppInfo, checked: bool):
        if checked:
            self.selected_apps.add(app)
        else:
            self.selected_apps.discard(app)

    def toggle_select_all(self):
        checked = self.select_all_var.get()
        for widget in self.list_frame.winfo_children():
            if isinstance(widget, AppRow):
                widget.checked.set(checked)
                self._on_toggle_app(widget.app, checked)

    def _delete_single(self, app: AppInfo):
        ConfirmDialog(self, [app], lambda: self._do_delete([app]))

    def delete_selected(self):
        if not self.selected_apps:
            self.progress_label.configure(text="⚠ ยังไม่ได้เลือกแอปที่จะลบ")
            return
        ConfirmDialog(self, list(self.selected_apps), lambda: self._do_delete(list(self.selected_apps)))

    def _do_delete(self, apps: list):
        threading.Thread(target=self._delete_thread, args=(apps,), daemon=True).start()

    def _delete_thread(self, apps: list):
        for app in apps:
            success, msg = self.adb.uninstall(app.package, is_system=(app.source == "system"))
            self.after(0, lambda a=app, s=success: self.progress_label.configure(
                text=f"{'✅' if s else '❌'} {a.package}: {'ลบสำเร็จ' if s else 'ลบไม่สำเร็จ'}"
            ))
        # สแกนใหม่หลังลบเสร็จ
        self.after(500, self.start_scan)


if __name__ == "__main__":
    app = SunsoApp()
    app.mainloop()
