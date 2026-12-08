"""
วิดเจ็ตปฏิทินภาษาไทย พ.ศ. (Thai Buddhist Era Date Picker) สำหรับ CustomTkinter
- แสดงวันที่เป็นภาษาไทย เช่น "04 ธันวาคม 2569"
- เลือกเดือนภาษาไทยและปี พ.ศ. จากหน้าต่างปฏิทินได้สะดวก
- คืนค่าเป็น datetime.date และข้อความ YYYY-MM-DD (ค.ศ.) สำหรับใช้กับฐานข้อมูล HOSxP
"""

from __future__ import annotations

import calendar
from datetime import date
from typing import Callable

import customtkinter as ctk

THAI_MONTHS = (
    "มกราคม",
    "กุมภาพันธ์",
    "มีนาคม",
    "เมษายน",
    "พฤษภาคม",
    "มิถุนายน",
    "กรกฎาคม",
    "สิงหาคม",
    "กันยายน",
    "ตุลาคม",
    "พฤศจิกายน",
    "ธันวาคม",
)

THAI_WEEKDAYS = ("อา", "จ", "อ", "พ", "พฤ", "ศ", "ส")

FONT_FAMILY = "Leelawadee UI"


def format_thai_date(d: date) -> str:
    """แปลง datetime.date เป็นรูปแบบ วัน เดือน ปี(พ.ศ.) ภาษาไทย"""
    be_year = d.year + 543
    return f"{d.day:02d} {THAI_MONTHS[d.month - 1]} {be_year}"


