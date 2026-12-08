"""
หน้าเมนู Check Death NCDs (Page Frame)
- โหลดรายชื่อคลินิกที่เปิดใช้งาน (active_status = 'Y') จากฐานข้อมูล HOSxP
- ดึงรายชื่อผู้ป่วยในคลินิกที่เลือก (clinic_member_status_id = '1')
- ตรวจสอบสิทธิและสถานะเสียชีวิต/จำหน่ายผ่าน NHSO Web Service (UCWSTokenP1)
- แสดงผลทุก status ในตาราง (ไฮไลต์เคส status '003' ตาย หรือจำหน่าย) พร้อมคัดลอก CID / คลิกขวา / Ctrl+C
- ส่งออกไฟล์ Excel เฉพาะเคส status == '003'
"""

from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from typing import Callable

import customtkinter as ctk

from config_manager import AppConfig
from db_service import (
    count_clinic_members,
    fetch_active_clinics,
    fetch_latest_nhso_token,
    iter_clinic_members_chunked,
)
from excel_exporter import (
    DEATH_NCDS_TARGET_STATUS,
    export_death_ncds_status_003_to_excel,
    filter_status_003,
)
from nhso_service import NHSOClient

FONT_FAMILY = "Leelawadee UI"

DEATH_NCDS_TABLE_COLUMNS = (
    ("no", "ลำดับ", 56, "center"),
    ("cid", "cid", 132, "center"),
    ("hn", "hn", 95, "center"),
    ("pname", "pname", 70, "center"),
    ("fname", "fname", 125, "w"),
    ("lname", "lname", 135, "w"),
    ("clinic", "clinic", 66, "center"),
    ("clinic_name", "clinic_name", 170, "w"),
    ("regdate", "regdate", 96, "center"),
    ("lastvisit", "lastvisit", 96, "center"),
    ("pttype", "pttype", 66, "center"),
    ("pttypename", "pttypename", 180, "w"),
    ("status", "status", 76, "center"),
    ("status_desc", "status_desc", 220, "w"),
    ("hmain", "hmain", 76, "center"),
    ("hmain_name", "hmain_name", 190, "w"),
    ("hmain_op", "hmain_op", 82, "center"),
    ("hmain_op_name", "hmain_op_name", 190, "w"),
    ("hsub", "hsub", 76, "center"),
    ("hsub_name", "hsub_name", 190, "w"),
    ("maininscl", "maininscl", 84, "center"),
    ("maininscl_name", "maininscl_name", 190, "w"),
    ("subinscl", "subinscl", 84, "center"),
    ("subinscl_name", "subinscl_name", 190, "w"),
    ("_error", "หมายเหตุ", 210, "w"),
)


