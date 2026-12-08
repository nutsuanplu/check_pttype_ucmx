"""
หน้าเมนู HDC DataExchage Check (Page Frame)
- แนบไฟล์ Excel จาก HDC Data Exchange (.xlsx)
- ค้นหาเลขบัตรประชาชน 13 หลักตามเงื่อนไข pid / hoscode / ตาราง person ใน HOSxP
- ตรวจสอบสิทธิผ่าน NHSO Web Service และแสดงผลในตาราง (รองรับคัดลอก CID / คลิกขวา / Ctrl+C)
- ส่งออกไฟล์ Excel ชื่อเดิมต่อท้ายด้วย _checked_<YYYYMMDD_HHMMSS>.xlsx พร้อมต่อคอลัมน์จาก สปสช. 12 คอลัมน์
"""

from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable

import customtkinter as ctk

from config_manager import AppConfig
from excel_exporter import TARGET_STATUS
from hdc_exchange_service import (
    HDC_API_COLUMNS,
    HDC_PATIENT_PRE_HMAIN_COLUMNS,
    HDC_PERSON_TAIL_COLUMNS,
    HDCExcelData,
    build_checked_excel_filename,
    export_hdc_checked_to_excel,
    load_hdc_excel,
    process_hdc_exchange_batch,
)

FONT_FAMILY = "Leelawadee UI"

HDC_TABLE_COLUMNS = (
    ("no", "ลำดับ", 56, "center"),
    ("_orig_hoscode", "hoscode", 80, "center"),
    ("_orig_pid", "pid", 120, "center"),
    ("_resolved_cid", "cid (13 หลัก)", 130, "center"),
    ("_cid_source", "ที่มา CID", 132, "center"),
    ("_hos_hn", "hn", 92, "center"),
    ("_hos_pname", "pname", 70, "center"),
    ("_hos_fname", "fname", 120, "w"),
    ("_hos_lname", "lname", 135, "w"),
    ("_hos_addrpart", "addrpart", 95, "center"),
    ("_hos_moopart", "moopart", 74, "center"),
    ("_hos_full_name", "full_name", 220, "w"),
    ("_hos_addressid", "addressid", 90, "center"),
    ("hmain", "hmain", 76, "center"),
    ("hmain_name", "hmain_name", 185, "w"),
    ("hmain_op", "hmain_op", 80, "center"),
    ("hmain_op_name", "hmain_op_name", 185, "w"),
    ("hsub", "hsub", 76, "center"),
    ("hsub_name", "hsub_name", 185, "w"),
    ("maininscl", "maininscl", 84, "center"),
    ("maininscl_name", "maininscl_name", 185, "w"),
    ("subinscl", "subinscl", 84, "center"),
    ("subinscl_name", "subinscl_name", 185, "w"),
    ("status", "status", 74, "center"),
    ("status_desc", "status_desc", 210, "w"),
    ("_hos_house_regist_type_id", "house_regist_type_id", 145, "center"),
    ("_error", "หมายเหตุ", 230, "w"),
)


