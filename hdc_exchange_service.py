"""
โมดูลจัดการไฟล์ Excel สำหรับเมนู HDC DataExchage Check
- อ่านไฟล์ Excel จาก HDC Data Exchange โดยรักษาคอลัมน์เดิมทั้งหมด
- ค้นหา CID 13 หลักตามเงื่อนไข pid / hoscode / person
- ดึงข้อมูลผู้ป่วย ที่อยู่ (hn, pname, fname, lname, addrpart, moopart, full_name, addressid)
  และ house_regist_type_id จาก HOSxP ด้วย cid
- ตรวจสอบสิทธิผ่าน NHSO API (hmain ... status, status_desc)
- ส่งออกไฟล์ Excel ทุกแถว โดยอัปเดตคอลัมน์ cid เป็นเลข 13 หลักที่ค้นพบ
  และต่อท้ายคอลัมน์ทั้งหมดตามลำดับที่กำหนด
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from config_manager import AppConfig
from db_service import (
    HOSXP_PATIENT_PROFILE_FIELDS,
    PersonCIDResolver,
    fetch_latest_nhso_token,
)
from nhso_service import API_RESULT_FIELDS, NHSOClient, _empty_api_fields

# คอลัมน์ HOSxP ที่ต่อก่อนหน้า hmain
HDC_PATIENT_PRE_HMAIN_COLUMNS: tuple[str, ...] = (
    "hn",
    "pname",
    "fname",
    "lname",
    "addrpart",
    "moopart",
    "full_name",
    "addressid",
)

# คอลัมน์จาก NHSO API (12 คอลัมน์)
HDC_API_COLUMNS: tuple[str, ...] = API_RESULT_FIELDS

# คอลัมน์สุดท้ายจากตาราง person
HDC_PERSON_TAIL_COLUMNS: tuple[str, ...] = ("house_regist_type_id",)

# รวมคอลัมน์ที่ต่อท้ายไฟล์ Excel ต้นฉบับทั้งหมด (21 คอลัมน์)
HDC_APPEND_COLUMNS: tuple[str, ...] = (
    HDC_PATIENT_PRE_HMAIN_COLUMNS + HDC_API_COLUMNS + HDC_PERSON_TAIL_COLUMNS
)

TEXT_COLUMNS_LOWER = {
    "hoscode",
    "hospcode",
    "pid",
    "cid",
    "hn",
    "sex",
    "birth",
    "birthdate",
    "addr",
    "addrpart",
    "moopart",
    "addressid",
    "check_vhid",
    "nation",
    "check_typearea",
    "discharge",
    "date_start",
    "date_end",
    "hmain",
    "hmain_op",
    "hsub",
    "maininscl",
    "subinscl",
    "status",
    "house_regist_type_id",
}


@dataclass
class HDCExcelData:
    """โครงสร้างข้อมูลที่อ่านได้จากไฟล์ Excel ต้นฉบับ"""

    file_path: Path
    sheet_name: str
    headers: list[str]
    rows: list[dict[str, str]]
    col_map: dict[str, str]  # canonical_key -> ชื่อคอลัมน์จริงในไฟล์


def _stringify_cell(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, date):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, float):
        if val.is_integer():
            return str(int(val))
        return str(val).strip()
    return str(val).strip()


def _resolve_column_map(headers: list[str]) -> dict[str, str]:
    """จับคู่ชื่อคอลัมน์มาตรฐานกับชื่อคอลัมน์จริงในไฟล์ (รองรับตัวพิมพ์เล็ก-ใหญ่และชื่อใกล้เคียง)"""
    lower_lookup = {h.strip().lower(): h for h in headers if h.strip()}

    aliases = {
        "hoscode": ("hoscode", "hospcode", "hosp_code"),
        "pid": ("pid", "person_id"),
        "cid": ("cid",),
        "name": ("name", "fname", "firstname"),
        "lname": ("lname", "lastname"),
        "sex": ("sex", "gender"),
        "birth": ("birth", "birthdate", "dob"),
    }

    resolved: dict[str, str] = {}
    for canonical, candidates in aliases.items():
        for cand in candidates:
            if cand in lower_lookup:
                resolved[canonical] = lower_lookup[cand]
                break
    return resolved


def load_hdc_excel(file_path: str | Path) -> HDCExcelData:
    """อ่านไฟล์ Excel ของ HDC Data Exchange"""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"ไม่พบไฟล์: {path}")

    wb = load_workbook(path, data_only=True, read_only=True)
    try:
        ws = wb.active
        sheet_name = ws.title
        row_iter = ws.iter_rows(values_only=True)

        raw_headers = next(row_iter, None)
        if not raw_headers:
            raise ValueError("ไฟล์ Excel ว่างเปล่า ไม่พบแถวหัวคอลัมน์")

        headers = [_stringify_cell(h) for h in raw_headers]
        while headers and not headers[-1]:
            headers.pop()

        if not headers:
            raise ValueError("ไม่พบชื่อคอลัมน์ในแถวแรกของไฟล์ Excel")

        col_map = _resolve_column_map(headers)
        missing = [k for k in ("hoscode", "pid") if k not in col_map]
        if missing:
            raise ValueError(
                f"ไฟล์ Excel ไม่มีคอลัมน์ที่จำเป็น ({', '.join(missing)})\n"
                f"คอลัมน์ที่พบ: {', '.join(headers[:10])}"
            )

        rows: list[dict[str, str]] = []
        col_count = len(headers)
        for raw_row in row_iter:
            values = [_stringify_cell(raw_row[i] if i < len(raw_row) else None) for i in range(col_count)]
            if not any(values):
                continue
            rows.append(dict(zip(headers, values)))

        return HDCExcelData(
            file_path=path,
            sheet_name=sheet_name,
            headers=headers,
            rows=rows,
            col_map=col_map,
        )
    finally:
        wb.close()


def _empty_hosxp_profile() -> dict[str, str]:
    return {k: "" for k in HOSXP_PATIENT_PROFILE_FIELDS}


def process_hdc_exchange_batch(
    excel_data: HDCExcelData,
    cfg: AppConfig,
    cancel_event: threading.Event | None = None,
    on_item_checked: Callable[[int, int, dict[str, str]], None] | None = None,
    on_status: Callable[[str], None] | None = None,
) -> list[dict[str, str]]:
    """
    ตรวจสอบรายการทั้งหมดในไฟล์ HDC Data Exchange:
    1. หา CID 13 หลักตามเงื่อนไข pid / hoscode / ตาราง person ใน HOSxP
    2. ดึงข้อมูลผู้ป่วย ที่อยู่ (patient+thaiaddress) และ house_regist_type_id (person) ด้วย cid
    3. เรียก NHSO Web Service พร้อมหน่วงเวลา พักรอบ และดึง Token ใหม่อัตโนมัติ (แคชผลตาม CID)
    4. รีเซ็ตการเชื่อมต่อ MySQL เป็นระยะตาม query_batch_size เพื่อไม่ให้ค้าง connection นาน
    """
    col_map = excel_data.col_map
    hoscode_col = col_map.get("hoscode", "")
    pid_col = col_map.get("pid", "")
    cid_col = col_map.get("cid", "")
    name_col = col_map.get("name", "")
    lname_col = col_map.get("lname", "")
    sex_col = col_map.get("sex", "")
    birth_col = col_map.get("birth", "")

    total = len(excel_data.rows)
    batch_recycle = max(50, int(cfg.query_batch_size or 500))
    results: list[dict[str, str]] = []

    token_refresher = (lambda: fetch_latest_nhso_token(cfg)) if cfg.auto_refresh_token else None
    nhso_client = NHSOClient(
        user_person_id=cfg.nhso_user_person_id,
        smctoken=cfg.nhso_smctoken,
        wsdl_url=cfg.nhso_wsdl_url,
        api_delay_ms=cfg.api_delay_ms,
        api_cooldown_every=cfg.api_cooldown_every,
        api_cooldown_sec=cfg.api_cooldown_sec,
        token_refresher=token_refresher,
    )
    try:
        with PersonCIDResolver(cfg) as resolver:
            for idx, orig_row in enumerate(excel_data.rows, start=1):
                if cancel_event is not None and cancel_event.is_set():
                    break

                # คืน connection MySQL เป็นระยะตามขนาดรอบเพื่อไม่ให้ค้าง session นาน
                if idx > 1 and (idx - 1) % batch_recycle == 0:
                    resolver.close()

                hoscode_val = orig_row.get(hoscode_col, "") if hoscode_col else ""
                pid_val = orig_row.get(pid_col, "") if pid_col else ""
                masked_cid = orig_row.get(cid_col, "") if cid_col else ""
                masked_name = orig_row.get(name_col, "") if name_col else ""
                masked_lname = orig_row.get(lname_col, "") if lname_col else ""
                sex_val = orig_row.get(sex_col, "") if sex_col else ""
                birth_val = orig_row.get(birth_col, "") if birth_col else ""

                resolved_cid, cid_source, cid_err = resolver.resolve_cid(
                    hoscode=hoscode_val,
                    pid=pid_val,
                    masked_cid=masked_cid,
                    birthdate=birth_val,
                    sex=sex_val,
                    masked_fname=masked_name,
                    masked_lname=masked_lname,
                )

                if resolved_cid:
                    hos_profile = resolver.lookup_patient_profile(resolved_cid)
                    api_fields, api_err, cancelled = nhso_client.check_cid_cached_throttled(
                        cid=resolved_cid,
                        cancel_event=cancel_event,
                        on_status=on_status,
                    )
                    if cancelled:
                        break
                    error_note = api_err
                else:
                    hos_profile = _empty_hosxp_profile()
                    api_fields = _empty_api_fields()
                    error_note = cid_err

                # เก็บข้อมูลต้นฉบับแยกไว้ไม่ให้ชื่อคอลัมน์ lname ของไฟล์ Excel ชนกับ p.lname จาก HOSxP
                orig_copy = dict(orig_row)
                if cid_col and resolved_cid:
                    orig_copy[cid_col] = resolved_cid

                merged: dict[str, Any] = dict(orig_copy)
                merged.update(api_fields)
                for field_name, field_val in hos_profile.items():
                    merged[f"_hos_{field_name}"] = field_val

                merged["_orig_row"] = orig_copy
                merged["_resolved_cid"] = resolved_cid
                merged["_cid_source"] = cid_source
                merged["_orig_hoscode"] = hoscode_val
                merged["_orig_pid"] = pid_val
                merged["_orig_name"] = masked_name
                merged["_orig_lname"] = masked_lname
                merged["_orig_sex"] = sex_val
                merged["_orig_birth"] = birth_val
                merged["_error"] = error_note

                results.append(merged)
                if on_item_checked is not None:
                    on_item_checked(idx, total, merged)

        return results
    finally:
        nhso_client.close()


def build_checked_excel_filename(original_path: str | Path, now: datetime | None = None) -> str:
    """สร้างชื่อไฟล์ส่งออก: <ชื่อเดิม>_checked_<YYYYMMDD_HHMMSS>.xlsx"""
    ts = (now or datetime.now()).strftime("%Y%m%d_%H%M%S")
    stem = Path(original_path).stem
    return f"{stem}_checked_{ts}.xlsx"


def export_hdc_checked_to_excel(
    original_headers: list[str],
    checked_rows: list[dict[str, Any]],
    output_path: str | Path,
) -> int:
    """
    ส่งออกไฟล์ Excel ทุกแถว ตามลำดับคอลัมน์:
    [คอลัมน์เดิมจากไฟล์ Excel ทั้งหมด (อัปเดต cid เป็น 13 หลักที่พบ)]
    -> hn, pname, fname, lname, addrpart, moopart, full_name, addressid
    -> hmain, hmain_name, hmain_op, hmain_op_name, hsub, hsub_name,
       maininscl, maininscl_name, subinscl, subinscl_name, status, status_desc
    -> house_regist_type_id
    """
    # กำหนดแหล่งข้อมูลของแต่ละคอลัมน์อย่างชัดเจน (header_title, source_kind, data_key)
    column_specs: list[tuple[str, str, str]] = []
    for h in original_headers:
        column_specs.append((h, "orig", h))
    for col in HDC_PATIENT_PRE_HMAIN_COLUMNS:
        column_specs.append((col, "hos", f"_hos_{col}"))
    for col in HDC_API_COLUMNS:
        column_specs.append((col, "api", col))
    for col in HDC_PERSON_TAIL_COLUMNS:
        column_specs.append((col, "hos", f"_hos_{col}"))

    wb = Workbook()
    ws = wb.active
    ws.title = "HDC_Checked"

    orig_header_fill = PatternFill(start_color="0F766E", end_color="0F766E", fill_type="solid")
    hos_header_fill = PatternFill(start_color="3730A3", end_color="3730A3", fill_type="solid")
    api_header_fill = PatternFill(start_color="0369A1", end_color="0369A1", fill_type="solid")
    header_font = Font(name="Tahoma", size=10, bold=True, color="FFFFFF")
    data_font = Font(name="Tahoma", size=10, color="1E293B")
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    status_009_fill = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
    status_009_font = Font(name="Tahoma", size=10, bold=True, color="92400E")

    thin_side = Side(border_style="thin", color="CBD5E1")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    for col_idx, (col_name, kind, _key) in enumerate(column_specs, start=1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        if kind == "hos":
            cell.fill = hos_header_fill
        elif kind == "api":
            cell.fill = api_header_fill
        else:
            cell.fill = orig_header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = cell_border
    ws.row_dimensions[1].height = 25

    max_lengths = [len(col_name) + 4 for col_name, _, _ in column_specs]

    for row_idx, item in enumerate(checked_rows, start=2):
        is_zebra = row_idx % 2 == 1
        row_status = str(item.get("status") or "").strip()
        orig_row_map = item.get("_orig_row") if isinstance(item.get("_orig_row"), dict) else item

        for col_idx, (col_name, kind, data_key) in enumerate(column_specs, start=1):
            if kind == "orig":
                raw_val = orig_row_map.get(data_key, "")
            else:
                raw_val = item.get(data_key, "")
            value = str(raw_val or "").strip()

            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.border = cell_border

            col_lower = col_name.strip().lower()
            if col_lower in TEXT_COLUMNS_LOWER:
                cell.number_format = "@"

            if kind == "api" and col_lower == "status" and row_status == "009":
                cell.fill = status_009_fill
                cell.font = status_009_font
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.font = data_font
                if is_zebra:
                    cell.fill = zebra_fill
                if col_lower in TEXT_COLUMNS_LOWER:
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                else:
                    cell.alignment = Alignment(horizontal="left", vertical="center")

            display_len = len(value) + sum(1 for ch in value if ord(ch) > 127) // 3
            if display_len + 4 > max_lengths[col_idx - 1]:
                max_lengths[col_idx - 1] = min(display_len + 4, 46)

        ws.row_dimensions[row_idx].height = 20

    for col_idx, width in enumerate(max_lengths, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = max(width, 11)

    ws.freeze_panes = "A2"
    last_col_letter = get_column_letter(len(column_specs))
    ws.auto_filter.ref = f"A1:{last_col_letter}{max(len(checked_rows) + 1, 1)}"

    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return len(checked_rows)
