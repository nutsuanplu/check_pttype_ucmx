"""
โมดูลเชื่อมต่อฐานข้อมูล MySQL ของ HOSxP
- ทดสอบการเชื่อมต่อ
- ดึงค่า Token สปสช. ล่าสุดจากตาราง nhso_token
- ดึงรายชื่อผู้มารับบริการตามช่วงวันที่ vstdate
- ค้นหาเลขบัตรประชาชน (CID) จากตาราง person สำหรับ HDC Data Exchange
"""

from __future__ import annotations

import threading
from datetime import date, datetime, timedelta
from typing import Any, Iterator

import pymysql
from pymysql.cursors import DictCursor

from config_manager import AppConfig


PATIENT_QUERY = """
select p.cid, v.hn, v.vn, v.vstdate, v.pttype, t.name as pttypename
from vn_stat v
left outer join patient p on p.hn = v.hn
left outer join pttype t on t.pttype = v.pttype
where v.vstdate between %s and %s
order by v.vstdate asc, v.vn asc
"""

PATIENT_COUNT_QUERY = """
select count(*) as cnt
from vn_stat v
where v.vstdate between %s and %s
"""

PATIENT_DAY_CHUNK_QUERY = """
select p.cid, v.hn, v.vn, v.vstdate, v.pttype, t.name as pttypename
from vn_stat v
left outer join patient p on p.hn = v.hn
left outer join pttype t on t.pttype = v.pttype
where v.vstdate = %s
  and v.vn > %s
order by v.vn asc
limit %s
"""

NHSO_TOKEN_QUERY = """
select cid, token
from nhso_token
where is_invalid = "N"
order by update_datetime desc
limit 1
"""

PERSON_BY_ID_QUERY = """
SELECT cid
FROM person
WHERE person_id = %s
LIMIT 1
"""

PERSON_BY_MASKED_QUERY = """
SELECT cid
FROM person
WHERE cid LIKE %s
  AND birthdate = %s
  AND sex = %s
  AND fname LIKE %s
  AND lname LIKE %s
LIMIT 1
"""

PATIENT_DETAIL_BY_CID_QUERY = """
SELECT p.hn, p.pname, p.fname, p.lname,
       p.addrpart, p.moopart, t.full_name, t.addressid
FROM patient p
LEFT OUTER JOIN thaiaddress t ON t.addressid = CONCAT(p.chwpart, p.amppart, p.tmbpart)
WHERE p.cid = %s
LIMIT 1
"""

PERSON_HOUSE_REGIST_BY_CID_QUERY = """
SELECT house_regist_type_id
FROM person
WHERE cid = %s
LIMIT 1
"""

ACTIVE_CLINICS_QUERY = """
select clinic, name
from clinic
where active_status = "Y"
order by clinic asc
"""

CLINIC_MEMBERS_QUERY = """
select p.cid, c.hn, p.pname, p.fname, p.lname,
       c.clinic, cl.name as clinic_name,
       c.regdate, c.lastvisit,
       p.pttype, t.name as pttypename
from clinicmember c
left outer join patient p on p.hn = c.hn
left outer join clinic cl on cl.clinic = c.clinic
left outer join pttype t on t.pttype = p.pttype
where c.clinic = %s
  and c.clinic_member_status_id = "1"
order by c.hn asc
"""

CLINIC_MEMBERS_COUNT_QUERY = """
select count(*) as cnt
from clinicmember c
where c.clinic = %s
  and c.clinic_member_status_id = "1"
"""

CLINIC_MEMBERS_CHUNK_QUERY = """
select p.cid, c.hn, p.pname, p.fname, p.lname,
       c.clinic, cl.name as clinic_name,
       c.regdate, c.lastvisit,
       p.pttype, t.name as pttypename
from clinicmember c
left outer join patient p on p.hn = c.hn
left outer join clinic cl on cl.clinic = c.clinic
left outer join pttype t on t.pttype = p.pttype
where c.clinic = %s
  and c.clinic_member_status_id = "1"
  and c.hn > %s
order by c.hn asc
limit %s
"""

