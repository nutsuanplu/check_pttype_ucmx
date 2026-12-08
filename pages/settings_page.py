"""
หน้าตั้งค่าระบบแบบเต็มจอในพื้นที่หลัก (Settings Page)
จัดวางแบบ 2 คอลัมน์สมดุลเพื่อให้เห็นการตั้งค่าครบทุกส่วนในหน้าเดียวโดยไม่ต้องเลื่อน
- 1. การตั้งค่าฐานข้อมูล MySQL (HOSxP) + ปุ่มทดสอบการเชื่อมต่อ
- 2. การตั้งค่า Token สปสช. (NHSO API) + ปุ่มดึง Token อัตโนมัติจาก HOSxP
- 3. การตั้งค่ารหัสสถานพยาบาล (รองรับทั้ง 5 หลัก และ 9 หลัก)
- บันทึกไฟล์ตั้งค่าแบบเข้ารหัสปลอดภัย (config.enc)
"""

from __future__ import annotations

import threading
from tkinter import messagebox
from typing import Callable

import customtkinter as ctk

from config_manager import (
    CONFIG_FILE,
    DEFAULT_WSDL_URL,
    AppConfig,
    get_encryption_method_label,
    save_config,
)
from db_service import fetch_latest_nhso_token, test_connection

FONT_FAMILY = "Leelawadee UI"


