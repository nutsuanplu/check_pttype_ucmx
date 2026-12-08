"""
หน้าต่างตั้งค่าระบบ (Settings Dialog)
- ตั้งค่าการเชื่อมต่อฐานข้อมูล MySQL (HOSxP) พร้อมปุ่มทดสอบการเชื่อมต่อ
- ตั้งค่า Token สปสช. (user_person_id, smctoken, WSDL URL)
- รองรับทั้งการดึง Token อัตโนมัติจากตาราง nhso_token ใน HOSxP และการวางค่าด้วยตนเอง
- บันทึกไฟล์ตั้งค่าแบบเข้ารหัสปลอดภัย (config.enc)
"""

from __future__ import annotations

import threading
from tkinter import messagebox
from typing import Callable

import customtkinter as ctk

from config_manager import (
    DEFAULT_WSDL_URL,
    AppConfig,
    get_encryption_method_label,
    save_config,
)
from db_service import fetch_latest_nhso_token, test_connection

FONT_FAMILY = "Leelawadee UI"


class SettingsDialog(ctk.CTkToplevel):
    """หน้าต่างตั้งค่าฐานข้อมูล MySQL และ NHSO Token"""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        current_config: AppConfig,
        on_saved: Callable[[AppConfig], None],
    ) -> None:
        super().__init__(master)
        self.title("ตั้งค่าระบบ — ฐานข้อมูล HOSxP และ NHSO Token")
        self.geometry("680x670")
        self.minsize(640, 620)
        self.resizable(False, True)
        self.configure(fg_color="#F1F5F9")

        self._config = current_config
        self._on_saved = on_saved
        self._show_db_pw = False
        self._show_token = True

        self.transient(master.winfo_toplevel())
        self._build_ui()
        self._load_values()
        self._center_on_parent(master)

        self.after(20, self._focus_modal)

    def _focus_modal(self) -> None:
        try:
            self.lift()
            self.grab_set()
            self.focus_force()
        except Exception:
            pass

    def _center_on_parent(self, parent: ctk.CTkBaseClass) -> None:
        self.update_idletasks()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()
        w = 680
        h = 670
        x = max(20, px + (pw - w) // 2)
        y = max(20, py + (ph - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _build_ui(self) -> None:
        # ส่วนหัว
        header = ctk.CTkFrame(self, fg_color="#0F766E", corner_radius=0)
        header.pack(fill="x")

        ctk.CTkLabel(
            header,
            text="⚙  ตั้งค่าการเชื่อมต่อฐานข้อมูล HOSxP และ สปสช.",
            font=(FONT_FAMILY, 16, "bold"),
            text_color="#FFFFFF",
        ).pack(anchor="w", padx=20, pady=(14, 2))

        ctk.CTkLabel(
            header,
            text=f"🔒 ข้อมูลทั้งหมดจะถูกเข้ารหัสปลอดภัยก่อนบันทึก ({get_encryption_method_label()})",
            font=(FONT_FAMILY, 11),
            text_color="#CCFBF1",
        ).pack(anchor="w", padx=20, pady=(0, 12))

        # พื้นที่เนื้อหาแบบเลื่อนได้
        body = ctk.CTkScrollableFrame(self, fg_color="#F1F5F9")
        body.pack(fill="both", expand=True, padx=16, pady=12)

        # ---- การ์ดที่ 1: ฐานข้อมูล MySQL (HOSxP) ----
        db_card = ctk.CTkFrame(
            body,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color="#E2E8F0",
        )
        db_card.pack(fill="x", pady=(0, 14))

        ctk.CTkLabel(
            db_card,
            text="1. การตั้งค่าฐานข้อมูล MySQL (HOSxP)",
            font=(FONT_FAMILY, 14, "bold"),
            text_color="#0F766E",
        ).pack(anchor="w", padx=18, pady=(14, 8))

        db_grid = ctk.CTkFrame(db_card, fg_color="transparent")
        db_grid.pack(fill="x", padx=18, pady=(0, 8))
        db_grid.grid_columnconfigure(0, weight=3)
        db_grid.grid_columnconfigure(1, weight=1)

        # แถว Host + Port
        ctk.CTkLabel(db_grid, text="Host / IP Server", font=(FONT_FAMILY, 12, "bold"), text_color="#334155").grid(
            row=0, column=0, sticky="w", pady=(0, 3)
        )
        ctk.CTkLabel(db_grid, text="Port", font=(FONT_FAMILY, 12, "bold"), text_color="#334155").grid(
            row=0, column=1, sticky="w", padx=(12, 0), pady=(0, 3)
        )

        self._host_entry = ctk.CTkEntry(
            db_grid,
            placeholder_text="เช่น 127.0.0.1 หรือ 192.168.1.10",
            height=36,
            font=(FONT_FAMILY, 13),
        )
        self._host_entry.grid(row=1, column=0, sticky="ew", pady=(0, 10))

        self._port_entry = ctk.CTkEntry(
            db_grid,
            placeholder_text="3306",
            height=36,
            font=(FONT_FAMILY, 13),
        )
        self._port_entry.grid(row=1, column=1, sticky="ew", padx=(12, 0), pady=(0, 10))

        # แถว Username + Password
        ctk.CTkLabel(db_grid, text="Username", font=(FONT_FAMILY, 12, "bold"), text_color="#334155").grid(
            row=2, column=0, sticky="w", pady=(0, 3)
        )
        ctk.CTkLabel(db_grid, text="Password", font=(FONT_FAMILY, 12, "bold"), text_color="#334155").grid(
            row=2, column=1, sticky="w", padx=(12, 0), pady=(0, 3)
        )

        self._user_entry = ctk.CTkEntry(
            db_grid,
            placeholder_text="เช่น sa หรือ hosxp_read",
            height=36,
            font=(FONT_FAMILY, 13),
        )
        self._user_entry.grid(row=3, column=0, sticky="ew", pady=(0, 10))

        pw_frame = ctk.CTkFrame(db_grid, fg_color="transparent")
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
            width=54,
            height=36,
            fg_color="#E2E8F0",
            hover_color="#CBD5E1",
            text_color="#334155",
            font=(FONT_FAMILY, 11),
            command=self._toggle_db_password,
        )
        self._toggle_pw_btn.grid(row=0, column=1, padx=(6, 0))

        # แถว Database + Charset
        ctk.CTkLabel(db_grid, text="ชื่อฐานข้อมูล (Database Name)", font=(FONT_FAMILY, 12, "bold"), text_color="#334155").grid(
            row=4, column=0, sticky="w", pady=(0, 3)
        )
        ctk.CTkLabel(db_grid, text="Charset", font=(FONT_FAMILY, 12, "bold"), text_color="#334155").grid(
            row=4, column=1, sticky="w", padx=(12, 0), pady=(0, 3)
        )

        self._dbname_entry = ctk.CTkEntry(
            db_grid,
            placeholder_text="เช่น hos",
            height=36,
            font=(FONT_FAMILY, 13),
        )
        self._dbname_entry.grid(row=5, column=0, sticky="ew", pady=(0, 8))

        self._charset_var = ctk.StringVar(value="utf8mb4")
        self._charset_menu = ctk.CTkOptionMenu(
            db_grid,
            values=["utf8mb4", "utf8", "tis620"],
            variable=self._charset_var,
            height=36,
            fg_color="#F8FAFC",
            button_color="#CBD5E1",
            button_hover_color="#94A3B8",
            text_color="#0F172A",
            font=(FONT_FAMILY, 12),
        )
        self._charset_menu.grid(row=5, column=1, sticky="ew", padx=(12, 0), pady=(0, 8))

        # แถวทดสอบการเชื่อมต่อ
        test_row = ctk.CTkFrame(db_card, fg_color="transparent")
        test_row.pack(fill="x", padx=18, pady=(4, 14))

        self._test_btn = ctk.CTkButton(
            test_row,
            text="🔌 ทดสอบการเชื่อมต่อ MySQL",
            height=34,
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
            wraplength=390,
            justify="left",
        )
        self._db_status_lbl.pack(side="left", padx=(12, 0))

        # ---- การ์ดที่ 2: NHSO Token ----
        nhso_card = ctk.CTkFrame(
            body,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color="#E2E8F0",
        )
        nhso_card.pack(fill="x", pady=(0, 6))

        nhso_header = ctk.CTkFrame(nhso_card, fg_color="transparent")
        nhso_header.pack(fill="x", padx=18, pady=(14, 6))

        ctk.CTkLabel(
            nhso_header,
            text="2. การตั้งค่า Token สปสช. (NHSO API)",
            font=(FONT_FAMILY, 14, "bold"),
            text_color="#0F766E",
        ).pack(side="left")

        self._pull_token_btn = ctk.CTkButton(
            nhso_header,
            text="⬇ ดึง Token อัตโนมัติจาก HOSxP",
            height=32,
            corner_radius=8,
            fg_color="#0F766E",
            hover_color="#115E59",
            text_color="#FFFFFF",
            font=(FONT_FAMILY, 12, "bold"),
            command=self._on_pull_token,
        )
        self._pull_token_btn.pack(side="right")

        ctk.CTkLabel(
            nhso_card,
            text="สามารถกดดึงจากตาราง nhso_token (is_invalid = 'N' ล่าสุด) หรือคัดลอกมาวางเองได้โดยตรง",
            font=(FONT_FAMILY, 11),
            text_color="#64748B",
        ).pack(anchor="w", padx=18, pady=(0, 8))

        nhso_grid = ctk.CTkFrame(nhso_card, fg_color="transparent")
        nhso_grid.pack(fill="x", padx=18, pady=(0, 8))
        nhso_grid.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            nhso_grid,
            text="เลขบัตรประชาชนผู้ใช้งาน (user_person_id)",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#334155",
        ).grid(row=0, column=0, sticky="w", pady=(0, 3))

        self._person_id_entry = ctk.CTkEntry(
            nhso_grid,
            placeholder_text="เลขบัตรประชาชน 13 หลักของเจ้าหน้าที่",
            height=36,
            font=(FONT_FAMILY, 13),
        )
        self._person_id_entry.grid(row=1, column=0, sticky="ew", pady=(0, 10))

        ctk.CTkLabel(
            nhso_grid,
            text="รหัส Token สปสช. (smctoken)",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#334155",
        ).grid(row=2, column=0, sticky="w", pady=(0, 3))

        token_row = ctk.CTkFrame(nhso_grid, fg_color="transparent")
        token_row.grid(row=3, column=0, sticky="ew", pady=(0, 10))
        token_row.grid_columnconfigure(0, weight=1)

        self._token_entry = ctk.CTkEntry(
            token_row,
            placeholder_text="วางค่า smctoken ที่นี่ (สามารถวางค่าได้โดยตรง)",
            height=36,
            font=(FONT_FAMILY, 13),
        )
        self._token_entry.grid(row=0, column=0, sticky="ew")

        self._toggle_tok_btn = ctk.CTkButton(
            token_row,
            text="ซ่อน",
            width=54,
            height=36,
            fg_color="#E2E8F0",
            hover_color="#CBD5E1",
            text_color="#334155",
            font=(FONT_FAMILY, 11),
            command=self._toggle_token_visibility,
        )
        self._toggle_tok_btn.grid(row=0, column=1, padx=(6, 0))

        ctk.CTkLabel(
            nhso_grid,
            text="WSDL Endpoint URL",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#334155",
        ).grid(row=4, column=0, sticky="w", pady=(0, 3))

        self._wsdl_entry = ctk.CTkEntry(
            nhso_grid,
            placeholder_text=DEFAULT_WSDL_URL,
            height=36,
            font=(FONT_FAMILY, 12),
        )
        self._wsdl_entry.grid(row=5, column=0, sticky="ew", pady=(0, 6))

        self._token_status_lbl = ctk.CTkLabel(
            nhso_card,
            text="",
            font=(FONT_FAMILY, 12),
            text_color="#475569",
            wraplength=580,
            justify="left",
        )
        self._token_status_lbl.pack(anchor="w", padx=18, pady=(0, 12))

        # ---- การ์ดที่ 3: รหัสสถานพยาบาล (5 หลัก และ 9 หลัก) ----
        hosp_card = ctk.CTkFrame(
            body,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color="#E2E8F0",
        )
        hosp_card.pack(fill="x", pady=(14, 6))

        ctk.CTkLabel(
            hosp_card,
            text="3. การตั้งค่ารหัสสถานพยาบาล (สำหรับตรวจสอบ HDC Data Exchange)",
            font=(FONT_FAMILY, 14, "bold"),
            text_color="#0F766E",
        ).pack(anchor="w", padx=18, pady=(14, 4))

        ctk.CTkLabel(
            hosp_card,
            text="รองรับทั้งรหัส 5 หลัก (ปัจจุบัน) และรหัส 9 หลัก ระบบจะเทียบกับคอลัมน์ hoscode ในไฟล์ Excel อัตโนมัติ",
            font=(FONT_FAMILY, 11),
            text_color="#64748B",
        ).pack(anchor="w", padx=18, pady=(0, 10))

        hosp_grid = ctk.CTkFrame(hosp_card, fg_color="transparent")
        hosp_grid.pack(fill="x", padx=18, pady=(0, 14))
        hosp_grid.grid_columnconfigure(0, weight=1)
        hosp_grid.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            hosp_grid,
            text="รหัสสถานพยาบาล 5 หลัก (ใช้ในปัจจุบัน)",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#334155",
        ).grid(row=0, column=0, sticky="w", pady=(0, 3))

        ctk.CTkLabel(
            hosp_grid,
            text="รหัสสถานพยาบาล 9 หลัก (รองรับอนาคต / ถ้ามี)",
            font=(FONT_FAMILY, 12, "bold"),
            text_color="#334155",
        ).grid(row=0, column=1, sticky="w", padx=(12, 0), pady=(0, 3))

        self._hosp5_entry = ctk.CTkEntry(
            hosp_grid,
            placeholder_text="เช่น 11295",
            height=36,
            font=(FONT_FAMILY, 13),
        )
        self._hosp5_entry.grid(row=1, column=0, sticky="ew")

        self._hosp9_entry = ctk.CTkEntry(
            hosp_grid,
            placeholder_text="เช่น 001129500 หรือ EA0011295",
            height=36,
            font=(FONT_FAMILY, 13),
        )
        self._hosp9_entry.grid(row=1, column=1, sticky="ew", padx=(12, 0))

        # แถบปุ่มด้านล่าง
        footer = ctk.CTkFrame(self, fg_color="#FFFFFF", corner_radius=0, border_width=1, border_color="#E2E8F0")
        footer.pack(fill="x", side="bottom")

        ctk.CTkButton(
            footer,
            text="ยกเลิก",
            width=100,
            height=38,
            corner_radius=8,
            fg_color="#E2E8F0",
            hover_color="#CBD5E1",
            text_color="#334155",
            font=(FONT_FAMILY, 13),
            command=self.destroy,
        ).pack(side="right", padx=(8, 18), pady=12)

        ctk.CTkButton(
            footer,
            text="💾 บันทึกการตั้งค่า (เข้ารหัสปลอดภัย)",
            width=240,
            height=38,
            corner_radius=8,
            fg_color="#0F766E",
            hover_color="#115E59",
            text_color="#FFFFFF",
            font=(FONT_FAMILY, 13, "bold"),
            command=self._on_save,
        ).pack(side="right", pady=12)

    def _load_values(self) -> None:
        self._host_entry.insert(0, self._config.db_host)
        self._port_entry.insert(0, str(self._config.db_port or 3306))
        self._user_entry.insert(0, self._config.db_user)
        self._pass_entry.insert(0, self._config.db_password)
        self._dbname_entry.insert(0, self._config.db_name)
        self._charset_var.set(self._config.db_charset or "utf8mb4")
        self._person_id_entry.insert(0, self._config.nhso_user_person_id)
        self._token_entry.insert(0, self._config.nhso_smctoken)
        self._wsdl_entry.insert(0, self._config.nhso_wsdl_url or DEFAULT_WSDL_URL)
        self._hosp5_entry.insert(0, self._config.hospcode_5)
        self._hosp9_entry.insert(0, self._config.hospcode_9)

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
        self._pull_token_btn.configure(state="normal", text="⬇ ดึง Token อัตโนมัติจาก HOSxP")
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

    def _on_save(self) -> None:
        try:
            cfg = self._collect_config()
            save_config(cfg)
        except Exception as exc:
            messagebox.showerror("บันทึกการตั้งค่าไม่สำเร็จ", str(exc), parent=self)
            return

        self._on_saved(cfg)
        messagebox.showinfo(
            "บันทึกสำเร็จ",
            "บันทึกการตั้งค่าแบบเข้ารหัสปลอดภัยเรียบร้อยแล้ว",
            parent=self,
        )
        self.destroy()