HOSXP_PATIENT_PROFILE_FIELDS = (
    "hn",
    "pname",
    "fname",
    "lname",
    "addrpart",
    "moopart",
    "full_name",
    "addressid",
    "house_regist_type_id",
)


def _connect(cfg: AppConfig, connect_timeout: int = 10) -> pymysql.Connection:
    if not cfg.db_host.strip():
        raise ValueError("กรุณาระบุ Host ของฐานข้อมูล MySQL")
    if not cfg.db_user.strip():
        raise ValueError("กรุณาระบุ Username ของฐานข้อมูล MySQL")
    if not cfg.db_name.strip():
        raise ValueError("กรุณาระบุชื่อฐานข้อมูล (Database Name)")

    charset = cfg.db_charset.strip() or "utf8mb4"
    return pymysql.connect(
        host=cfg.db_host.strip(),
        port=int(cfg.db_port or 3306),
        user=cfg.db_user.strip(),
        password=cfg.db_password,
        database=cfg.db_name.strip(),
        charset=charset,
        connect_timeout=connect_timeout,
        read_timeout=60,
        write_timeout=30,
        cursorclass=DictCursor,
    )


def test_connection(cfg: AppConfig) -> tuple[bool, str]:
    """ทดสอบการเชื่อมต่อ MySQL และคืนข้อความผลลัพธ์"""
    conn = None
    try:
        conn = _connect(cfg, connect_timeout=8)
        with conn.cursor() as cursor:
            cursor.execute("SELECT VERSION() AS ver, DATABASE() AS db")
            row = cursor.fetchone() or {}
        ver = row.get("ver", "")
        db = row.get("db", cfg.db_name)
        return True, f"เชื่อมต่อฐานข้อมูล '{db}' สำเร็จ (MySQL {ver})"
    except Exception as exc:
        return False, f"เชื่อมต่อไม่สำเร็จ: {exc}"
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def fetch_latest_nhso_token(cfg: AppConfig) -> tuple[str, str]:
    """
    ดึง cid และ token ล่าสุดที่ยังไม่หมดอายุจากตาราง nhso_token ใน HOSxP
    คืนค่า (cid, token)
    """
    conn = None
    try:
        conn = _connect(cfg, connect_timeout=10)
        with conn.cursor() as cursor:
            cursor.execute(NHSO_TOKEN_QUERY)
            row = cursor.fetchone()
        if not row:
            raise LookupError("ไม่พบข้อมูล Token ที่ใช้งานได้ (is_invalid = 'N') ในตาราง nhso_token")

        cid = str(row.get("cid") or "").strip()
        token = str(row.get("token") or "").strip()
        if not cid or not token:
            raise LookupError("พบรายการในตาราง nhso_token แต่ค่า cid หรือ token ว่างเปล่า")
        return cid, token
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _format_vstdate(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, date):
        return val.strftime("%Y-%m-%d")
    return str(val).strip()