class SettingsPage(ctk.CTkFrame):
    """หน้าตั้งค่าระบบเต็มพื้นที่ (แสดงใน Content Area ของ Sidebar)"""

    PAGE_TITLE = "ตั้งค่าระบบ"
    PAGE_SUBTITLE = "กำหนดการเชื่อมต่อฐานข้อมูล HOSxP, Token สปสช. และรหัสสถานพยาบาล (เข้ารหัสปลอดภัย)"

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        get_config: Callable[[], AppConfig],
        on_saved: Callable[[AppConfig], None],
    ) -> None:
        super().__init__(master, fg_color="#F1F5F9", corner_radius=0)
        self._get_config = get_config
        self._on_saved = on_saved
        self._show_db_pw = False
        self._show_token = True

        self._build_ui()
        self.load_from_config(self._get_config())

    @property
    def is_running(self) -> bool:
        return False

    def request_cancel(self) -> None:
        pass

    def _build_ui(self) -> None:
        # พื้นที่หลักแบบ 2 คอลัมน์ (ซ้าย-ขวา) เห็นครบทั้งหมดโดยไม่ต้องเลื่อน
        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=18, pady=(12, 8))
        content.grid_columnconfigure(0, weight=1, uniform="settings_col")
        content.grid_columnconfigure(1, weight=1, uniform="settings_col")
        content.grid_rowconfigure(0, weight=1)

        left_col = ctk.CTkFrame(content, fg_color="transparent")
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        right_col = ctk.CTkFrame(content, fg_color="transparent")
        right_col.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        self._build_db_card(left_col)
        self._build_hospcode_card(left_col)
        self._build_nhso_card(right_col)
        self._build_throttle_card(right_col)

        # แถบปุ่มบันทึกด้านล่าง
        action_bar = ctk.CTkFrame(
            self,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color="#E2E8F0",
        )
        action_bar.pack(fill="x", padx=18, pady=(0, 12))

        self._save_status_lbl = ctk.CTkLabel(
            action_bar,
            text=f"🔒 ข้อมูลทั้งหมดจะถูกเข้ารหัสปลอดภัยก่อนบันทึก ({get_encryption_method_label()})",
            font=(FONT_FAMILY, 12),
            text_color="#475569",
        )
        self._save_status_lbl.pack(side="left", padx=16, pady=12)

        ctk.CTkButton(
            action_bar,
            text="💾 บันทึกการตั้งค่า (เข้ารหัสปลอดภัย)",
            width=245,
            height=40,
            corner_radius=9,
            fg_color="#0F766E",
            hover_color="#115E59",
            text_color="#FFFFFF",
            font=(FONT_FAMILY, 13, "bold"),
            command=self._on_save,
        ).pack(side="right", padx=(8, 16), pady=10)

        ctk.CTkButton(
            action_bar,
            text="↩ คืนค่าที่บันทึกไว้",
            width=136,
            height=40,
            corner_radius=9,
            fg_color="#F1F5F9",
            hover_color="#E2E8F0",
            text_color="#334155",
            font=(FONT_FAMILY, 12, "bold"),
            command=self._on_reset,
        ).pack(side="right", pady=10)

    def _build_db_card(self, parent: ctk.CTkFrame) -> None:
        card = ctk.CTkFrame(
            parent,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color="#E2E8F0",
        )
        card.pack(fill="x", pady=(0, 14))

        ctk.CTkLabel(
            card,
            text="1. การตั้งค่าฐานข้อมูล MySQL (HOSxP)",
            font=(FONT_FAMILY, 14, "bold"),
            text_color="#0F766E",
        ).pack(anchor="w", padx=18, pady=(14, 10))

        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.pack(fill="x", padx=18, pady=(0, 8))
        grid.grid_columnconfigure(0, weight=3)
        grid.grid_columnconfigure(1, weight=2)

        # Host + Port
        ctk.CTkLabel(grid, text="Host / IP Server", font=(FONT_FAMILY, 12, "bold"), text_color="#334155").grid(
            row=0, column=0, sticky="w", pady=(0, 3)
        )
        ctk.CTkLabel(grid, text="Port", font=(FONT_FAMILY, 12, "bold"), text_color="#334155").grid(
            row=0, column=1, sticky="w", padx=(12, 0), pady=(0, 3)
        )

        self._host_entry = ctk.CTkEntry(
            grid,
            placeholder_text="เช่น 127.0.0.1 หรือ 192.168.1.10",
            height=36,
            font=(FONT_FAMILY, 13),
        )
        self._host_entry.grid(row=1, column=0, sticky="ew", pady=(0, 10))

        self._port_entry = ctk.CTkEntry(
            grid,
            placeholder_text="3306",
            height=36,
            font=(FONT_FAMILY, 13),
        )
        self._port_entry.grid(row=1, column=1, sticky="ew", padx=(12, 0), pady=(0, 10))

        # Username + Password
        ctk.CTkLabel(grid, text="Username", font=(FONT_FAMILY, 12, "bold"), text_color="#334155").grid(
            row=2, column=0, sticky="w", pady=(0, 3)
        )
        ctk.CTkLabel(grid, text="Password", font=(FONT_FAMILY, 12, "bold"), text_color="#334155").grid(
            row=2, column=1, sticky="w", padx=(12, 0), pady=(0, 3)
        )

        self._user_entry = ctk.CTkEntry(
            grid,
            placeholder_text="เช่น sa หรือ hosxp_read",
            height=36,
            font=(FONT_FAMILY, 13),
        )
        self._user_entry.grid(row=3, column=0, sticky="ew", pady=(0, 10))

        pw_frame = ctk.CTkFrame(grid, fg_color="transparent")
        pw_frame.grid(row=3, column=1, sticky="ew", padx=(12, 0), pady=(0, 10))
        pw_frame.grid_columnconfigure(0, weight=1)

        self._pass_entry = ctk.CTkEntry(
            pw_frame,
            placeholder_text="รหัสผ่าน MySQL",
            show="•",
            height=36,
            font=(FONT_FAMILY, 13),
        )
        self._pass_entry.grid(row=0, column=0, sticky="ew")

        self._toggle_pw_btn = ctk.CTkButton(
            pw_frame,
            text="แสดง",
            width=52,
            height=36,
            fg_color="#E2E8F0",
            hover_color="#CBD5E1",
            text_color="#334155",
            font=(FONT_FAMILY, 11),
            command=self._toggle_db_password,
        )
        self._toggle_pw_btn.grid(row=0, column=1, padx=(6, 0))

        # Database + Charset
        ctk.CTkLabel(
            grid, text="ชื่อฐานข้อมูล (Database Name)", font=(FONT_FAMILY, 12, "bold"), text_color="#334155"
        ).grid(row=4, column=0, sticky="w", pady=(0, 3))
        ctk.CTkLabel(grid, text="Charset", font=(FONT_FAMILY, 12, "bold"), text_color="#334155").grid(
            row=4, column=1, sticky="w", padx=(12, 0), pady=(0, 3)
        )

        self._dbname_entry = ctk.CTkEntry(
            grid,
            placeholder_text="เช่น hos",
            height=36,
            font=(FONT_FAMILY, 13),
        )
        self._dbname_entry.grid(row=5, column=0, sticky="ew", pady=(0, 8))

        self._charset_var = ctk.StringVar(value="utf8mb4")
        ctk.CTkOptionMenu(
            grid,
            values=["utf8mb4", "utf8", "tis620"],
            variable=self._charset_var,
            height=36,
            fg_color="#F8FAFC",
            button_color="#CBD5E1",
            button_hover_color="#94A3B8",
            text_color="#0F172A",
            font=(FONT_FAMILY, 12),
        ).grid(row=5, column=1, sticky="ew", padx=(12, 0), pady=(0, 8))

        test_row = ctk.CTkFrame(card, fg_color="transparent")
        test_row.pack(fill="x", padx=18, pady=(4, 14))

        self._test_btn = ctk.CTkButton(
            test_row,
            text="🔌 ทดสอบการเชื่อมต่อ MySQL",
            height=35,
            corner_radius=8,
            fg_color="#0284C7",
            hover_color="#0369A1",
            text_color="#FFFFFF",
            font=(FONT_FAMILY, 12, "bold"),
            command=self._on_test_connection,
        )
        self._test_btn.pack(side="left")

        self._db_status_lbl = ctk.CTkLabel(
            test_row,
            text="",
            font=(FONT_FAMILY, 12),
            text_color="#475569",
            wraplength=310,
            justify="left",
        )
        self._db_status_lbl.pack(side="left", padx=(12, 0))

    def _build_hospcode_card(self, parent: ctk.CTkFrame) -> None:
        card = ctk.CTkFrame(
            parent,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color="#E2E8F0",
        )
        card.pack(fill="x")

        ctk.CTkLabel(
            card,
            text="3. การตั้งค่ารหัสสถานพยาบาล (สำหรับ HDC Data Exchange)",
            font=(FONT_FAMILY, 14, "bold"),
            text_color="#0F766E",
        ).pack(anchor="w", padx=18, pady=(14, 4))

        ctk.CTkLabel(
            card,
            text="รองรับทั้งรหัส 5 หลัก (ปัจจุบัน) และ 9 หลัก ระบบจะเทียบกับคอลัมน์ hoscode อัตโนมัติ",
            font=(FONT_FAMILY, 11),
            text_color="#64748B",
        ).pack(anchor="w", padx=18, pady=(0, 10))

        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.pack(fill="x", padx=18, pady=(0, 16))
        grid.grid_columnconfigure(0, weight=1)
        grid.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            grid,
            text="รหัสสถานพยาบาล 5 หลัก (ปัจจุบัน)",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#334155",
        ).grid(row=0, column=0, sticky="w", pady=(0, 3))

        ctk.CTkLabel(
            grid,
            text="รหัสสถานพยาบาล 9 หลัก (รองรับอนาคต)",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#334155",
        ).grid(row=0, column=1, sticky="w", padx=(12, 0), pady=(0, 3))

        self._hosp5_entry = ctk.CTkEntry(
            grid,
            placeholder_text="เช่น 11295",
            height=36,
            font=(FONT_FAMILY, 13),
        )
        self._hosp5_entry.grid(row=1, column=0, sticky="ew")

        self._hosp9_entry = ctk.CTkEntry(
            grid,
            placeholder_text="เช่น 001129500 หรือ EA0011295",
            height=36,
            font=(FONT_FAMILY, 13),
        )
        self._hosp9_entry.grid(row=1, column=1, sticky="ew", padx=(12, 0))

    def _build_nhso_card(self, parent: ctk.CTkFrame) -> None:
        card = ctk.CTkFrame(
            parent,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color="#E2E8F0",
        )
        card.pack(fill="x", pady=(0, 12))

        hdr = ctk.CTkFrame(card, fg_color="transparent")
        hdr.pack(fill="x", padx=18, pady=(12, 4))

        ctk.CTkLabel(
            hdr,
            text="2. การตั้งค่า Token สปสช. (NHSO API)",
            font=(FONT_FAMILY, 14, "bold"),
            text_color="#0F766E",
        ).pack(side="left")

        self._pull_token_btn = ctk.CTkButton(
            hdr,
            text="⬇ ดึง Token จาก HOSxP",
            height=30,
            corner_radius=8,
            fg_color="#0F766E",
            hover_color="#115E59",
            text_color="#FFFFFF",
            font=(FONT_FAMILY, 12, "bold"),
            command=self._on_pull_token,
        )
        self._pull_token_btn.pack(side="right")

        ctk.CTkLabel(
            card,
            text="ดึงอัตโนมัติจากตาราง nhso_token (is_invalid = 'N' ล่าสุด) หรือคัดลอกมาวางเองได้โดยตรง",
            font=(FONT_FAMILY, 11),
            text_color="#64748B",
        ).pack(anchor="w", padx=18, pady=(0, 8))

        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.pack(fill="x", padx=18, pady=(0, 4))
        grid.grid_columnconfigure(0, weight=1)
        grid.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            grid,
            text="เลขบัตรประชาชนเจ้าหน้าที่ (user_person_id)",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#334155",
        ).grid(row=0, column=0, sticky="w", pady=(0, 2))

        ctk.CTkLabel(
            grid,
            text="รหัส Token สปสช. (smctoken)",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#334155",
        ).grid(row=0, column=1, sticky="w", padx=(10, 0), pady=(0, 2))

        self._person_id_entry = ctk.CTkEntry(
            grid,
            placeholder_text="เลขบัตรประชาชน 13 หลัก",
            height=34,
            font=(FONT_FAMILY, 12),
        )
        self._person_id_entry.grid(row=1, column=0, sticky="ew", pady=(0, 8))

        token_row = ctk.CTkFrame(grid, fg_color="transparent")
        token_row.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=(0, 8))
        token_row.grid_columnconfigure(0, weight=1)

        self._token_entry = ctk.CTkEntry(
            token_row,
            placeholder_text="วางค่า smctoken ที่นี่",
            height=34,
            font=(FONT_FAMILY, 12),
        )
        self._token_entry.grid(row=0, column=0, sticky="ew")

        self._toggle_tok_btn = ctk.CTkButton(
            token_row,
            text="ซ่อน",
            width=48,
            height=34,
            fg_color="#E2E8F0",
            hover_color="#CBD5E1",
            text_color="#334155",
            font=(FONT_FAMILY, 11),
            command=self._toggle_token_visibility,
        )
        self._toggle_tok_btn.grid(row=0, column=1, padx=(5, 0))

        ctk.CTkLabel(
            grid,
            text="WSDL Endpoint URL",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#334155",
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(0, 2))

        self._wsdl_entry = ctk.CTkEntry(
            grid,
            placeholder_text=DEFAULT_WSDL_URL,
            height=34,
            font=(FONT_FAMILY, 12),
        )
        self._wsdl_entry.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(0, 4))

        self._token_status_lbl = ctk.CTkLabel(
            card,
            text="",
            font=(FONT_FAMILY, 11),
            text_color="#475569",
            wraplength=500,
            justify="left",
        )
        self._token_status_lbl.pack(anchor="w", padx=18, pady=(0, 8))

    def _build_throttle_card(self, parent: ctk.CTkFrame) -> None:
        card = ctk.CTkFrame(
            parent,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color="#E2E8F0",
        )
        card.pack(fill="x")

        ctk.CTkLabel(
            card,
            text="4. การแบ่งช่วง Query และการหน่วงเวลา API (ใช้กับทั้ง 3 เมนู)",
            font=(FONT_FAMILY, 14, "bold"),
            text_color="#0F766E",
        ).pack(anchor="w", padx=18, pady=(12, 2))

        ctk.CTkLabel(
            card,
            text="ช่วยลดภาระ HOSxP และป้องกันถูกตัดการเชื่อมต่อจาก สปสช. เมื่อตรวจสอบข้อมูลจำนวนมาก",
            font=(FONT_FAMILY, 11),
            text_color="#64748B",
        ).pack(anchor="w", padx=18, pady=(0, 8))

        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.pack(fill="x", padx=18, pady=(0, 6))
        grid.grid_columnconfigure(0, weight=1)
        grid.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            grid,
            text="ขนาดรอบดึง Query (แถว/รอบ)",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#334155",
        ).grid(row=0, column=0, sticky="w", pady=(0, 2))

        ctk.CTkLabel(
            grid,
            text="หน่วงเวลาเรียก API (มิลลิวินาที, 0=ไม่หน่วง)",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#334155",
        ).grid(row=0, column=1, sticky="w", padx=(12, 0), pady=(0, 2))

        self._batch_size_entry = ctk.CTkEntry(
            grid,
            placeholder_text="500",
            height=34,
            font=(FONT_FAMILY, 12),
        )
        self._batch_size_entry.grid(row=1, column=0, sticky="ew", pady=(0, 8))

        self._delay_ms_entry = ctk.CTkEntry(
            grid,
            placeholder_text="100",
            height=34,
            font=(FONT_FAMILY, 12),
        )
        self._delay_ms_entry.grid(row=1, column=1, sticky="ew", padx=(12, 0), pady=(0, 8))

        ctk.CTkLabel(
            grid,
            text="พักรอบทุกๆ (ครั้งที่เรียก API, 0=ไม่พัก)",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#334155",
        ).grid(row=2, column=0, sticky="w", pady=(0, 2))

        ctk.CTkLabel(
            grid,
            text="ระยะเวลาพักต่อรอบ (วินาที)",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#334155",
        ).grid(row=2, column=1, sticky="w", padx=(12, 0), pady=(0, 2))

        self._cooldown_every_entry = ctk.CTkEntry(
            grid,
            placeholder_text="300",
            height=34,
            font=(FONT_FAMILY, 12),
        )
        self._cooldown_every_entry.grid(row=3, column=0, sticky="ew", pady=(0, 8))

        self._cooldown_sec_entry = ctk.CTkEntry(
            grid,
            placeholder_text="3.0",
            height=34,
            font=(FONT_FAMILY, 12),
        )
        self._cooldown_sec_entry.grid(row=3, column=1, sticky="ew", padx=(12, 0), pady=(0, 8))

        self._auto_refresh_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            card,
            text="ดึง Token ใหม่อัตโนมัติจากตาราง nhso_token เมื่อ Token หมดอายุระหว่างทาง",
            variable=self._auto_refresh_var,
            fg_color="#0F766E",
            hover_color="#115E59",
            text_color="#1E293B",
            font=(FONT_FAMILY, 12),
        ).pack(anchor="w", padx=18, pady=(2, 12))

    def load_from_config(self, cfg: AppConfig) -> None:
        """โหลดค่าการตั้งค่าล่าสุดลงช่องกรอกทั้งหมด"""
        for entry, val in (
            (self._host_entry, cfg.db_host),
            (self._port_entry, str(cfg.db_port or 3306)),
            (self._user_entry, cfg.db_user),
            (self._pass_entry, cfg.db_password),
            (self._dbname_entry, cfg.db_name),
            (self._person_id_entry, cfg.nhso_user_person_id),
            (self._token_entry, cfg.nhso_smctoken),
            (self._wsdl_entry, cfg.nhso_wsdl_url or DEFAULT_WSDL_URL),
            (self._hosp5_entry, cfg.hospcode_5),
            (self._hosp9_entry, cfg.hospcode_9),
            (self._batch_size_entry, str(cfg.query_batch_size)),
            (self._delay_ms_entry, str(cfg.api_delay_ms)),
            (self._cooldown_every_entry, str(cfg.api_cooldown_every)),
            (self._cooldown_sec_entry, f"{cfg.api_cooldown_sec:g}"),
        ):
            entry.delete(0, "end")
            entry.insert(0, val)

        self._charset_var.set(cfg.db_charset or "utf8mb4")
        self._auto_refresh_var.set(bool(cfg.auto_refresh_token))
        self._db_status_lbl.configure(text="")
        self._token_status_lbl.configure(text="")

    def _collect_config(self) -> AppConfig:
        port_raw = self._port_entry.get().strip()
        try:
            port = int(port_raw) if port_raw else 3306
            if not (1 <= port <= 65535):
                raise ValueError
        except ValueError as exc:
            raise ValueError("กรุณาระบุหมายเลข Port เป็นตัวเลขระหว่าง 1 - 65535") from exc

        hosp5 = self._hosp5_entry.get().strip()
        hosp9 = self._hosp9_entry.get().strip()
        if hosp5 and len(hosp5) != 5:
            raise ValueError("รหัสสถานพยาบาล 5 หลัก ต้องมีจำนวน 5 ตัวอักษร (เช่น 11295)")
        if hosp9 and len(hosp9) != 9:
            raise ValueError("รหัสสถานพยาบาล 9 หลัก ต้องมีจำนวน 9 ตัวอักษร (เช่น 001129500)")

        try:
            batch_size = int(self._batch_size_entry.get().strip() or "500")
            if not (50 <= batch_size <= 10000):
                raise ValueError
        except ValueError as exc:
            raise ValueError("ขนาดรอบดึง Query ต้องเป็นตัวเลขระหว่าง 50 - 10,000 แถว/รอบ") from exc

        try:
            delay_ms = int(self._delay_ms_entry.get().strip() or "0")
            if not (0 <= delay_ms <= 10000):
                raise ValueError
        except ValueError as exc:
            raise ValueError("หน่วงเวลาเรียก API ต้องเป็นตัวเลขระหว่าง 0 - 10,000 มิลลิวินาที") from exc

        try:
            cooldown_every = int(self._cooldown_every_entry.get().strip() or "0")
            if not (0 <= cooldown_every <= 50000):
                raise ValueError
        except ValueError as exc:
            raise ValueError("จำนวนครั้งก่อนพักรอบต้องเป็นตัวเลขตั้งแต่ 0 ขึ้นไป") from exc

        try:
            cooldown_sec = float(self._cooldown_sec_entry.get().strip() or "0")
            if not (0.0 <= cooldown_sec <= 300.0):
                raise ValueError
        except ValueError as exc:
            raise ValueError("ระยะเวลาพักต่อรอบต้องเป็นตัวเลขระหว่าง 0 - 300 วินาที") from exc

        return AppConfig(
            db_host=self._host_entry.get().strip(),
            db_port=port,
            db_user=self._user_entry.get().strip(),
            db_password=self._pass_entry.get(),
            db_name=self._dbname_entry.get().strip(),
            db_charset=self._charset_var.get().strip() or "utf8mb4",
            nhso_user_person_id=self._person_id_entry.get().strip(),
            nhso_smctoken=self._token_entry.get().strip(),
            nhso_wsdl_url=self._wsdl_entry.get().strip() or DEFAULT_WSDL_URL,
            hospcode_5=hosp5,
            hospcode_9=hosp9,
            query_batch_size=batch_size,
            api_delay_ms=delay_ms,
            api_cooldown_every=cooldown_every,
            api_cooldown_sec=cooldown_sec,
            auto_refresh_token=bool(self._auto_refresh_var.get()),
        )

    def _toggle_db_password(self) -> None:
        self._show_db_pw = not self._show_db_pw
        self._pass_entry.configure(show="" if self._show_db_pw else "•")
        self._toggle_pw_btn.configure(text="ซ่อน" if self._show_db_pw else "แสดง")

    def _toggle_token_visibility(self) -> None:
        self._show_token = not self._show_token
        self._token_entry.configure(show="" if self._show_token else "•")
        self._toggle_tok_btn.configure(text="ซ่อน" if self._show_token else "แสดง")

    def _on_test_connection(self) -> None:
        try:
            cfg = self._collect_config()
        except ValueError as exc:
            self._db_status_lbl.configure(text=str(exc), text_color="#DC2626")
            return

        self._test_btn.configure(state="disabled", text="กำลังเชื่อมต่อ...")
        self._db_status_lbl.configure(text="กำลังทดสอบการเชื่อมต่อฐานข้อมูล...", text_color="#0284C7")

        def worker() -> None:
            ok, msg = test_connection(cfg)
            self.after(0, lambda: self._finish_test_connection(ok, msg))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_test_connection(self, ok: bool, msg: str) -> None:
        if not self.winfo_exists():
            return
        self._test_btn.configure(state="normal", text="🔌 ทดสอบการเชื่อมต่อ MySQL")
        if ok:
            self._db_status_lbl.configure(text=f"✔ {msg}", text_color="#059669")
        else:
            self._db_status_lbl.configure(text=f"✖ {msg}", text_color="#DC2626")

    def _on_pull_token(self) -> None:
        try:
            cfg = self._collect_config()
        except ValueError as exc:
            self._token_status_lbl.configure(text=str(exc), text_color="#DC2626")
            return

        self._pull_token_btn.configure(state="disabled", text="กำลังดึง Token...")
        self._token_status_lbl.configure(text="กำลังดึงข้อมูลจากตาราง nhso_token ใน HOSxP...", text_color="#0284C7")

        def worker() -> None:
            try:
                cid, token = fetch_latest_nhso_token(cfg)
                self.after(0, lambda: self._finish_pull_token(True, cid, token, ""))
            except Exception as exc:
                self.after(0, lambda err=str(exc): self._finish_pull_token(False, "", "", err))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_pull_token(self, ok: bool, cid: str, token: str, err: str) -> None:
        if not self.winfo_exists():
            return
        self._pull_token_btn.configure(state="normal", text="⬇ ดึง Token จาก HOSxP")
        if ok:
            self._person_id_entry.delete(0, "end")
            self._person_id_entry.insert(0, cid)
            self._token_entry.delete(0, "end")
            self._token_entry.insert(0, token)
            self._token_status_lbl.configure(
                text=f"✔ ดึง Token ล่าสุดสำเร็จ (user_person_id: {cid})",
                text_color="#059669",
            )
        else:
            self._token_status_lbl.configure(
                text=f"✖ ดึง Token ไม่สำเร็จ: {err}",
                text_color="#DC2626",
            )

    def _on_reset(self) -> None:
        self.load_from_config(self._get_config())
        self._save_status_lbl.configure(
            text="↩ คืนค่าตามข้อมูลที่บันทึกไว้ล่าสุดแล้ว",
            text_color="#475569",
        )

    def _on_save(self) -> None:
        parent_win = self.winfo_toplevel()
        try:
            cfg = self._collect_config()
            save_config(cfg)
        except Exception as exc:
            messagebox.showerror("บันทึกการตั้งค่าไม่สำเร็จ", str(exc), parent=parent_win)
            return

        self._on_saved(cfg)
        self._save_status_lbl.configure(
            text="✔ บันทึกการตั้งค่าแบบเข้ารหัสปลอดภัยเรียบร้อยแล้ว",
            text_color="#059669",
        )
        messagebox.showinfo(
            "บันทึกสำเร็จ",
            "บันทึกการตั้งค่าแบบเข้ารหัสปลอดภัยเรียบร้อยแล้ว",
            parent=parent_win,
        )