class HDCRowDetailDialog(ctk.CTkToplevel):
    """หน้าต่างแสดงรายละเอียดข้อมูลทุกคอลัมน์ของแถวที่ดับเบิลคลิก"""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        original_headers: list[str],
        row: dict[str, str],
    ) -> None:
        super().__init__(master)
        cid_txt = row.get("_resolved_cid") or row.get("cid") or "-"
        self.title(f"รายละเอียด HDC Data Exchange — CID: {cid_txt}")
        self.geometry("620x660")
        self.resizable(False, True)
        self.configure(fg_color="#F8FAFC")
        self.transient(master.winfo_toplevel())

        header = ctk.CTkFrame(self, fg_color="#0F766E", corner_radius=0)
        header.pack(fill="x")
        ctk.CTkLabel(
            header,
            text=f"ข้อมูลผู้รับบริการ  (CID: {cid_txt}  |  status: {row.get('status') or '-'})",
            font=(FONT_FAMILY, 14, "bold"),
            text_color="#FFFFFF",
        ).pack(anchor="w", padx=18, pady=12)

        scroll = ctk.CTkScrollableFrame(self, fg_color="#FFFFFF")
        scroll.pack(fill="both", expand=True, padx=14, pady=12)
        scroll.grid_columnconfigure(1, weight=1)

        orig_map = row.get("_orig_row") if isinstance(row.get("_orig_row"), dict) else row
        all_fields: list[tuple[str, str, str]] = [
            ("top", "_resolved_cid", "CID 13 หลักที่ค้นพบ"),
            ("top", "_cid_source", "วิธีค้นหา CID"),
            ("top", "_error", "หมายเหตุ / ข้อผิดพลาด"),
        ]
        for col in HDC_PATIENT_PRE_HMAIN_COLUMNS:
            all_fields.append(("hos", f"_hos_{col}", f"[HOSxP] {col}"))
        for col in HDC_API_COLUMNS:
            all_fields.append(("api", col, f"[สปสช.] {col}"))
        for col in HDC_PERSON_TAIL_COLUMNS:
            all_fields.append(("hos", f"_hos_{col}", f"[HOSxP] {col}"))
        for col in original_headers:
            all_fields.append(("orig", col, f"[Excel] {col}"))

        for idx, (source_kind, key, label) in enumerate(all_fields):
            raw_val = orig_map.get(key, "") if source_kind == "orig" else row.get(key, "")
            val = str(raw_val or "") or "-"
            lbl_color = (
                "#3730A3"
                if source_kind == "hos"
                else ("#0369A1" if source_kind == "api" else "#475569")
            )
            ctk.CTkLabel(
                scroll,
                text=label,
                font=(FONT_FAMILY, 11, "bold"),
                text_color=lbl_color,
                anchor="w",
            ).grid(row=idx, column=0, sticky="w", padx=(10, 14), pady=4)

            val_color = "#B45309" if (key == "status" and val == TARGET_STATUS) else "#0F172A"
            ctk.CTkLabel(
                scroll,
                text=val,
                font=(FONT_FAMILY, 12, "bold" if key in ("_resolved_cid", "status") else "normal"),
                text_color=val_color,
                anchor="w",
                wraplength=350,
                justify="left",
            ).grid(row=idx, column=1, sticky="w", padx=(0, 10), pady=4)

        footer = ctk.CTkFrame(self, fg_color="#F1F5F9", corner_radius=0)
        footer.pack(fill="x", side="bottom")

        def copy_cid() -> None:
            v = row.get("_resolved_cid") or ""
            if v:
                self.clipboard_clear()
                self.clipboard_append(v)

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