class DeathNCDsDetailDialog(ctk.CTkToplevel):
    """หน้าต่างแสดงรายละเอียดทั้งหมดของแถวที่ดับเบิลคลิก"""

    def __init__(self, master: ctk.CTkBaseClass, row: dict[str, str]) -> None:
        super().__init__(master)
        self.title(f"รายละเอียด Check Death NCDs — CID: {row.get('cid', '')}")
        self.geometry("580x650")
        self.resizable(False, True)
        self.configure(fg_color="#F8FAFC")
        self.transient(master.winfo_toplevel())

        header = ctk.CTkFrame(self, fg_color="#0F766E", corner_radius=0)
        header.pack(fill="x")
        ctk.CTkLabel(
            header,
            text=f"ข้อมูลผู้ป่วยคลินิก NCDs  (status: {row.get('status') or '-'})",
            font=(FONT_FAMILY, 15, "bold"),
            text_color="#FFFFFF",
        ).pack(anchor="w", padx=18, pady=12)

        scroll = ctk.CTkScrollableFrame(self, fg_color="#FFFFFF")
        scroll.pack(fill="both", expand=True, padx=14, pady=12)
        scroll.grid_columnconfigure(1, weight=1)

        fields = [
            ("cid", "เลขบัตรประชาชน (cid)"),
            ("hn", "HN"),
            ("pname", "คำนำหน้า (pname)"),
            ("fname", "ชื่อ (fname)"),
            ("lname", "นามสกุล (lname)"),
            ("clinic", "รหัสคลินิก (clinic)"),
            ("clinic_name", "ชื่อคลินิก (clinic_name)"),
            ("regdate", "วันที่ขึ้นทะเบียน (regdate)"),
            ("lastvisit", "วันที่มารับบริการล่าสุด (lastvisit)"),
            ("pttype", "รหัสสิทธิ HOSxP (pttype)"),
            ("pttypename", "ชื่อสิทธิ HOSxP (pttypename)"),
            ("status", "สถานะ สปสช. (status)"),
            ("status_desc", "คำอธิบายสถานะ (status_desc)"),
            ("hmain", "hmain"),
            ("hmain_name", "hmain_name"),
            ("hmain_op", "hmain_op"),
            ("hmain_op_name", "hmain_op_name"),
            ("hsub", "hsub"),
            ("hsub_name", "hsub_name"),
            ("maininscl", "maininscl"),
            ("maininscl_name", "maininscl_name"),
            ("subinscl", "subinscl"),
            ("subinscl_name", "subinscl_name"),
            ("_error", "หมายเหตุ / ข้อผิดพลาด"),
        ]

        for idx, (key, label) in enumerate(fields):
            val = row.get(key, "") or "-"
            ctk.CTkLabel(
                scroll,
                text=label,
                font=(FONT_FAMILY, 12, "bold"),
                text_color="#475569",
                anchor="w",
            ).grid(row=idx, column=0, sticky="w", padx=(10, 14), pady=4)

            val_color = "#B45309" if (key == "status" and val == DEATH_NCDS_TARGET_STATUS) else "#0F172A"
            ctk.CTkLabel(
                scroll,
                text=val,
                font=(FONT_FAMILY, 12, "bold" if key in ("cid", "status") else "normal"),
                text_color=val_color,
                anchor="w",
                wraplength=330,
                justify="left",
            ).grid(row=idx, column=1, sticky="w", padx=(0, 10), pady=4)

        footer = ctk.CTkFrame(self, fg_color="#F1F5F9", corner_radius=0)
        footer.pack(fill="x", side="bottom")

        def copy_cid() -> None:
            cid_val = row.get("cid", "")
            if cid_val:
                self.clipboard_clear()
                self.clipboard_append(cid_val)

        ctk.CTkButton(
            footer,
            text="คัดลอก CID",
            width=110,
            height=34,
            fg_color="#E2E8F0",
            hover_color="#CBD5E1",
            text_color="#1E293B",
            font=(FONT_FAMILY, 12),
            command=copy_cid,
        ).pack(side="left", padx=14, pady=10)

        ctk.CTkButton(
            footer,
            text="ปิด",
            width=90,
            height=34,
            fg_color="#0F766E",
            hover_color="#115E59",
            text_color="#FFFFFF",
            font=(FONT_FAMILY, 12, "bold"),
            command=self.destroy,
        ).pack(side="right", padx=14, pady=10)

        self.after(20, lambda: (self.lift(), self.grab_set(), self.focus_force()))