def fetch_patients_by_date_range(
    cfg: AppConfig,
    start_date: str,
    end_date: str,
) -> list[dict[str, str]]:
    """
    ดึงข้อมูลผู้มารับบริการจาก HOSxP ตามช่วงวันที่ vstdate (รูปแบบ YYYY-MM-DD ค.ศ.)
    """
    conn = None
    try:
        conn = _connect(cfg, connect_timeout=10)
        with conn.cursor() as cursor:
            cursor.execute(PATIENT_QUERY, (start_date, end_date))
            rows = cursor.fetchall() or []

        normalized: list[dict[str, str]] = []
        for row in rows:
            normalized.append(
                {
                    "cid": str(row.get("cid") or "").strip(),
                    "hn": str(row.get("hn") or "").strip(),
                    "vn": str(row.get("vn") or "").strip(),
                    "vstdate": _format_vstdate(row.get("vstdate")),
                    "pttype": str(row.get("pttype") or "").strip(),
                    "pttypename": str(row.get("pttypename") or "").strip(),
                }
            )
        return normalized
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def fetch_active_clinics(cfg: AppConfig) -> list[tuple[str, str]]:
    """ดึงรายชื่อคลินิกที่เปิดใช้งาน (active_status = 'Y') คืนค่า list ของ (clinic_code, clinic_name)"""
    conn = None
    try:
        conn = _connect(cfg, connect_timeout=10)
        with conn.cursor() as cursor:
            cursor.execute(ACTIVE_CLINICS_QUERY)
            rows = cursor.fetchall() or []

        clinics: list[tuple[str, str]] = []
        for row in rows:
            code = str(row.get("clinic") or "").strip()
            name = str(row.get("name") or "").strip()
            if code:
                clinics.append((code, name))
        return clinics
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def fetch_clinic_members(cfg: AppConfig, clinic_code: str) -> list[dict[str, str]]:
    """
    ดึงรายชื่อผู้ป่วยในคลินิกที่มีสถานะ clinic_member_status_id = '1'
    คืนคอลัมน์ cid, hn, pname, fname, lname, clinic, clinic_name, regdate, lastvisit, pttype, pttypename
    """
    clean_code = (clinic_code or "").strip()
    if not clean_code:
        raise ValueError("กรุณาเลือกคลินิกที่ต้องการตรวจสอบ")

    conn = None
    try:
        conn = _connect(cfg, connect_timeout=10)
        with conn.cursor() as cursor:
            cursor.execute(CLINIC_MEMBERS_QUERY, (clean_code,))
            rows = cursor.fetchall() or []

        normalized: list[dict[str, str]] = []
        for row in rows:
            normalized.append(
                {
                    "cid": str(row.get("cid") or "").strip(),
                    "hn": str(row.get("hn") or "").strip(),
                    "pname": str(row.get("pname") or "").strip(),
                    "fname": str(row.get("fname") or "").strip(),
                    "lname": str(row.get("lname") or "").strip(),
                    "clinic": str(row.get("clinic") or "").strip(),
                    "clinic_name": str(row.get("clinic_name") or "").strip(),
                    "regdate": _format_vstdate(row.get("regdate")),
                    "lastvisit": _format_vstdate(row.get("lastvisit")),
                    "pttype": str(row.get("pttype") or "").strip(),
                    "pttypename": str(row.get("pttypename") or "").strip(),
                }
            )
        return normalized
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def count_patients_by_date_range(cfg: AppConfig, start_date: str, end_date: str) -> int:
    """นับจำนวนรายการทั้งหมดใน vn_stat ตามช่วงวันที่ (เร็วมากเพื่อใช้แสดง Progress Bar)"""
    conn = None
    try:
        conn = _connect(cfg, connect_timeout=10)
        with conn.cursor() as cursor:
            cursor.execute(PATIENT_COUNT_QUERY, (start_date, end_date))
            row = cursor.fetchone() or {}
        return int(row.get("cnt") or 0)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def iter_patients_by_date_range_chunked(
    cfg: AppConfig,
    start_date: str,
    end_date: str,
    batch_size: int = 500,
    cancel_event: threading.Event | None = None,
) -> Iterator[tuple[str, list[dict[str, str]]]]:
    """
    แบ่งดึงข้อมูลผู้มารับบริการจาก HOSxP ทีละ 1 วัน และแบ่งย่อยตาม batch_size (ใช้ keyset v.vn > last_vn)
    ปิด connection ทันทีหลังจบแต่ละชุดเพื่อไม่ให้ค้างการเชื่อมต่อ MySQL ระหว่างเรียก API สปสช.
    คืนค่าทีละชุด (day_iso, rows)
    """
    limit_val = max(50, int(batch_size or 500))
    cur_d = date.fromisoformat(start_date)
    end_d = date.fromisoformat(end_date)

    while cur_d <= end_d:
        if cancel_event is not None and cancel_event.is_set():
            break

        day_iso = cur_d.strftime("%Y-%m-%d")
        last_vn = ""
        while True:
            if cancel_event is not None and cancel_event.is_set():
                return

            conn = None
            try:
                conn = _connect(cfg, connect_timeout=10)
                with conn.cursor() as cursor:
                    cursor.execute(PATIENT_DAY_CHUNK_QUERY, (day_iso, last_vn, limit_val))
                    rows = cursor.fetchall() or []
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass

            if not rows:
                break

            normalized: list[dict[str, str]] = []
            for row in rows:
                vn_val = str(row.get("vn") or "").strip()
                normalized.append(
                    {
                        "cid": str(row.get("cid") or "").strip(),
                        "hn": str(row.get("hn") or "").strip(),
                        "vn": vn_val,
                        "vstdate": _format_vstdate(row.get("vstdate")),
                        "pttype": str(row.get("pttype") or "").strip(),
                        "pttypename": str(row.get("pttypename") or "").strip(),
                    }
                )
            yield day_iso, normalized

            new_last_vn = normalized[-1]["vn"]
            if len(rows) < limit_val or not new_last_vn or new_last_vn == last_vn:
                break
            last_vn = new_last_vn

        cur_d += timedelta(days=1)