class ThaiCalendarPopup(ctk.CTkToplevel):
    """หน้าต่างปฏิทินภาษาไทย พ.ศ. แบบป๊อปอัพ"""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        initial_date: date,
        on_select: Callable[[date], None],
        anchor_widget: ctk.CTkBaseClass | None = None,
    ) -> None:
        super().__init__(master)
        self.title("เลือกวันที่ (พ.ศ.)")
        self.resizable(False, False)
        self.configure(fg_color="#FFFFFF")

        self._selected = initial_date
        self._view_year = initial_date.year
        self._view_month = initial_date.month
        self._on_select = on_select

        self.transient(master.winfo_toplevel())

        self._build_ui()
        self._render_days()
        self._position_near(anchor_widget)

        self.bind("<Escape>", lambda _e: self.destroy())
        self.after(20, self._focus_popup)

    def _focus_popup(self) -> None:
        try:
            self.lift()
            self.grab_set()
            self.focus_force()
        except Exception:
            pass

    def _position_near(self, anchor: ctk.CTkBaseClass | None) -> None:
        self.update_idletasks()
        popup_w = 340
        popup_h = 370

        if anchor is not None:
            x = anchor.winfo_rootx()
            y = anchor.winfo_rooty() + anchor.winfo_height() + 6
        else:
            x = self.winfo_screenwidth() // 2 - popup_w // 2
            y = self.winfo_screenheight() // 2 - popup_h // 2

        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        if x + popup_w > screen_w - 12:
            x = max(12, screen_w - popup_w - 12)
        if y + popup_h > screen_h - 48:
            if anchor is not None:
                y = max(12, anchor.winfo_rooty() - popup_h - 6)
            else:
                y = max(12, screen_h - popup_h - 48)

        self.geometry(f"{popup_w}x{popup_h}+{x}+{y}")

    def _build_ui(self) -> None:
        # แถบควบคุมเดือน / ปี พ.ศ.
        header = ctk.CTkFrame(self, fg_color="#0F766E", corner_radius=0)
        header.pack(fill="x")

        nav_row = ctk.CTkFrame(header, fg_color="transparent")
        nav_row.pack(fill="x", padx=10, pady=10)

        ctk.CTkButton(
            nav_row,
            text="◀",
            width=32,
            height=30,
            corner_radius=6,
            fg_color="#115E59",
            hover_color="#134E4A",
            text_color="#FFFFFF",
            font=(FONT_FAMILY, 12, "bold"),
            command=self._prev_month,
        ).pack(side="left")

        current_be = date.today().year + 543
        be_years = [str(y) for y in range(current_be - 15, current_be + 6)]

        self._month_var = ctk.StringVar(value=THAI_MONTHS[self._view_month - 1])
        self._month_menu = ctk.CTkOptionMenu(
            nav_row,
            values=list(THAI_MONTHS),
            variable=self._month_var,
            width=126,
            height=30,
            fg_color="#FFFFFF",
            button_color="#CCFBF1",
            button_hover_color="#99F6E4",
            text_color="#0F172A",
            dropdown_fg_color="#FFFFFF",
            dropdown_text_color="#0F172A",
            dropdown_hover_color="#CCFBF1",
            font=(FONT_FAMILY, 12, "bold"),
            dropdown_font=(FONT_FAMILY, 12),
            command=self._on_month_change,
        )
        self._month_menu.pack(side="left", padx=(8, 4))

        self._year_var = ctk.StringVar(value=str(self._view_year + 543))
        self._year_menu = ctk.CTkOptionMenu(
            nav_row,
            values=be_years,
            variable=self._year_var,
            width=82,
            height=30,
            fg_color="#FFFFFF",
            button_color="#CCFBF1",
            button_hover_color="#99F6E4",
            text_color="#0F172A",
            dropdown_fg_color="#FFFFFF",
            dropdown_text_color="#0F172A",
            dropdown_hover_color="#CCFBF1",
            font=(FONT_FAMILY, 12, "bold"),
            dropdown_font=(FONT_FAMILY, 12),
            command=self._on_year_change,
        )
        self._year_menu.pack(side="left", padx=(4, 8))

        ctk.CTkButton(
            nav_row,
            text="▶",
            width=32,
            height=30,
            corner_radius=6,
            fg_color="#115E59",
            hover_color="#134E4A",
            text_color="#FFFFFF",
            font=(FONT_FAMILY, 12, "bold"),
            command=self._next_month,
        ).pack(side="right")

        # ส่วนหัววันในสัปดาห์
        days_container = ctk.CTkFrame(self, fg_color="#FFFFFF")
        days_container.pack(fill="both", expand=True, padx=12, pady=(10, 6))

        weekday_row = ctk.CTkFrame(days_container, fg_color="transparent")
        weekday_row.pack(fill="x", pady=(0, 6))
        for idx, wd in enumerate(THAI_WEEKDAYS):
            color = "#DC2626" if idx == 0 else ("#2563EB" if idx == 6 else "#475569")
            lbl = ctk.CTkLabel(
                weekday_row,
                text=wd,
                width=42,
                font=(FONT_FAMILY, 12, "bold"),
                text_color=color,
            )
            lbl.grid(row=0, column=idx, padx=1)

        self._grid_frame = ctk.CTkFrame(days_container, fg_color="transparent")
        self._grid_frame.pack(fill="both", expand=True)

        # แถบด้านล่าง: ปุ่มวันนี้ และ ปิด
        footer = ctk.CTkFrame(self, fg_color="#F8FAFC", corner_radius=0, height=46)
        footer.pack(fill="x", side="bottom")

        ctk.CTkButton(
            footer,
            text="วันนี้",
            width=90,
            height=30,
            corner_radius=6,
            fg_color="#E6FFFA",
            hover_color="#CCFBF1",
            border_width=1,
            border_color="#0F766E",
            text_color="#0F766E",
            font=(FONT_FAMILY, 12, "bold"),
            command=self._select_today,
        ).pack(side="left", padx=12, pady=8)

        ctk.CTkButton(
            footer,
            text="ปิด",
            width=74,
            height=30,
            corner_radius=6,
            fg_color="#E2E8F0",
            hover_color="#CBD5E1",
            text_color="#334155",
            font=(FONT_FAMILY, 12),
            command=self.destroy,
        ).pack(side="right", padx=12, pady=8)

    def _render_days(self) -> None:
        for child in self._grid_frame.winfo_children():
            child.destroy()

        self._month_var.set(THAI_MONTHS[self._view_month - 1])
        self._year_var.set(str(self._view_year + 543))

        cal = calendar.Calendar(firstweekday=6)  # เริ่มวันอาทิตย์
        weeks = cal.monthdatescalendar(self._view_year, self._view_month)
        today = date.today()

        for r_idx, week in enumerate(weeks):
            for c_idx, day_obj in enumerate(week):
                in_current_month = day_obj.month == self._view_month
                is_selected = day_obj == self._selected
                is_today = day_obj == today

                if is_selected:
                    fg = "#0F766E"
                    hover = "#115E59"
                    txt = "#FFFFFF"
                    border_w = 0
                    border_c = "#0F766E"
                elif is_today:
                    fg = "#F0FDFA"
                    hover = "#CCFBF1"
                    txt = "#0F766E"
                    border_w = 1
                    border_c = "#14B8A6"
                elif in_current_month:
                    fg = "#FFFFFF"
                    hover = "#F1F5F9"
                    txt = "#DC2626" if c_idx == 0 else ("#2563EB" if c_idx == 6 else "#1E293B")
                    border_w = 0
                    border_c = "#FFFFFF"
                else:
                    fg = "#FFFFFF"
                    hover = "#F8FAFC"
                    txt = "#CBD5E1"
                    border_w = 0
                    border_c = "#FFFFFF"

                btn = ctk.CTkButton(
                    self._grid_frame,
                    text=str(day_obj.day),
                    width=40,
                    height=34,
                    corner_radius=8,
                    fg_color=fg,
                    hover_color=hover,
                    text_color=txt,
                    border_width=border_w,
                    border_color=border_c,
                    font=(FONT_FAMILY, 12, "bold" if (is_selected or is_today) else "normal"),
                    command=lambda d=day_obj: self._pick_date(d),
                )
                btn.grid(row=r_idx, column=c_idx, padx=2, pady=2)

    def _on_month_change(self, month_name: str) -> None:
        if month_name in THAI_MONTHS:
            self._view_month = THAI_MONTHS.index(month_name) + 1
            self._render_days()

    def _on_year_change(self, be_year_str: str) -> None:
        try:
            self._view_year = int(be_year_str) - 543
            self._render_days()
        except ValueError:
            pass

    def _prev_month(self) -> None:
        if self._view_month == 1:
            self._view_month = 12
            self._view_year -= 1
        else:
            self._view_month -= 1
        self._render_days()

    def _next_month(self) -> None:
        if self._view_month == 12:
            self._view_month = 1
            self._view_year += 1
        else:
            self._view_month += 1
        self._render_days()

    def _select_today(self) -> None:
        self._pick_date(date.today())

    def _pick_date(self, picked: date) -> None:
        self._selected = picked
        self._on_select(picked)
        self.destroy()


