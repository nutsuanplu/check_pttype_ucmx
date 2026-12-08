"""
โมดูลส่งออกผลลัพธ์เป็นไฟล์ Excel (.xlsx)
- กรองเฉพาะเคสที่ status == '009' เท่านั้น
- คอลัมน์เรียงตามคำสั่ง query HOSxP ต่อด้วยค่าที่คืนจาก NHSO API
- จัดรูปแบบเซลล์เป็นข้อความสำหรับรหัสและเลขบัตรประชาชนเพื่อป้องกันศูนย์นำหน้าหายหรือกลายเป็นเลขยกกำลัง
"""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

EXCEL_COLUMNS: tuple[str, ...] = (
    "cid",
    "hn",
    "vn",
    "vstdate",
    "pttype",
    "pttypename",
    "hmain",
    "hmain_name",
    "hmain_op",
    "hmain_op_name",
    "hsub",
    "hsub_name",
    "maininscl",
    "maininscl_name",
    "subinscl",
    "subinscl_name",
    "status",
    "status_desc",
)

TEXT_FORMAT_COLUMNS = {
    "cid",
    "hn",
    "vn",
    "vstdate",
    "clinic",
    "regdate",
    "lastvisit",
    "pttype",
    "hmain",
    "hmain_op",
    "hsub",
    "maininscl",
    "subinscl",
    "status",
}

TARGET_STATUS = "009"
DEATH_NCDS_TARGET_STATUS = "003"

DEATH_NCDS_EXCEL_COLUMNS: tuple[str, ...] = (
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
    "hmain",
    "hmain_name",
    "hmain_op",
    "hmain_op_name",
    "hsub",
    "hsub_name",
    "maininscl",
    "maininscl_name",
    "subinscl",
    "subinscl_name",
    "status",
    "status_desc",
)


def filter_status_009(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """กรองเฉพาะรายการที่มีค่า status เท่ากับ '009'"""
    return [r for r in rows if str(r.get("status") or "").strip() == TARGET_STATUS]


def filter_status_003(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """กรองเฉพาะรายการที่มีค่า status เท่ากับ '003' (ตาย หรือจำหน่าย)"""
    return [r for r in rows if str(r.get("status") or "").strip() == DEATH_NCDS_TARGET_STATUS]


def _export_rows_to_excel(
    filtered: list[dict[str, str]],
    columns: tuple[str, ...],
    sheet_title: str,
    output_path: str | Path,
    status_fill_hex: str = "FEF3C7",
    status_font_hex: str = "92400E",
) -> int:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title

    header_fill = PatternFill(start_color="0F766E", end_color="0F766E", fill_type="solid")
    header_font = Font(name="Tahoma", size=11, bold=True, color="FFFFFF")
    data_font = Font(name="Tahoma", size=10, color="1E293B")
    zebra_fill = PatternFill(start_color="F0FDFA", end_color="F0FDFA", fill_type="solid")
    status_fill = PatternFill(start_color=status_fill_hex, end_color=status_fill_hex, fill_type="solid")
    status_font = Font(name="Tahoma", size=10, bold=True, color=status_font_hex)

    thin_side = Side(border_style="thin", color="CBD5E1")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    for col_idx, col_name in enumerate(columns, start=1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = cell_border
    ws.row_dimensions[1].height = 26

    max_lengths = [len(col) + 4 for col in columns]

    for row_offset, item in enumerate(filtered, start=2):
        is_zebra = row_offset % 2 == 1
        for col_idx, col_name in enumerate(columns, start=1):
            value = str(item.get(col_name) or "").strip()
            cell = ws.cell(row=row_offset, column=col_idx, value=value)
            cell.border = cell_border

            if col_name in TEXT_FORMAT_COLUMNS:
                cell.number_format = "@"

            if col_name == "status":
                cell.fill = status_fill
                cell.font = status_font
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.font = data_font
                if is_zebra:
                    cell.fill = zebra_fill
                if col_name in TEXT_FORMAT_COLUMNS:
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                else:
                    cell.alignment = Alignment(horizontal="left", vertical="center")

            display_len = len(value) + sum(1 for ch in value if ord(ch) > 127) // 3
            if display_len + 4 > max_lengths[col_idx - 1]:
                max_lengths[col_idx - 1] = min(display_len + 4, 48)

        ws.row_dimensions[row_offset].height = 21

    for col_idx, width in enumerate(max_lengths, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = max(width, 12)

    ws.freeze_panes = "A2"
    last_col_letter = get_column_letter(len(columns))
    last_row = max(len(filtered) + 1, 1)
    ws.auto_filter.ref = f"A1:{last_col_letter}{last_row}"

    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return len(filtered)


def export_status_009_to_excel(rows: list[dict[str, str]], output_path: str | Path) -> int:
    """
    ส่งออกเฉพาะรายการที่ status == '009' เป็นไฟล์ Excel (.xlsx)
    คืนค่าจำนวนรายการที่ส่งออก
    """
    return _export_rows_to_excel(
        filtered=filter_status_009(rows),
        columns=EXCEL_COLUMNS,
        sheet_title="สิทธิ_status_009",
        output_path=output_path,
        status_fill_hex="FEF3C7",
        status_font_hex="92400E",
    )


def export_death_ncds_status_003_to_excel(rows: list[dict[str, str]], output_path: str | Path) -> int:
    """
    ส่งออกเฉพาะรายการที่ status == '003' (ตาย หรือจำหน่าย) สำหรับเมนู Check Death NCDs
    คืนค่าจำนวนรายการที่ส่งออก
    """
    return _export_rows_to_excel(
        filtered=filter_status_003(rows),
        columns=DEATH_NCDS_EXCEL_COLUMNS,
        sheet_title="Check_Death_NCDs_003",
        output_path=output_path,
        status_fill_hex="FEE2E2",
        status_font_hex="991B1B",
    )