def count_clinic_members(cfg: AppConfig, clinic_code: str) -> int:
    """นับจำนวนผู้ป่วยทั้งหมดในคลินิกที่มีสถานะ clinic_member_status_id = '1'"""
    clean_code = (clinic_code or "").strip()
    if not clean_code:
        raise ValueError("กรุณาเลือกคลินิกที่ต้องการตรวจสอบ")

    conn = None
    try:
        conn = _connect(cfg, connect_timeout=10)
        with conn.cursor() as cursor:
            cursor.execute(CLINIC_MEMBERS_COUNT_QUERY, (clean_code,))
            row = cursor.fetchone() or {}
        return int(row.get("cnt") or 0)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def iter_clinic_members_chunked(
    cfg: AppConfig,
    clinic_code: str,
    batch_size: int = 500,
    cancel_event: threading.Event | None = None,
) -> Iterator[list[dict[str, str]]]:
    """
    แบ่งดึงรายชื่อสมาชิกคลินิกเป็นชุดๆ ตาม batch_size (ใช้ keyset c.hn > last_hn)
    ปิด connection ทันทีหลังจบแต่ละชุดเพื่อลดภาระฐานข้อมูล HOSxP
    """
    clean_code = (clinic_code or "").strip()
    if not clean_code:
        raise ValueError("กรุณาเลือกคลินิกที่ต้องการตรวจสอบ")

    limit_val = max(50, int(batch_size or 500))
    last_hn = ""

    while True:
        if cancel_event is not None and cancel_event.is_set():
            break

        conn = None
        try:
            conn = _connect(cfg, connect_timeout=10)
            with conn.cursor() as cursor:
                cursor.execute(CLINIC_MEMBERS_CHUNK_QUERY, (clean_code, last_hn, limit_val))
                rows = cursor.fetchall() or []
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

        if not rows:
            break

        normalized: list[dict[str, str]] = []
        for row in rows:
            hn_val = str(row.get("hn") or "").strip()
            normalized.append(
                {
                    "cid": str(row.get("cid") or "").strip(),
                    "hn": hn_val,
                    "pname": str(row.get("pname") or "").strip(),
                    "fname": str(row.get("fname") or "").strip(),
                    "lname": str(row.get("lname") or "").strip(),
                    "clinic": str(row.get("clinic") or "").strip(),
                    "clinic_name": str(row.get("clinic_name") or "").strip(),
                    "regdate": _format_vstdate(row.get("regdate")),
                    "lastvisit": _format_vstdate(row.get("lastvisit")),
                    "pttype": str(row.get("pttype") or "").strip(),
                    "pttypename": str(row.get("pttypename") or "").strip(),
                }
            )
        yield normalized

        new_last_hn = normalized[-1]["hn"]
        if len(rows) < limit_val or not new_last_hn or new_last_hn == last_hn:
            break
        last_hn = new_last_hn