class ThaiDatePicker(ctk.CTkFrame):
    """ช่องเลือกวันที่แบบปฏิทินภาษาไทย (วัน เดือน ปี พ.ศ.)"""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        initial_date: date | None = None,
        on_change: Callable[[date], None] | None = None,
        width: int = 210,
        **kwargs,
    ) -> None:
        super().__init__(
            master,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#CBD5E1",
            corner_radius=8,
            **kwargs,
        )
        self._date = initial_date or date.today()
        self._on_change = on_change
        self._popup: ThaiCalendarPopup | None = None

        self._display_btn = ctk.CTkButton(
            self,
            text=format_thai_date(self._date),
            width=width - 42,
            height=34,
            corner_radius=6,
            anchor="w",
            fg_color="transparent",
            hover_color="#F8FAFC",
            text_color="#0F172A",
            font=(FONT_FAMILY, 13),
            command=self._open_calendar,
        )
        self._display_btn.pack(side="left", padx=(4, 0), pady=2)

        self._icon_btn = ctk.CTkButton(
            self,
            text="📅",
            width=36,
            height=34,
            corner_radius=6,
            fg_color="#F0FDFA",
            hover_color="#CCFBF1",
            text_color="#0F766E",
            font=(FONT_FAMILY, 14),
            command=self._open_calendar,
        )
        self._icon_btn.pack(side="right", padx=(0, 3), pady=2)

    def _open_calendar(self) -> None:
        if self._popup is not None and self._popup.winfo_exists():
            self._popup.focus_force()
            return
        self._popup = ThaiCalendarPopup(
            self,
            initial_date=self._date,
            on_select=self._handle_select,
            anchor_widget=self,
        )

    def _handle_select(self, picked: date) -> None:
        self.set_date(picked)
        if self._on_change is not None:
            self._on_change(picked)

    def set_date(self, d: date) -> None:
        self._date = d
        self._display_btn.configure(text=format_thai_date(d))

    def get_date(self) -> date:
        return self._date

    def get_iso_date(self) -> str:
        """คืนค่าวันที่รูปแบบ YYYY-MM-DD (ค.ศ.) สำหรับ query ฐานข้อมูล"""
        return self._date.strftime("%Y-%m-%d")

    def set_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        self._display_btn.configure(state=state)
        self._icon_btn.configure(state=state)
