"""
ศูนย์รวมระบบตรวจสอบข้อมูลโรงพยาบาล (HOSxP Checker Suite)
โครงสร้างหลักแบบ Left Sidebar Navigation (ย่อ-ขยายได้)
รองรับการเพิ่มระบบตรวจสอบข้อมูลหลายโมดูลในโปรแกรมเดียว
โดยใช้การตั้งค่า MySQL (HOSxP) และ NHSO Token แบบเข้ารหัสร่วมกัน
"""

from __future__ import annotations

import sys
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk

from config_manager import (
    CONFIG_FILE,
    AppConfig,
    get_encryption_method_label,
    load_config,
)
from pages.hdc_exchange_page import HDCExchangePage
from pages.ncds_check_page import NCDsCheckPage
from pages.nhso_right_page import NHSORightPage
from pages.settings_page import SettingsPage

APP_TITLE = "ระบบตรวจสอบสิทธิลงทะเบียนตามมติกรรมการ สปสช."
FONT_FAMILY = "Leelawadee UI"

SIDEBAR_EXPANDED_WIDTH = 248
SIDEBAR_COLLAPSED_WIDTH = 68


class HospitalCheckerApp(ctk.CTk):
    """หน้าต่างหลักพร้อมแถบเมนูด้านซ้าย (Left Sidebar) และพื้นที่สลับหน้าจอแต่ละระบบ"""

    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("green")

        self.title(APP_TITLE)
        self.geometry("1420x840")
        self.minsize(1160, 680)
        self.configure(fg_color="#F1F5F9")
        self._apply_window_icon()

        try:
            self._config = load_config()
        except Exception as exc:
            self._config = AppConfig()
            self.after(
                300,
                lambda err=str(exc): messagebox.showwarning(
                    "แจ้งเตือนไฟล์ตั้งค่า",
                    f"ไม่สามารถอ่านไฟล์ตั้งค่าเดิมได้ ({err})\nกรุณาตั้งค่าฐานข้อมูลและ Token ใหม่",
                ),
            )

        self._sidebar_expanded = True
        self._active_page_key: str = ""
        self._pages: dict[str, ctk.CTkFrame] = {}
        self._nav_items: dict[str, dict[str, object]] = {}

        self._build_layout()
        self._register_pages()
        self._select_page("nhso_right")
        self._refresh_config_badges()
        self._center_window()

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _apply_window_icon(self) -> None:
        try:
            base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
            icon_path = base / "app_icon.ico"
            if icon_path.exists():
                self.iconbitmap(str(icon_path))
        except Exception:
            pass

    def _center_window(self) -> None:
        self.update_idletasks()
        w, h = 1420, 840
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 20)
        self.geometry(f"{min(w, sw - 20)}x{min(h, sh - 60)}+{x}+{y}")

    def _get_config(self) -> AppConfig:
        return self._config

    def _build_layout(self) -> None:
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        # ---- แถบเมนูด้านซ้าย (Left Sidebar) ----
        self._sidebar = ctk.CTkFrame(
            self,
            fg_color="#134E4A",
            corner_radius=0,
            width=SIDEBAR_EXPANDED_WIDTH,
        )
        self._sidebar.grid(row=0, column=0, sticky="nsw")
        self._sidebar.grid_propagate(False)
        self._sidebar.pack_propagate(False)

        # ส่วนหัวโลโก้ Sidebar
        brand_frame = ctk.CTkFrame(self._sidebar, fg_color="#0F3F3C", corner_radius=0, height=70)
        brand_frame.pack(fill="x")
        brand_frame.pack_propagate(False)

        self._brand_title = ctk.CTkLabel(
            brand_frame,
            text="🏥  HOSxP Checker",
            font=(FONT_FAMILY, 16, "bold"),
            text_color="#FFFFFF",
            anchor="w",
        )
        self._brand_title.pack(fill="x", padx=16, pady=(14, 0))

        self._brand_sub = ctk.CTkLabel(
            brand_frame,
            text="ศูนย์รวมระบบตรวจสอบข้อมูล",
            font=(FONT_FAMILY, 11),
            text_color="#99F6E4",
            anchor="w",
        )
        self._brand_sub.pack(fill="x", padx=18, pady=(0, 8))

        # หัวข้อกลุ่มเมนู
        self._menu_section_lbl = ctk.CTkLabel(
            self._sidebar,
            text="เมนูระบบงาน",
            font=(FONT_FAMILY, 11, "bold"),
            text_color="#5EEAD4",
            anchor="w",
        )
        self._menu_section_lbl.pack(fill="x", padx=16, pady=(16, 6))

        # พื้นที่ปุ่มเมนูระบบงาน
        self._nav_container = ctk.CTkFrame(self._sidebar, fg_color="transparent")
        self._nav_container.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        # ส่วนล่างสุดของ Sidebar (ปุ่มตั้งค่าระบบ)
        sidebar_bottom = ctk.CTkFrame(self._sidebar, fg_color="#0F3F3C", corner_radius=0)
        sidebar_bottom.pack(fill="x", side="bottom")

        self._settings_btn = ctk.CTkButton(
            sidebar_bottom,
            text="⚙   ตั้งค่าระบบ",
            height=40,
            corner_radius=9,
            anchor="w",
            fg_color="#0F766E",
            hover_color="#14B8A6",
            text_color="#FFFFFF",
            font=(FONT_FAMILY, 13, "bold"),
            command=self._open_settings,
        )
        self._settings_btn.pack(fill="x", padx=10, pady=12)

        # ---- พื้นที่หลักด้านขวา ----
        right_shell = ctk.CTkFrame(self, fg_color="#F1F5F9", corner_radius=0)
        right_shell.grid(row=0, column=1, sticky="nsew")
        right_shell.grid_rowconfigure(1, weight=1)
        right_shell.grid_columnconfigure(0, weight=1)

        # แถบหัวหน้าต่างด้านบน (Top Header Bar)
        top_bar = ctk.CTkFrame(
            right_shell,
            fg_color="#FFFFFF",
            corner_radius=0,
            height=70,
            border_width=1,
            border_color="#E2E8F0",
        )
        top_bar.grid(row=0, column=0, sticky="ew")
        top_bar.pack_propagate(False)

        left_top = ctk.CTkFrame(top_bar, fg_color="transparent")
        left_top.pack(side="left", padx=14, pady=10)

        self._toggle_sidebar_btn = ctk.CTkButton(
            left_top,
            text="☰",
            width=38,
            height=38,
            corner_radius=8,
            fg_color="#F1F5F9",
            hover_color="#E2E8F0",
            text_color="#0F766E",
            font=(FONT_FAMILY, 16, "bold"),
            command=self._toggle_sidebar,
        )
        self._toggle_sidebar_btn.pack(side="left", padx=(0, 12))

        title_stack = ctk.CTkFrame(left_top, fg_color="transparent")
        title_stack.pack(side="left")

        self._page_title_lbl = ctk.CTkLabel(
            title_stack,
            text="",
            font=(FONT_FAMILY, 17, "bold"),
            text_color="#0F766E",
            anchor="w",
        )
        self._page_title_lbl.pack(anchor="w")

        self._page_subtitle_lbl = ctk.CTkLabel(
            title_stack,
            text="",
            font=(FONT_FAMILY, 11),
            text_color="#64748B",
            anchor="w",
        )
        self._page_subtitle_lbl.pack(anchor="w")

        # ป้ายสถานะการเชื่อมต่อมุมขวาบน
        right_top = ctk.CTkFrame(top_bar, fg_color="transparent")
        right_top.pack(side="right", padx=16, pady=14)

        self._hosp_badge = ctk.CTkLabel(
            right_top,
            text="● รพ.: ยังไม่ตั้งค่า",
            font=(FONT_FAMILY, 11, "bold"),
            text_color="#92400E",
            fg_color="#FEF3C7",
            corner_radius=8,
            padx=10,
            pady=5,
        )
        self._hosp_badge.pack(side="left", padx=(0, 8))

        self._db_badge = ctk.CTkLabel(
            right_top,
            text="DB: ยังไม่ตั้งค่า",
            font=(FONT_FAMILY, 11, "bold"),
            text_color="#92400E",
            fg_color="#FEF3C7",
            corner_radius=8,
            padx=10,
            pady=5,
        )
        self._db_badge.pack(side="left", padx=(0, 8))

        self._token_badge = ctk.CTkLabel(
            right_top,
            text="Token: ยังไม่ตั้งค่า",
            font=(FONT_FAMILY, 11, "bold"),
            text_color="#92400E",
            fg_color="#FEF3C7",
            corner_radius=8,
            padx=10,
            pady=5,
        )
        self._token_badge.pack(side="left")

        # พื้นที่แสดงหน้าจอของแต่ละเมนู
        self._content_area = ctk.CTkFrame(right_shell, fg_color="#F1F5F9", corner_radius=0)
        self._content_area.grid(row=1, column=0, sticky="nsew")

        # แถบสถานะด้านล่าง (Footer)
        footer = ctk.CTkFrame(
            right_shell,
            fg_color="#FFFFFF",
            corner_radius=0,
            height=30,
            border_width=1,
            border_color="#E2E8F0",
        )
        footer.grid(row=2, column=0, sticky="ew")
        footer.grid_propagate(False)
        footer.grid_rowconfigure(0, weight=1)
        footer.grid_columnconfigure(1, weight=1)

        self._footer_left = ctk.CTkLabel(
            footer,
            text="",
            font=(FONT_FAMILY, 11),
            text_color="#64748B",
        )
        self._footer_left.grid(row=0, column=0, sticky="w", padx=(16, 8))

        ctk.CTkLabel(
            footer,
            text="Developed By : Nuttawut Wongpat [Uthong Hospital Suphanburi]",
            font=(FONT_FAMILY, 11, "bold"),
            text_color="#0F766E",
        ).grid(row=0, column=1)

        ctk.CTkLabel(
            footer,
            text=f"🔒 ไฟล์ตั้งค่า: {CONFIG_FILE.name} ({get_encryption_method_label()})",
            font=(FONT_FAMILY, 11),
            text_color="#64748B",
        ).grid(row=0, column=2, sticky="e", padx=(8, 16))

    def _register_pages(self) -> None:
        """ลงทะเบียนหน้าจอและเมนูใน Sidebar (สามารถเพิ่มเมนูใหม่ต่อท้ายที่นี่ได้ทันที)"""
        nhso_page = NHSORightPage(
            self._content_area,
            get_config=self._get_config,
            open_settings=self._open_settings,
            on_busy_change=self._on_page_busy_change,
        )
        self._add_nav_page(
            key="nhso_right",
            icon="🛡",
            label="ตรวจสอบสิทธิ สปสช.",
            page=nhso_page,
        )

        ncds_page = NCDsCheckPage(
            self._content_area,
            get_config=self._get_config,
            open_settings=self._open_settings,
            on_busy_change=self._on_page_busy_change,
        )
        self._add_nav_page(
            key="ncds_check",
            icon="🩺",
            label="Check Death NCDs",
            page=ncds_page,
        )

        hdc_page = HDCExchangePage(
            self._content_area,
            get_config=self._get_config,
            open_settings=self._open_settings,
            on_busy_change=self._on_page_busy_change,
        )
        self._add_nav_page(
            key="hdc_exchange",
            icon="📂",
            label="HDC DataExchage Check",
            page=hdc_page,
        )

        # หน้าตั้งค่าระบบแบบเต็มจอ (เรียกผ่านปุ่ม ⚙ ตั้งค่าระบบ ด้านล่าง Sidebar)
        self._settings_page = SettingsPage(
            self._content_area,
            get_config=self._get_config,
            on_saved=self._on_config_saved,
        )
        self._pages["settings"] = self._settings_page

    def _add_nav_page(self, key: str, icon: str, label: str, page: ctk.CTkFrame) -> None:
        self._pages[key] = page

        row = ctk.CTkFrame(self._nav_container, fg_color="transparent")
        row.pack(fill="x", pady=3)

        indicator = ctk.CTkFrame(row, width=4, height=36, corner_radius=2, fg_color="transparent")
        indicator.pack(side="left", padx=(0, 4))

        btn = ctk.CTkButton(
            row,
            text=f"{icon}   {label}",
            height=42,
            corner_radius=9,
            anchor="w",
            fg_color="transparent",
            hover_color="#115E59",
            text_color="#CCFBF1",
            font=(FONT_FAMILY, 13, "bold"),
            command=lambda k=key: self._select_page(k),
        )
        btn.pack(side="left", fill="x", expand=True)

        self._nav_items[key] = {
            "icon": icon,
            "label": label,
            "btn": btn,
            "indicator": indicator,
        }

    def _select_page(self, key: str) -> None:
        if key not in self._pages or key == self._active_page_key:
            return

        if self._active_page_key and self._active_page_key in self._pages:
            self._pages[self._active_page_key].pack_forget()

        self._active_page_key = key
        active_page = self._pages[key]
        active_page.pack(fill="both", expand=True)
        if hasattr(active_page, "on_page_shown"):
            active_page.on_page_shown()

        # อัปเดตหัวข้อบนแถบด้านบนและชื่อหน้าต่าง
        page_title = getattr(active_page, "PAGE_TITLE", APP_TITLE)
        page_subtitle = getattr(active_page, "PAGE_SUBTITLE", "")
        self._page_title_lbl.configure(text=page_title)
        self._page_subtitle_lbl.configure(text=page_subtitle)
        self.title(page_title)

        # อัปเดตไฮไลต์เมนูที่เลือก
        for item_key, info in self._nav_items.items():
            btn: ctk.CTkButton = info["btn"]  # type: ignore[assignment]
            indicator: ctk.CTkFrame = info["indicator"]  # type: ignore[assignment]
            if item_key == key:
                btn.configure(fg_color="#0F766E", hover_color="#0F766E", text_color="#FFFFFF")
                indicator.configure(fg_color="#2DD4BF")
            else:
                btn.configure(fg_color="transparent", hover_color="#115E59", text_color="#CCFBF1")
                indicator.configure(fg_color="transparent")

        # อัปเดตไฮไลต์ปุ่มตั้งค่าระบบด้านล่าง Sidebar
        if key == "settings":
            self._settings_btn.configure(
                fg_color="#14B8A6",
                hover_color="#0D9488",
                border_width=1,
                border_color="#CCFBF1",
            )
        else:
            self._settings_btn.configure(
                fg_color="#0F766E",
                hover_color="#14B8A6",
                border_width=0,
            )

    def _toggle_sidebar(self) -> None:
        self._sidebar_expanded = not self._sidebar_expanded

        if self._sidebar_expanded:
            self._sidebar.configure(width=SIDEBAR_EXPANDED_WIDTH)
            self._brand_title.configure(text="🏥  HOSxP Checker", anchor="w")
            self._brand_sub.configure(text="ศูนย์รวมระบบตรวจสอบข้อมูล")
            self._menu_section_lbl.configure(text="เมนูระบบงาน")
            self._settings_btn.configure(text="⚙   ตั้งค่าระบบ", anchor="w")
            for info in self._nav_items.values():
                btn: ctk.CTkButton = info["btn"]  # type: ignore[assignment]
                btn.configure(text=f"{info['icon']}   {info['label']}", anchor="w")
        else:
            self._sidebar.configure(width=SIDEBAR_COLLAPSED_WIDTH)
            self._brand_title.configure(text="🏥", anchor="center")
            self._brand_sub.configure(text="")
            self._menu_section_lbl.configure(text="•••")
            self._settings_btn.configure(text="⚙", anchor="center")
            for info in self._nav_items.values():
                btn = info["btn"]  # type: ignore[assignment]
                btn.configure(text=str(info["icon"]), anchor="center")

    def _any_page_running(self) -> bool:
        return any(bool(getattr(p, "is_running", False)) for p in self._pages.values())

    def _on_page_busy_change(self, _running: bool) -> None:
        busy = self._any_page_running()
        self._settings_btn.configure(state="disabled" if busy else "normal")

    def _refresh_config_badges(self) -> None:
        if self._config.is_hospcode_configured():
            self._hosp_badge.configure(
                text=f"● รพ.: {self._config.get_hospcode_display()}",
                text_color="#065F46",
                fg_color="#D1FAE5",
            )
        else:
            self._hosp_badge.configure(
                text="● รพ.: ยังไม่ตั้งค่า",
                text_color="#92400E",
                fg_color="#FEF3C7",
            )

        if self._config.is_db_configured():
            self._db_badge.configure(
                text=f"● DB: {self._config.db_host}/{self._config.db_name}",
                text_color="#065F46",
                fg_color="#D1FAE5",
            )
            self._footer_left.configure(
                text=f"HOSxP MySQL: {self._config.db_host}:{self._config.db_port} / {self._config.db_name}"
            )
        else:
            self._db_badge.configure(
                text="● DB: ยังไม่ตั้งค่า",
                text_color="#92400E",
                fg_color="#FEF3C7",
            )
            self._footer_left.configure(text="กรุณากดปุ่ม '⚙ ตั้งค่าระบบ' ที่แถบด้านซ้ายเพื่อกำหนดค่า MySQL และ NHSO Token")

        if self._config.is_nhso_configured():
            pid = self._config.nhso_user_person_id
            masked_pid = f"{pid[:4]}xxxx{pid[-4:]}" if len(pid) >= 9 else pid
            self._token_badge.configure(
                text=f"● Token: พร้อมใช้ ({masked_pid})",
                text_color="#065F46",
                fg_color="#D1FAE5",
            )
        else:
            self._token_badge.configure(
                text="● Token: ยังไม่ตั้งค่า",
                text_color="#92400E",
                fg_color="#FEF3C7",
            )

    def _open_settings(self) -> None:
        if self._any_page_running():
            messagebox.showinfo(
                "กำลังทำงาน",
                "กรุณารอหรือหยุดการตรวจสอบข้อมูลก่อนเปิดหน้าตั้งค่า",
                parent=self,
            )
            return
        self._settings_page.load_from_config(self._config)
        self._select_page("settings")

    def _on_config_saved(self, new_cfg: AppConfig) -> None:
        self._config = new_cfg
        self._refresh_config_badges()

    def _on_close(self) -> None:
        if self._any_page_running():
            if not messagebox.askyesno(
                "ยืนยันการปิดโปรแกรม",
                "ระบบกำลังประมวลผลอยู่ ต้องการหยุดและปิดโปรแกรมหรือไม่?",
                parent=self,
            ):
                return
            for page in self._pages.values():
                if hasattr(page, "request_cancel"):
                    page.request_cancel()
        self.destroy()


def main() -> None:
    app = HospitalCheckerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