def extract_unmasked_prefix(masked_value: str) -> str:
    """ตัดเครื่องหมาย * ด้านท้ายออกจากข้อมูลที่ถูกปิดบัง เช่น '172090047****' -> '172090047'"""
    text = (masked_value or "").strip()
    if not text or text == "<NA>":
        return ""
    return text.split("*", 1)[0].strip()


def _escape_like_prefix(prefix: str) -> str:
    """ป้องกันอักขระพิเศษใน SQL LIKE แล้วต่อท้ายด้วย %"""
    escaped = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"{escaped}%"


class PersonCIDResolver:
    """
    ตัวค้นหาเลขบัตรประชาชน (CID 13 หลัก) สำหรับไฟล์ HDC Data Exchange
    - เปิด MySQL connection แบบ lazy (เปิดเมื่อจำเป็นต้องค้นหาจริง และใช้ซ้ำทั้งไฟล์)
    - กรณี pid ครบ 13 หลัก -> ใช้ pid ทันที
    - กรณี pid ไม่ใช่ 13 หลัก และ hoscode ตรงกับรหัสสถานพยาบาลที่ตั้งค่า (5 หรือ 9 หลัก) -> ค้นจาก person.person_id
    - กรณี pid ไม่ใช่ 13 หลัก และ hoscode ไม่ตรงกับรหัสสถานพยาบาลที่ตั้งค่า -> ค้นจาก cid LIKE / birthdate / sex / fname LIKE / lname LIKE
    """

    def __init__(self, cfg: AppConfig) -> None:
        self._cfg = cfg
        self._hospcodes = cfg.get_hospcodes()
        self._conn: pymysql.Connection | None = None
        self._pid_cache: dict[str, str] = {}
        self._fuzzy_cache: dict[tuple[str, str, str, str, str], str] = {}
        self._profile_cache: dict[str, dict[str, str]] = {}

    def __enter__(self) -> "PersonCIDResolver":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None

    def _ensure_conn(self) -> pymysql.Connection:
        if self._conn is None or not self._conn.open:
            self._conn = _connect(self._cfg, connect_timeout=10)
        return self._conn

    def _lookup_by_person_id(self, person_id: str) -> str:
        if person_id in self._pid_cache:
            return self._pid_cache[person_id]
        conn = self._ensure_conn()
        with conn.cursor() as cursor:
            cursor.execute(PERSON_BY_ID_QUERY, (person_id,))
            row = cursor.fetchone()
        cid = str((row or {}).get("cid") or "").strip()
        self._pid_cache[person_id] = cid
        return cid

    def _lookup_by_masked_fields(
        self,
        cid_prefix: str,
        birthdate: str,
        sex: str,
        fname_prefix: str,
        lname_prefix: str,
    ) -> str:
        cache_key = (cid_prefix, birthdate, sex, fname_prefix, lname_prefix)
        if cache_key in self._fuzzy_cache:
            return self._fuzzy_cache[cache_key]
        conn = self._ensure_conn()
        with conn.cursor() as cursor:
            cursor.execute(
                PERSON_BY_MASKED_QUERY,
                (
                    _escape_like_prefix(cid_prefix),
                    birthdate,
                    sex,
                    _escape_like_prefix(fname_prefix),
                    _escape_like_prefix(lname_prefix),
                ),
            )
            row = cursor.fetchone()
        cid = str((row or {}).get("cid") or "").strip()
        self._fuzzy_cache[cache_key] = cid
        return cid

    def resolve_cid(
        self,
        hoscode: str,
        pid: str,
        masked_cid: str,
        birthdate: str,
        sex: str,
        masked_fname: str,
        masked_lname: str,
    ) -> tuple[str, str, str]:
        """
        คืนค่า (cid_13_digits, source_label, error_note)
        source_label: 'PID (13 หลัก)' | 'HOSxP person_id' | 'HOSxP ค้นหาเงื่อนไข' | 'ไม่พบ CID'
        """
        clean_pid = (pid or "").strip()
        if len(clean_pid) == 13 and clean_pid.isdigit():
            return clean_pid, "PID (13 หลัก)", ""

        clean_hoscode = (hoscode or "").strip().upper()
        is_own_hospital = bool(clean_hoscode and clean_hoscode in self._hospcodes)

        if is_own_hospital:
            if not clean_pid:
                return "", "ไม่พบ CID", "ช่อง pid ว่างเปล่า"
            cid = self._lookup_by_person_id(clean_pid)
            if len(cid) == 13 and cid.isdigit():
                return cid, "HOSxP person_id", ""
            return "", "ไม่พบ CID", f"ไม่พบ cid จาก person_id = '{clean_pid}' ในตาราง person"

        # กรณี hoscode ไม่ตรงกับรหัสสถานพยาบาลที่ตั้งค่าไว้ -> ค้นหาด้วยเงื่อนไข cid/birthdate/sex/fname/lname
        cid_prefix = extract_unmasked_prefix(masked_cid)
        fname_prefix = extract_unmasked_prefix(masked_fname)
        lname_prefix = extract_unmasked_prefix(masked_lname)
        clean_birth = (birthdate or "").strip()
        clean_sex = (sex or "").strip()

        if not (cid_prefix and clean_birth and clean_sex and fname_prefix and lname_prefix):
            return (
                "",
                "ไม่พบ CID",
                f"รหัส รพ. ({clean_hoscode or '-'}) ไม่ตรงกับที่ตั้งค่า และข้อมูลสำหรับค้นหา (cid/birth/sex/name/lname) ไม่ครบ",
            )

        cid = self._lookup_by_masked_fields(
            cid_prefix=cid_prefix,
            birthdate=clean_birth,
            sex=clean_sex,
            fname_prefix=fname_prefix,
            lname_prefix=lname_prefix,
        )
        if len(cid) == 13 and cid.isdigit():
            return cid, "HOSxP ค้นหาเงื่อนไข", ""
        return (
            "",
            "ไม่พบ CID",
            f"ไม่พบ cid ในตาราง person (hoscode={clean_hoscode}, cid LIKE '{cid_prefix}%', birth={clean_birth})",
        )

    def lookup_patient_profile(self, cid: str) -> dict[str, str]:
        """
        ดึงข้อมูลผู้ป่วย + ที่อยู่ (patient join thaiaddress) และ house_regist_type_id (person) ด้วย cid
        """
        clean_cid = (cid or "").strip()
        if not clean_cid:
            return {k: "" for k in HOSXP_PATIENT_PROFILE_FIELDS}

        if clean_cid in self._profile_cache:
            return dict(self._profile_cache[clean_cid])

        conn = self._ensure_conn()
        with conn.cursor() as cursor:
            cursor.execute(PATIENT_DETAIL_BY_CID_QUERY, (clean_cid,))
            pt_row = cursor.fetchone() or {}

            cursor.execute(PERSON_HOUSE_REGIST_BY_CID_QUERY, (clean_cid,))
            pe_row = cursor.fetchone() or {}

        profile = {
            "hn": str(pt_row.get("hn") or "").strip(),
            "pname": str(pt_row.get("pname") or "").strip(),
            "fname": str(pt_row.get("fname") or "").strip(),
            "lname": str(pt_row.get("lname") or "").strip(),
            "addrpart": str(pt_row.get("addrpart") or "").strip(),
            "moopart": str(pt_row.get("moopart") or "").strip(),
            "full_name": str(pt_row.get("full_name") or "").strip(),
            "addressid": str(pt_row.get("addressid") or "").strip(),
            "house_regist_type_id": str(pe_row.get("house_regist_type_id") or "").strip(),
        }
        self._profile_cache[clean_cid] = profile
        return dict(profile)