class HDCExchangePage(ctk.CTkFrame):
    """หน้าจอเมนู HDC DataExchage Check"""

    PAGE_TITLE = "HDC DataExchage Check"
    PAGE_SUBTITLE = "แนบไฟล์ Excel จาก HDC Data Exchange • ค้นหา CID จาก HOSxP • ตรวจสอบสิทธิ สปสช. และส่งออกไฟล์ _checked"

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

        self._excel_data: HDCExcelData | None = None
        self._results: list[dict[str, str]] = []
        self._filtered_indices: list[int] = []
        self._is_running = False
        self._cancel_event = threading.Event()
        self._msg_queue: queue.Queue[tuple[str, object]] = queue.Queue()

        self._total_rows = 0
        self._checked_count = 0
        self._success_count = 0
        self._error_count = 0

        self._build_ui()

    @property
    def is_running(self) -> bool:
        return self._is_running

    def request_cancel(self) -> None:
        if self._is_running:
            self._cancel_event.set()

    def _build_ui(self) -> None:
        self._build_file_card()
        self._build_kpi_row()
        self._build_progress_bar()
        self._build_table_card()

    def _build_file_card(self) -> None:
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

        # ด้านซ้าย: แนบไฟล์ Excel
        left = ctk.CTkFrame(inner, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(
            left,
            text="ไฟล์ Excel จาก HDC Data Exchange (.xlsx)",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#0F766E",
        ).pack(anchor="w", pady=(0, 6))

        file_row = ctk.CTkFrame(left, fg_color="transparent")
        file_row.pack(fill="x")

        self._browse_btn = ctk.CTkButton(
            file_row,
            text="📂 แนบไฟล์ Excel",
            width=142,
            height=38,
            corner_radius=9,
            fg_color="#0284C7",
            hover_color="#0369A1",
            text_color="#FFFFFF",
            font=(FONT_FAMILY, 13, "bold"),
            command=self._choose_excel_file,
        )
        self._browse_btn.pack(side="left")

        self._file_info_lbl = ctk.CTkLabel(
            file_row,
            text="ยังไม่ได้เลือกไฟล์ — กดปุ่ม 'แนบไฟล์ Excel' เพื่อนำเข้าข้อมูล",
            font=(FONT_FAMILY, 12),
            text_color="#64748B",
            anchor="w",
        )
        self._file_info_lbl.pack(side="left", padx=(12, 10), fill="x", expand=True)

        # ด้านขวา: ปุ่มประมวลผลและส่งออก
        actions = ctk.CTkFrame(inner, fg_color="transparent")
        actions.pack(side="right", anchor="s", pady=(18, 0))

        self._start_btn = ctk.CTkButton(
            actions,
            text="▶ เริ่มตรวจสอบข้อมูล",
            width=162,
            height=38,
            corner_radius=9,
            fg_color="#0F766E",
            hover_color="#115E59",
            text_color="#FFFFFF",
            font=(FONT_FAMILY, 13, "bold"),
            state="disabled",
            command=self._start_check,
        )
        self._start_btn.pack(side="left", padx=(0, 6))

        self._stop_btn = ctk.CTkButton(
            actions,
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
            actions,
            text="📊 ส่งออก Excel (_checked)",
            width=192,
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
            kpi_row.grid_columnconfigure(i, weight=1, uniform="hdc_kpi")

        self._kpi_total_val = self._create_kpi_card(
            kpi_row, 0, "รายการทั้งหมดในไฟล์ Excel", "0", "#0284C7", "#F0F9FF", "#BAE6FD"
        )
        self._kpi_checked_val = self._create_kpi_card(
            kpi_row, 1, "ตรวจสอบแล้ว", "0", "#0F766E", "#F0FDFA", "#99F6E4"
        )
        self._kpi_success_val = self._create_kpi_card(
            kpi_row, 2, "พบ CID และตรวจสิทธิสำเร็จ", "0", "#059669", "#ECFDF5", "#A7F3D0"
        )
        self._kpi_err_val = self._create_kpi_card(
            kpi_row, 3, "ไม่พบ CID / มีข้อผิดพลาด", "0", "#DC2626", "#FEF2F2", "#FECACA"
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
            text="พร้อมทำงาน — แนบไฟล์ Excel จาก HDC Data Exchange แล้วกด 'เริ่มตรวจสอบข้อมูล'",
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
            placeholder_text="🔍 ค้นหา CID / PID / ชื่อ / รพ. / status...",
            width=220,
            height=30,
            font=(FONT_FAMILY, 12),
        )
        search_entry.pack(side="right", padx=(8, 0))

        self._filter_var = ctk.StringVar(value="แสดงทั้งหมด")
        self._filter_seg = ctk.CTkSegmentedButton(
            toolbar,
            values=["แสดงทั้งหมด", "พบสิทธิ", "status 009", "มีข้อผิดพลาด"],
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

        col_ids = [c[0] for c in HDC_TABLE_COLUMNS]
        self._tree = ttk.Treeview(
            table_container,
            columns=col_ids,
            show="headings",
            style="NHSO.Treeview",
            selectmode="browse",
        )

        for col_id, heading, width, anchor in HDC_TABLE_COLUMNS:
            self._tree.heading(col_id, text=heading, anchor="center")
            self._tree.column(col_id, width=width, minwidth=48, anchor=anchor, stretch=False)

        self._tree.tag_configure("odd", background="#FFFFFF", foreground="#1E293B")
        self._tree.tag_configure("even", background="#F8FAFC", foreground="#1E293B")
        self._tree.tag_configure("status_009", background="#FEF3C7", foreground="#92400E")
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

    def _choose_excel_file(self) -> None:
        if self._is_running:
            return
        parent_win = self.winfo_toplevel()
        file_path = filedialog.askopenfilename(
            parent=parent_win,
            title="เลือกไฟล์ Excel จาก HDC Data Exchange",
            filetypes=[("Excel Workbook (*.xlsx)", "*.xlsx"), ("All Files", "*.*")],
        )
        if not file_path:
            return

        try:
            data = load_hdc_excel(file_path)
        except Exception as exc:
            messagebox.showerror("ไม่สามารถอ่านไฟล์ Excel ได้", str(exc), parent=parent_win)
            return

        self._excel_data = data
        self._clear_results(keep_total=len(data.rows))

        pid_col = data.col_map.get("pid", "")
        pid_13_cnt = sum(
            1 for r in data.rows if len((r.get(pid_col) or "").strip()) == 13 and (r.get(pid_col) or "").strip().isdigit()
        )
        lookup_cnt = len(data.rows) - pid_13_cnt

        self._file_info_lbl.configure(
            text=(
                f"✔ {data.file_path.name}  (ชีต: {data.sheet_name} • {len(data.rows):,} รายการ "
                f"| PID 13 หลัก: {pid_13_cnt:,} • ต้องค้นหา HOSxP: {lookup_cnt:,})"
            ),
            text_color="#0F766E",
        )
        self._start_btn.configure(state="normal" if data.rows else "disabled")
        self._status_lbl.configure(
            text=f"โหลดไฟล์สำเร็จ {len(data.rows):,} รายการ — กดปุ่ม 'เริ่มตรวจสอบข้อมูล' เพื่อประมวลผล",
            text_color="#0284C7",
        )

    def _set_running_state(self, running: bool) -> None:
        self._is_running = running
        self._browse_btn.configure(state="disabled" if running else "normal")
        self._start_btn.configure(state="disabled" if (running or not self._excel_data) else "normal")
        self._stop_btn.configure(state="normal" if running else "disabled")
        self._update_export_button()
        if self._on_busy_change is not None:
            self._on_busy_change(running)

    def _update_kpis(self) -> None:
        self._kpi_total_val.configure(text=f"{self._total_rows:,}")
        self._kpi_checked_val.configure(text=f"{self._checked_count:,}")
        self._kpi_success_val.configure(text=f"{self._success_count:,}")
        self._kpi_err_val.configure(text=f"{self._error_count:,}")
        self._update_export_button()

    def _update_export_button(self) -> None:
        can_export = (not self._is_running) and (len(self._results) > 0)
        self._export_btn.configure(state="normal" if can_export else "disabled")

    def _clear_results(self, keep_total: int = 0) -> None:
        self._results.clear()
        self._filtered_indices.clear()
        for item_id in self._tree.get_children():
            self._tree.delete(item_id)
        self._total_rows = keep_total
        self._checked_count = 0
        self._success_count = 0
        self._error_count = 0
        self._progress_bar.set(0)
        self._copy_cid_btn.configure(state="disabled")
        self._update_kpis()

    def _row_matches_filter(self, row: dict[str, str]) -> bool:
        mode = self._filter_var.get()
        if mode == "พบสิทธิ" and (not row.get("_resolved_cid") or row.get("_error")):
            return False
        if mode == "status 009" and str(row.get("status") or "").strip() != TARGET_STATUS:
            return False
        if mode == "มีข้อผิดพลาด" and not row.get("_error"):
            return False

        keyword = self._search_var.get().strip().lower()
        if keyword:
            haystack = " ".join(
                str(row.get(k, "") or "")
                for k in (
                    "_orig_hoscode",
                    "_orig_pid",
                    "_resolved_cid",
                    "_cid_source",
                    "_orig_name",
                    "_orig_lname",
                    "_hos_hn",
                    "_hos_pname",
                    "_hos_fname",
                    "_hos_lname",
                    "_hos_full_name",
                    "_hos_addressid",
                    "_hos_house_regist_type_id",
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
        values = [display_no] + [row.get(col_id, "") for col_id, *_ in HDC_TABLE_COLUMNS[1:]]

        status_val = str(row.get("status") or "").strip()
        if status_val == TARGET_STATUS:
            tag = "status_009"
        elif row.get("_error") or not row.get("_resolved_cid"):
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
        has_cid = bool(row and row.get("_resolved_cid"))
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
        cid = row.get("_resolved_cid") or ""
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

        cid = row.get("_resolved_cid") or ""
        hn = row.get("_hos_hn") or ""
        pid = row.get("_orig_pid") or ""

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
        if pid:
            self._context_menu.add_command(
                label=f"คัดลอก PID  ({pid})",
                command=lambda v=pid: self._copy_text_to_clipboard(v, "PID"),
            )
        self._context_menu.add_separator()
        self._context_menu.add_command(
            label="ดูรายละเอียดแถวนี้",
            command=lambda r=row: self._open_detail(r),
        )

        try:
            self._context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._context_menu.grab_release()

    def _open_detail(self, row: dict[str, str]) -> None:
        headers = self._excel_data.headers if self._excel_data else []
        HDCRowDetailDialog(self, headers, row)

    def _on_row_double_click(self, _event: tk.Event) -> None:
        row = self._get_selected_row()
        if row:
            self._open_detail(row)

    def _start_check(self) -> None:
        if not self._excel_data or not self._excel_data.rows:
            messagebox.showwarning("ยังไม่ได้เลือกไฟล์", "กรุณาแนบไฟล์ Excel ก่อนเริ่มตรวจสอบ", parent=self.winfo_toplevel())
            return

        cfg = self._get_config()
        parent_win = self.winfo_toplevel()

        if not cfg.is_db_configured():
            if messagebox.askyesno(
                "ยังไม่ได้ตั้งค่าฐานข้อมูล",
                "กรุณาตั้งค่าการเชื่อมต่อ MySQL (HOSxP) เพื่อค้นหา CID จากตาราง person\nต้องการเปิดหน้าตั้งค่าตอนนี้หรือไม่?",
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

        if not cfg.is_hospcode_configured():
            if messagebox.askyesno(
                "ยังไม่ได้ตั้งค่ารหัสสถานพยาบาล",
                "กรุณาตั้งค่ารหัสสถานพยาบาล (5 หลัก เช่น 11295 หรือ 9 หลัก) ในหน้าตั้งค่าระบบก่อน\n"
                "เพื่อให้ระบบแยกการค้นหา person_id กับการค้นหาจากชื่อ-วันเกิดได้ถูกต้อง\n\nต้องการเปิดหน้าตั้งค่าตอนนี้หรือไม่?",
                parent=parent_win,
            ):
                self._open_settings()
            return

        self._clear_results(keep_total=len(self._excel_data.rows))
        self._cancel_event.clear()
        self._set_running_state(True)
        self._status_lbl.configure(
            text=f"กำลังเชื่อมต่อ HOSxP และ NHSO Web Service เพื่อตรวจสอบ {len(self._excel_data.rows):,} รายการ...",
            text_color="#0284C7",
        )

        while not self._msg_queue.empty():
            try:
                self._msg_queue.get_nowait()
            except queue.Empty:
                break

        cfg_snapshot = AppConfig(**cfg.__dict__)
        excel_snapshot = self._excel_data

        worker = threading.Thread(
            target=self._run_worker,
            args=(excel_snapshot, cfg_snapshot),
            daemon=True,
        )
        worker.start()
        self.after(60, self._poll_queue)

    def _stop_check(self) -> None:
        if self._is_running:
            self._cancel_event.set()
            self._stop_btn.configure(state="disabled")
            self._status_lbl.configure(text="กำลังหยุดการตรวจสอบข้อมูล...", text_color="#DC2626")

    def _run_worker(self, excel_data: HDCExcelData, cfg: AppConfig) -> None:
        try:
            def on_item(idx: int, total: int, merged_row: dict[str, str]) -> None:
                self._msg_queue.put(("item", (idx, total, merged_row)))

            def on_status(msg: str) -> None:
                self._msg_queue.put(("status", msg))

            process_hdc_exchange_batch(
                excel_data=excel_data,
                cfg=cfg,
                cancel_event=self._cancel_event,
                on_item_checked=on_item,
                on_status=on_status,
            )
            self._msg_queue.put(("done", self._cancel_event.is_set()))
        except Exception as exc:
            self._msg_queue.put(("fatal_error", str(exc)))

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

            if event_type == "status":
                self._status_lbl.configure(text=str(payload), text_color="#0284C7")

            elif event_type == "item":
                idx, total, row = payload  # type: ignore[misc]
                row_index = len(self._results)
                self._results.append(row)
                self._checked_count = idx

                if row.get("_resolved_cid") and not row.get("_error"):
                    self._success_count += 1
                else:
                    self._error_count += 1

                if self._row_matches_filter(row):
                    self._insert_tree_row(row_index, row)

                if total > 0:
                    self._progress_bar.set(idx / total)

                cid_txt = row.get("_resolved_cid") or "ไม่พบ CID"
                st_txt = row.get("status") or "-"
                src_txt = row.get("_cid_source") or ""
                self._status_lbl.configure(
                    text=f"กำลังตรวจสอบ {idx:,} / {total:,}  (CID: {cid_txt} [{src_txt}] | status: {st_txt})",
                    text_color="#0F766E",
                )
                self._update_kpis()

            elif event_type == "fatal_error":
                finished = True
                self._set_running_state(False)
                err_msg = str(payload)
                self._status_lbl.configure(text=f"เกิดข้อผิดพลาด: {err_msg}", text_color="#DC2626")
                messagebox.showerror("เกิดข้อผิดพลาดในการตรวจสอบข้อมูล", err_msg, parent=self.winfo_toplevel())
                break

            elif event_type == "done":
                finished = True
                was_cancelled = bool(payload)
                self._set_running_state(False)
                if was_cancelled:
                    self._status_lbl.configure(
                        text=(
                            f"หยุดตรวจสอบแล้ว — ประมวลผลไป {self._checked_count:,}/{self._total_rows:,} รายการ "
                            f"(สำเร็จ {self._success_count:,} • ไม่พบ/ผิดพลาด {self._error_count:,})"
                        ),
                        text_color="#B45309",
                    )
                else:
                    self._progress_bar.set(1.0)
                    self._status_lbl.configure(
                        text=(
                            f"✔ ตรวจสอบเสร็จสมบูรณ์ทั้งหมด {self._checked_count:,} รายการ "
                            f"— สำเร็จ {self._success_count:,} รายการ • ไม่พบ CID/ผิดพลาด {self._error_count:,} รายการ"
                        ),
                        text_color="#059669",
                    )
                break

        if not finished and (self._is_running or not self._msg_queue.empty()):
            self.after(60, self._poll_queue)

    def _export_excel(self) -> None:
        if not self._excel_data or not self._results:
            return

        parent_win = self.winfo_toplevel()
        default_name = build_checked_excel_filename(self._excel_data.file_path)
        initial_dir = str(self._excel_data.file_path.parent)

        file_path = filedialog.asksaveasfilename(
            parent=parent_win,
            title="บันทึกไฟล์ Excel ที่ตรวจสอบแล้ว",
            initialdir=initial_dir,
            initialfile=default_name,
            defaultextension=".xlsx",
            filetypes=[("Excel Workbook (*.xlsx)", "*.xlsx")],
        )
        if not file_path:
            return

        try:
            count = export_hdc_checked_to_excel(
                original_headers=self._excel_data.headers,
                checked_rows=self._results,
                output_path=file_path,
            )
        except Exception as exc:
            messagebox.showerror("ส่งออกไฟล์ Excel ไม่สำเร็จ", str(exc), parent=parent_win)
            return

        open_now = messagebox.askyesno(
            "ส่งออกไฟล์ Excel สำเร็จ",
            f"บันทึกข้อมูลทั้งหมดจำนวน {count:,} รายการ (ต่อท้ายข้อมูลผู้ป่วย/ที่อยู่ + สิทธิ สปสช. + house_regist_type_id) เรียบร้อยแล้ว\n"
            f"ไฟล์: {file_path}\n\nต้องการเปิดไฟล์ Excel นี้ทันทีหรือไม่?",
            parent=parent_win,
        )
        if open_now:
            try:
                os.startfile(file_path)  # type: ignore[attr-defined]
            except Exception:
                pass