class NCDsCheckPage(ctk.CTkFrame):
    """หน้าจอเมนู Check Death NCDs — ตรวจสอบสถานะเสียชีวิต/จำหน่ายผู้ป่วยคลินิก NCDs"""

    PAGE_TITLE = "Check Death NCDs"
    PAGE_SUBTITLE = "เลือกคลินิกจาก HOSxP (status = 1) • ตรวจสอบสิทธิ สปสช. • ส่งออก Excel เฉพาะ status '003' (ตาย หรือจำหน่าย)"

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        get_config: Callable[[], AppConfig],
        open_settings: Callable[[], None],
        on_busy_change: Callable[[bool], None] | None = None,
    ) -> None:
        super().__init__(master, fg_color="#F1F5F9", corner_radius=0)
        self._get_config = get_config
        self._open_settings = open_settings
        self._on_busy_change = on_busy_change

        self._clinics: list[tuple[str, str]] = []  # [(code, name), ...]
        self._clinic_display_to_code: dict[str, str] = {}
        self._loading_clinics = False

        self._results: list[dict[str, str]] = []
        self._filtered_indices: list[int] = []
        self._is_running = False
        self._cancel_event = threading.Event()
        self._msg_queue: queue.Queue[tuple[str, object]] = queue.Queue()

        self._total_from_db = 0
        self._checked_count = 0
        self._status_003_count = 0
        self._error_count = 0
        self._last_checked_clinic_code = ""

        self._build_ui()

    @property
    def is_running(self) -> bool:
        return self._is_running

    def request_cancel(self) -> None:
        if self._is_running:
            self._cancel_event.set()

    def on_page_shown(self) -> None:
        """โหลดรายชื่อคลินิกอัตโนมัติครั้งแรกเมื่อสลับเข้ามาหน้านี้หากตั้งค่า MySQL ไว้แล้ว"""
        if not self._clinics and not self._loading_clinics and self._get_config().is_db_configured():
            self._load_clinics(silent_if_unconfigured=True)

    def _build_ui(self) -> None:
        self._build_controls_card()
        self._build_kpi_row()
        self._build_progress_bar()
        self._build_table_card()

    def _build_controls_card(self) -> None:
        card = ctk.CTkFrame(
            self,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color="#E2E8F0",
        )
        card.pack(fill="x", padx=16, pady=(14, 10))

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=12)

        # ด้านซ้าย: เลือกคลินิก
        left = ctk.CTkFrame(inner, fg_color="transparent")
        left.pack(side="left", fill="x")

        ctk.CTkLabel(
            left,
            text="เลือกคลินิกที่เปิดใช้งาน (active_status = 'Y' • สมาชิกสถานะกำลังรักษา)",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#0F766E",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))

        ctk.CTkLabel(
            left,
            text="คลินิก",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#334155",
        ).grid(row=1, column=0, padx=(0, 8))

        self._clinic_var = ctk.StringVar(value="-- กดปุ่มโหลดรายชื่อคลินิก --")
        self._clinic_menu = ctk.CTkOptionMenu(
            left,
            values=["-- กดปุ่มโหลดรายชื่อคลินิก --"],
            variable=self._clinic_var,
            width=340,
            height=38,
            fg_color="#F8FAFC",
            button_color="#0F766E",
            button_hover_color="#115E59",
            text_color="#0F172A",
            dropdown_fg_color="#FFFFFF",
            dropdown_text_color="#0F172A",
            dropdown_hover_color="#CCFBF1",
            font=(FONT_FAMILY, 13),
            dropdown_font=(FONT_FAMILY, 12),
        )
        self._clinic_menu.grid(row=1, column=1)

        self._reload_clinic_btn = ctk.CTkButton(
            left,
            text="🔄 โหลดคลินิก",
            width=118,
            height=38,
            corner_radius=8,
            fg_color="#0284C7",
            hover_color="#0369A1",
            text_color="#FFFFFF",
            font=(FONT_FAMILY, 12, "bold"),
            command=lambda: self._load_clinics(silent_if_unconfigured=False),
        )
        self._reload_clinic_btn.grid(row=1, column=2, padx=(10, 0))

        # ด้านขวา: ปุ่มการทำงานหลัก
        action_group = ctk.CTkFrame(inner, fg_color="transparent")
        action_group.pack(side="right", anchor="s", pady=(18, 0))

        self._start_btn = ctk.CTkButton(
            action_group,
            text="▶ เริ่มตรวจสอบสิทธิ",
            width=154,
            height=38,
            corner_radius=9,
            fg_color="#0F766E",
            hover_color="#115E59",
            text_color="#FFFFFF",
            font=(FONT_FAMILY, 13, "bold"),
            command=self._start_check,
        )
        self._start_btn.pack(side="left", padx=(0, 6))

        self._stop_btn = ctk.CTkButton(
            action_group,
            text="⏹ หยุด",
            width=76,
            height=38,
            corner_radius=9,
            fg_color="#FEE2E2",
            hover_color="#FECACA",
            text_color="#DC2626",
            font=(FONT_FAMILY, 12, "bold"),
            state="disabled",
            command=self._stop_check,
        )
        self._stop_btn.pack(side="left", padx=(0, 6))

        self._export_btn = ctk.CTkButton(
            action_group,
            text="📊 ส่งออก Excel (003: 0)",
            width=184,
            height=38,
            corner_radius=9,
            fg_color="#059669",
            hover_color="#047857",
            text_color="#FFFFFF",
            font=(FONT_FAMILY, 12, "bold"),
            state="disabled",
            command=self._export_excel,
        )
        self._export_btn.pack(side="left")

    def _build_kpi_row(self) -> None:
        kpi_row = ctk.CTkFrame(self, fg_color="transparent")
        kpi_row.pack(fill="x", padx=16, pady=(0, 10))
        for i in range(4):
            kpi_row.grid_columnconfigure(i, weight=1, uniform="ncd_kpi")

        self._kpi_total_val = self._create_kpi_card(
            kpi_row, 0, "ผู้ป่วยในคลินิกทั้งหมด (status=1)", "0", "#0284C7", "#F0F9FF", "#BAE6FD"
        )
        self._kpi_checked_val = self._create_kpi_card(
            kpi_row, 1, "ตรวจสอบสิทธิแล้ว", "0", "#0F766E", "#F0FDFA", "#99F6E4"
        )
        self._kpi_003_val = self._create_kpi_card(
            kpi_row, 2, "พบเคส status '003' ตาย/จำหน่าย", "0", "#B45309", "#FFFBEB", "#FDE68A"
        )
        self._kpi_err_val = self._create_kpi_card(
            kpi_row, 3, "ผิดพลาด / CID ไม่สมบูรณ์", "0", "#DC2626", "#FEF2F2", "#FECACA"
        )

    def _create_kpi_card(
        self,
        parent: ctk.CTkFrame,
        col: int,
        title: str,
        value: str,
        accent: str,
        bg: str,
        border: str,
    ) -> ctk.CTkLabel:
        padx = (0, 6) if col == 0 else ((6, 0) if col == 3 else (6, 6))
        card = ctk.CTkFrame(
            parent,
            fg_color=bg,
            corner_radius=12,
            border_width=1,
            border_color=border,
        )
        card.grid(row=0, column=col, sticky="ew", padx=padx)

        ctk.CTkLabel(
            card,
            text=title,
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#475569",
        ).pack(anchor="w", padx=14, pady=(10, 0))

        val_lbl = ctk.CTkLabel(
            card,
            text=value,
            font=(FONT_FAMILY, 23, "bold"),
            text_color=accent,
        )
        val_lbl.pack(anchor="w", padx=14, pady=(0, 10))
        return val_lbl

    def _build_progress_bar(self) -> None:
        strip = ctk.CTkFrame(self, fg_color="transparent")
        strip.pack(fill="x", padx=16, pady=(0, 8))

        self._progress_bar = ctk.CTkProgressBar(
            strip,
            height=9,
            corner_radius=6,
            fg_color="#E2E8F0",
            progress_color="#0F766E",
        )
        self._progress_bar.pack(fill="x", pady=(0, 4))
        self._progress_bar.set(0)

        self._status_lbl = ctk.CTkLabel(
            strip,
            text="พร้อมทำงาน — เลือกคลินิกแล้วกดปุ่ม 'เริ่มตรวจสอบสิทธิ'",
            font=(FONT_FAMILY, 12),
            text_color="#475569",
            anchor="w",
        )
        self._status_lbl.pack(fill="x")

    def _build_table_card(self) -> None:
        card = ctk.CTkFrame(
            self,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color="#E2E8F0",
        )
        card.pack(fill="both", expand=True, padx=16, pady=(0, 10))

        toolbar = ctk.CTkFrame(card, fg_color="transparent")
        toolbar.pack(fill="x", padx=14, pady=(10, 8))

        ctk.CTkLabel(
            toolbar,
            text="ตารางผลการตรวจสอบ (คลิกขวา / Ctrl+C คัดลอก CID • ดับเบิลคลิกดูรายละเอียด)",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#0F172A",
        ).pack(side="left")

        self._copy_cid_btn = ctk.CTkButton(
            toolbar,
            text="📋 คัดลอก CID",
            width=118,
            height=30,
            corner_radius=8,
            fg_color="#0F766E",
            hover_color="#115E59",
            text_color="#FFFFFF",
            font=(FONT_FAMILY, 12, "bold"),
            state="disabled",
            command=self._copy_selected_cid,
        )
        self._copy_cid_btn.pack(side="left", padx=(12, 0))

        self._search_var = tk.StringVar()
        self._search_var.trace_add("write", lambda *_: self._refresh_table_view())

        search_entry = ctk.CTkEntry(
            toolbar,
            textvariable=self._search_var,
            placeholder_text="🔍 ค้นหา CID / HN / ชื่อ / สิทธิ / status...",
            width=220,
            height=30,
            font=(FONT_FAMILY, 12),
        )
        search_entry.pack(side="right", padx=(8, 0))

        self._filter_var = ctk.StringVar(value="แสดงทั้งหมด")
        self._filter_seg = ctk.CTkSegmentedButton(
            toolbar,
            values=["แสดงทั้งหมด", "เฉพาะ status 003", "มีข้อผิดพลาด"],
            variable=self._filter_var,
            height=30,
            selected_color="#CCFBF1",
            selected_hover_color="#99F6E4",
            unselected_color="#F1F5F9",
            unselected_hover_color="#E2E8F0",
            text_color="#0F172A",
            font=(FONT_FAMILY, 11, "bold"),
            command=lambda _v: self._refresh_table_view(),
        )
        self._filter_seg.pack(side="right")

        table_container = tk.Frame(card, bg="#FFFFFF")
        table_container.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        table_container.grid_rowconfigure(0, weight=1)
        table_container.grid_columnconfigure(0, weight=1)

        col_ids = [c[0] for c in DEATH_NCDS_TABLE_COLUMNS]
        self._tree = ttk.Treeview(
            table_container,
            columns=col_ids,
            show="headings",
            style="NHSO.Treeview",
            selectmode="browse",
        )

        for col_id, heading, width, anchor in DEATH_NCDS_TABLE_COLUMNS:
            self._tree.heading(col_id, text=heading, anchor="center")
            self._tree.column(col_id, width=width, minwidth=55, anchor=anchor, stretch=False)

        self._tree.tag_configure("odd", background="#FFFFFF", foreground="#1E293B")
        self._tree.tag_configure("even", background="#F8FAFC", foreground="#1E293B")
        self._tree.tag_configure("status_003", background="#FEF3C7", foreground="#92400E")
        self._tree.tag_configure("error", background="#FEE2E2", foreground="#991B1B")

        v_scroll = ttk.Scrollbar(table_container, orient="vertical", command=self._tree.yview)
        h_scroll = ttk.Scrollbar(table_container, orient="horizontal", command=self._tree.xview)
        self._tree.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)

        self._tree.grid(row=0, column=0, sticky="nsew")
        v_scroll.grid(row=0, column=1, sticky="ns")
        h_scroll.grid(row=1, column=0, sticky="ew")

        self._tree.bind("<Double-1>", self._on_row_double_click)
        self._tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self._tree.bind("<Button-3>", self._on_tree_right_click)
        self._tree.bind("<Control-c>", self._copy_selected_cid)
        self._tree.bind("<Control-C>", self._copy_selected_cid)

        self._context_menu = tk.Menu(self, tearoff=0, font=(FONT_FAMILY, 10))

    def _load_clinics(self, silent_if_unconfigured: bool = False) -> None:
        if self._is_running or self._loading_clinics:
            return
        cfg = self._get_config()
        parent_win = self.winfo_toplevel()

        if not cfg.is_db_configured():
            if not silent_if_unconfigured:
                if messagebox.askyesno(
                    "ยังไม่ได้ตั้งค่าฐานข้อมูล",
                    "กรุณาตั้งค่าการเชื่อมต่อ MySQL (HOSxP) ก่อนโหลดรายชื่อคลินิก\nต้องการเปิดหน้าตั้งค่าตอนนี้หรือไม่?",
                    parent=parent_win,
                ):
                    self._open_settings()
            return

        self._loading_clinics = True
        self._reload_clinic_btn.configure(state="disabled", text="กำลังโหลด...")
        self._status_lbl.configure(text="กำลังดึงรายชื่อคลินิกที่เปิดใช้งานจาก HOSxP...", text_color="#0284C7")

        cfg_snapshot = AppConfig(**cfg.__dict__)

        def worker() -> None:
            try:
                clinics = fetch_active_clinics(cfg_snapshot)
                self.after(0, lambda: self._finish_load_clinics(True, clinics, ""))
            except Exception as exc:
                self.after(0, lambda err=str(exc): self._finish_load_clinics(False, [], err))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_load_clinics(self, ok: bool, clinics: list[tuple[str, str]], err: str) -> None:
        if not self.winfo_exists():
            return
        self._loading_clinics = False
        self._reload_clinic_btn.configure(state="normal", text="🔄 โหลดคลินิก")

        if not ok:
            self._status_lbl.configure(text=f"✖ โหลดรายชื่อคลินิกไม่สำเร็จ: {err}", text_color="#DC2626")
            return

        self._clinics = clinics
        self._clinic_display_to_code.clear()

        if not clinics:
            self._clinic_menu.configure(values=["-- ไม่พบคลินิกที่เปิดใช้งาน --"])
            self._clinic_var.set("-- ไม่พบคลินิกที่เปิดใช้งาน --")
            self._status_lbl.configure(text="ไม่พบข้อมูลคลินิกที่ active_status = 'Y'", text_color="#B45309")
            return

        display_values: list[str] = []
        for code, name in clinics:
            label = f"{code} - {name}" if name else code
            display_values.append(label)
            self._clinic_display_to_code[label] = code

        self._clinic_menu.configure(values=display_values)
        self._clinic_var.set(display_values[0])
        self._status_lbl.configure(
            text=f"✔ โหลดรายชื่อคลินิกสำเร็จ {len(clinics):,} คลินิก — เลือกคลินิกแล้วกด 'เริ่มตรวจสอบสิทธิ'",
            text_color="#059669",
        )

    def _get_selected_clinic_code(self) -> str:
        return self._clinic_display_to_code.get(self._clinic_var.get(), "")

    def _set_running_state(self, running: bool) -> None:
        self._is_running = running
        self._start_btn.configure(state="disabled" if running else "normal")
        self._stop_btn.configure(state="normal" if running else "disabled")
        self._reload_clinic_btn.configure(state="disabled" if running else "normal")
        self._clinic_menu.configure(state="disabled" if running else "normal")
        self._update_export_button()
        if self._on_busy_change is not None:
            self._on_busy_change(running)

    def _update_kpis(self) -> None:
        self._kpi_total_val.configure(text=f"{self._total_from_db:,}")
        self._kpi_checked_val.configure(text=f"{self._checked_count:,}")
        self._kpi_003_val.configure(text=f"{self._status_003_count:,}")
        self._kpi_err_val.configure(text=f"{self._error_count:,}")
        self._update_export_button()

    def _update_export_button(self) -> None:
        self._export_btn.configure(text=f"📊 ส่งออก Excel (003: {self._status_003_count:,})")
        can_export = (not self._is_running) and (self._status_003_count > 0)
        self._export_btn.configure(state="normal" if can_export else "disabled")

    def _clear_results(self) -> None:
        self._results.clear()
        self._filtered_indices.clear()
        for item_id in self._tree.get_children():
            self._tree.delete(item_id)
        self._total_from_db = 0
        self._checked_count = 0
        self._status_003_count = 0
        self._error_count = 0
        self._progress_bar.set(0)
        self._copy_cid_btn.configure(state="disabled")
        self._update_kpis()

    def _row_matches_filter(self, row: dict[str, str]) -> bool:
        mode = self._filter_var.get()
        if mode == "เฉพาะ status 003" and str(row.get("status") or "").strip() != DEATH_NCDS_TARGET_STATUS:
            return False
        if mode == "มีข้อผิดพลาด" and not row.get("_error"):
            return False

        keyword = self._search_var.get().strip().lower()
        if keyword:
            haystack = " ".join(
                str(row.get(k, "") or "")
                for k in (
                    "cid",
                    "hn",
                    "pname",
                    "fname",
                    "lname",
                    "clinic",
                    "clinic_name",
                    "regdate",
                    "lastvisit",
                    "pttype",
                    "pttypename",
                    "status",
                    "status_desc",
                    "hmain",
                    "hmain_name",
                    "maininscl",
                    "maininscl_name",
                    "_error",
                )
            ).lower()
            if keyword not in haystack:
                return False
        return True

    def _insert_tree_row(self, index_0based: int, row: dict[str, str]) -> None:
        display_no = index_0based + 1
        values = [display_no] + [row.get(col_id, "") for col_id, *_ in DEATH_NCDS_TABLE_COLUMNS[1:]]

        status_val = str(row.get("status") or "").strip()
        if status_val == DEATH_NCDS_TARGET_STATUS:
            tag = "status_003"
        elif row.get("_error"):
            tag = "error"
        else:
            tag = "even" if len(self._filtered_indices) % 2 == 0 else "odd"

        self._filtered_indices.append(index_0based)
        self._tree.insert("", "end", iid=str(index_0based), values=values, tags=(tag,))

    def _refresh_table_view(self) -> None:
        for item_id in self._tree.get_children():
            self._tree.delete(item_id)
        self._filtered_indices.clear()

        for idx, row in enumerate(self._results):
            if self._row_matches_filter(row):
                self._insert_tree_row(idx, row)
        self._copy_cid_btn.configure(state="disabled")

    def _get_selected_row(self) -> dict[str, str] | None:
        selected = self._tree.selection()
        if not selected:
            return None
        try:
            idx = int(selected[0])
            return self._results[idx]
        except (ValueError, IndexError):
            return None

    def _on_tree_select(self, _event: tk.Event | None = None) -> None:
        row = self._get_selected_row()
        has_cid = bool(row and row.get("cid"))
        self._copy_cid_btn.configure(state="normal" if has_cid else "disabled")

    def _copy_text_to_clipboard(self, value: str, label: str) -> None:
        clean = (value or "").strip()
        if not clean:
            return
        top = self.winfo_toplevel()
        top.clipboard_clear()
        top.clipboard_append(clean)
        top.update_idletasks()
        self._status_lbl.configure(
            text=f"✔ คัดลอก {label}: {clean} ไปยังคลิปบอร์ดแล้ว",
            text_color="#059669",
        )

    def _copy_selected_cid(self, _event: tk.Event | None = None) -> str | None:
        row = self._get_selected_row()
        if not row:
            return None
        cid = row.get("cid", "")
        if cid:
            self._copy_text_to_clipboard(cid, "CID")
        return "break"

    def _on_tree_right_click(self, event: tk.Event) -> None:
        row_id = self._tree.identify_row(event.y)
        if not row_id:
            return
        self._tree.selection_set(row_id)
        self._tree.focus(row_id)
        self._on_tree_select()

        row = self._get_selected_row()
        if not row:
            return

        cid = row.get("cid", "")
        hn = row.get("hn", "")

        self._context_menu.delete(0, "end")
        if cid:
            self._context_menu.add_command(
                label=f"📋 คัดลอก CID  ({cid})",
                command=lambda v=cid: self._copy_text_to_clipboard(v, "CID"),
            )
        if hn:
            self._context_menu.add_command(
                label=f"คัดลอก HN  ({hn})",
                command=lambda v=hn: self._copy_text_to_clipboard(v, "HN"),
            )
        self._context_menu.add_separator()
        self._context_menu.add_command(
            label="ดูรายละเอียดแถวนี้",
            command=lambda r=row: DeathNCDsDetailDialog(self, r),
        )

        try:
            self._context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._context_menu.grab_release()

    def _on_row_double_click(self, _event: tk.Event) -> None:
        row = self._get_selected_row()
        if row:
            DeathNCDsDetailDialog(self, row)

    def _start_check(self) -> None:
        cfg = self._get_config()
        parent_win = self.winfo_toplevel()

        if not cfg.is_db_configured():
            if messagebox.askyesno(
                "ยังไม่ได้ตั้งค่าฐานข้อมูล",
                "กรุณาตั้งค่าการเชื่อมต่อ MySQL (HOSxP) ก่อนเริ่มตรวจสอบ\nต้องการเปิดหน้าตั้งค่าตอนนี้หรือไม่?",
                parent=parent_win,
            ):
                self._open_settings()
            return

        if not cfg.is_nhso_configured():
            if messagebox.askyesno(
                "ยังไม่ได้ตั้งค่า NHSO Token",
                "กรุณากำหนดค่า user_person_id และ smctoken ก่อนเริ่มตรวจสอบสิทธิ\nต้องการเปิดหน้าตั้งค่าตอนนี้หรือไม่?",
                parent=parent_win,
            ):
                self._open_settings()
            return

        clinic_code = self._get_selected_clinic_code()
        if not clinic_code:
            messagebox.showwarning(
                "ยังไม่ได้เลือกคลินิก",
                "กรุณากดปุ่ม '🔄 โหลดคลินิก' และเลือกคลินิกที่ต้องการตรวจสอบก่อนครับ",
                parent=parent_win,
            )
            return

        self._last_checked_clinic_code = clinic_code
        clinic_label = self._clinic_var.get()

        self._clear_results()
        self._cancel_event.clear()
        self._set_running_state(True)
        self._status_lbl.configure(
            text=f"กำลังดึงรายชื่อผู้ป่วยคลินิก {clinic_label} จาก HOSxP...",
            text_color="#0284C7",
        )

        while not self._msg_queue.empty():
            try:
                self._msg_queue.get_nowait()
            except queue.Empty:
                break

        cfg_snapshot = AppConfig(**cfg.__dict__)
        worker = threading.Thread(
            target=self._run_check_worker,
            args=(cfg_snapshot, clinic_code, clinic_label),
            daemon=True,
        )
        worker.start()
        self.after(60, self._poll_queue)

    def _stop_check(self) -> None:
        if self._is_running:
            self._cancel_event.set()
            self._stop_btn.configure(state="disabled")
            self._status_lbl.configure(text="กำลังหยุดการตรวจสอบสิทธิ...", text_color="#DC2626")

    def _run_check_worker(self, cfg: AppConfig, clinic_code: str, clinic_label: str) -> None:
        nhso_client: NHSOClient | None = None
        try:
            total = count_clinic_members(cfg, clinic_code)
            self._msg_queue.put(("db_loaded", total))

            if total == 0:
                self._msg_queue.put(("done", (False, f"ไม่พบผู้ป่วยสถานะกำลังรักษาในคลินิก {clinic_label}")))
                return

            if self._cancel_event.is_set():
                self._msg_queue.put(("done", (True, "ยกเลิกการทำงานก่อนเริ่มตรวจสอบสิทธิ")))
                return

            self._msg_queue.put(
                (
                    "status",
                    f"พบผู้ป่วยในคลินิก {clinic_label} จำนวน {total:,} ราย "
                    f"(แบ่งดึงทีละ {cfg.query_batch_size:,} ราย) — กำลังเชื่อมต่อ NHSO Web Service...",
                )
            )

            token_refresher = (
                (lambda: fetch_latest_nhso_token(cfg)) if cfg.auto_refresh_token else None
            )
            nhso_client = NHSOClient(
                user_person_id=cfg.nhso_user_person_id,
                smctoken=cfg.nhso_smctoken,
                wsdl_url=cfg.nhso_wsdl_url,
                api_delay_ms=cfg.api_delay_ms,
                api_cooldown_every=cfg.api_cooldown_every,
                api_cooldown_sec=cfg.api_cooldown_sec,
                token_refresher=token_refresher,
            )

            def on_item(idx: int, tot: int, merged_row: dict[str, str]) -> None:
                self._msg_queue.put(("item", (idx, tot, merged_row)))

            def on_status(msg: str) -> None:
                self._msg_queue.put(("status", msg))

            processed_so_far = 0
            chunk_no = 0
            for chunk_rows in iter_clinic_members_chunked(
                cfg=cfg,
                clinic_code=clinic_code,
                batch_size=cfg.query_batch_size,
                cancel_event=self._cancel_event,
            ):
                if self._cancel_event.is_set():
                    break
                chunk_no += 1
                on_status(
                    f"กำลังตรวจสอบชุดที่ {chunk_no} คลินิก {clinic_label} "
                    f"({len(chunk_rows):,} ราย • สะสม {processed_so_far:,}/{total:,})..."
                )
                checked_chunk = nhso_client.check_batch(
                    patients=chunk_rows,
                    cancel_event=self._cancel_event,
                    on_item_checked=on_item,
                    on_status=on_status,
                    start_index=processed_so_far,
                    overall_total=total,
                )
                processed_so_far += len(checked_chunk)

            self._msg_queue.put(("done", (self._cancel_event.is_set(), "")))
        except Exception as exc:
            self._msg_queue.put(("fatal_error", str(exc)))
        finally:
            if nhso_client is not None:
                nhso_client.close()

    def _poll_queue(self) -> None:
        finished = False
        processed = 0
        max_per_tick = 40

        while processed < max_per_tick:
            try:
                event_type, payload = self._msg_queue.get_nowait()
            except queue.Empty:
                break
            processed += 1

            if event_type == "db_loaded":
                self._total_from_db = int(payload)  # type: ignore[arg-type]
                self._update_kpis()

            elif event_type == "status":
                self._status_lbl.configure(text=str(payload), text_color="#0284C7")

            elif event_type == "item":
                idx, total, row = payload  # type: ignore[misc]
                row_index = len(self._results)
                self._results.append(row)
                self._checked_count = idx

                if str(row.get("status") or "").strip() == DEATH_NCDS_TARGET_STATUS:
                    self._status_003_count += 1
                if row.get("_error"):
                    self._error_count += 1

                if self._row_matches_filter(row):
                    self._insert_tree_row(row_index, row)

                if total > 0:
                    self._progress_bar.set(idx / total)

                cid_txt = row.get("cid") or "-"
                st_txt = row.get("status") or "-"
                self._status_lbl.configure(
                    text=f"กำลังตรวจสอบสิทธิ {idx:,} / {total:,}  (CID: {cid_txt} | status: {st_txt})",
                    text_color="#0F766E",
                )
                self._update_kpis()

            elif event_type == "fatal_error":
                finished = True
                self._set_running_state(False)
                err_msg = str(payload)
                self._status_lbl.configure(text=f"เกิดข้อผิดพลาด: {err_msg}", text_color="#DC2626")
                messagebox.showerror(
                    "เกิดข้อผิดพลาดในการตรวจสอบข้อมูล",
                    err_msg,
                    parent=self.winfo_toplevel(),
                )
                break

            elif event_type == "done":
                finished = True
                was_cancelled, custom_msg = payload  # type: ignore[misc]
                self._set_running_state(False)
                if custom_msg:
                    self._status_lbl.configure(text=custom_msg, text_color="#475569")
                elif was_cancelled:
                    self._status_lbl.configure(
                        text=(
                            f"หยุดตรวจสอบแล้ว — ตรวจสอบไป {self._checked_count:,}/{self._total_from_db:,} รายการ "
                            f"(พบเคส status '003' ตาย/จำหน่าย จำนวน {self._status_003_count:,} รายการ)"
                        ),
                        text_color="#B45309",
                    )
                else:
                    self._progress_bar.set(1.0)
                    self._status_lbl.configure(
                        text=(
                            f"✔ ตรวจสอบเสร็จสมบูรณ์ทั้งหมด {self._checked_count:,} รายการ "
                            f"— พบเคส status '003' (ตาย หรือจำหน่าย) จำนวน {self._status_003_count:,} รายการ"
                        ),
                        text_color="#059669",
                    )
                break

        if not finished and (self._is_running or not self._msg_queue.empty()):
            self.after(60, self._poll_queue)

    def _export_excel(self) -> None:
        parent_win = self.winfo_toplevel()
        rows_003 = filter_status_003(self._results)
        if not rows_003:
            messagebox.showinfo(
                "ไม่มีข้อมูลสำหรับส่งออก",
                "ไม่พบรายการที่มีค่า status = '003' (ตาย หรือจำหน่าย) สำหรับส่งออกไฟล์ Excel",
                parent=parent_win,
            )
            return

        clinic_code = self._last_checked_clinic_code or self._get_selected_clinic_code() or "clinic"
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = f"Check_Death_NCDs_{clinic_code}_status003_{ts}.xlsx"

        file_path = filedialog.asksaveasfilename(
            parent=parent_win,
            title="บันทึกไฟล์ Excel (เฉพาะ status '003' ตาย หรือจำหน่าย)",
            initialfile=default_name,
            defaultextension=".xlsx",
            filetypes=[("Excel Workbook (*.xlsx)", "*.xlsx")],
        )
        if not file_path:
            return

        try:
            count = export_death_ncds_status_003_to_excel(self._results, file_path)
        except Exception as exc:
            messagebox.showerror("ส่งออกไฟล์ Excel ไม่สำเร็จ", str(exc), parent=parent_win)
            return

        open_now = messagebox.askyesno(
            "ส่งออกไฟล์ Excel สำเร็จ",
            f"บันทึกข้อมูลเฉพาะ status '003' (ตาย หรือจำหน่าย) จำนวน {count:,} รายการเรียบร้อยแล้ว\n"
            f"ไฟล์: {file_path}\n\nต้องการเปิดไฟล์ Excel นี้ทันทีหรือไม่?",
            parent=parent_win,
        )
        if open_now:
            try:
                os.startfile(file_path)  # type: ignore[attr-defined]
            except Exception:
                pass
