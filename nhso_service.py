"""
โมดูลเชื่อมต่อ Web Service ตรวจสอบสิทธิ สปสช. (NHSO UCWSTokenP1)
- ใช้ zeep Client พร้อม Session Keep-Alive เพื่อความรวดเร็วและเสถียร
- แคชผลลัพธ์ตามเลขบัตรประชาชน (CID) ภายในรอบการตรวจเดียวกันเพื่อลดการเรียกซ้ำ (รองรับข้าม chunk/ข้ามวัน)
- รองรับการหน่วงเวลาระหว่างแต่ละ Request (api_delay_ms) และการพักรอบอัตโนมัติ (api_cooldown_every / api_cooldown_sec)
- รองรับการดึง Token ใหม่อัตโนมัติจาก HOSxP เมื่อตรวจพบว่า Token หมดอายุกลางทาง
- รองรับการยกเลิกกลางคันทันทีแม้กำลังพักรอบ (threading.Event.wait)
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

import requests
from zeep import Client
from zeep.helpers import serialize_object
from zeep.transports import Transport

from config_manager import DEFAULT_WSDL_URL

API_RESULT_FIELDS = (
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

TOKEN_ERROR_KEYWORDS = (
    "token",
    "expired",
    "invalid token",
    "unauthorized",
    "authen",
    "nhso-000003",
    "nhso-000004",
    "หมดอายุ",
    "โทเคน",
)


def _empty_api_fields() -> dict[str, str]:
    return {field: "" for field in API_RESULT_FIELDS}


def _extract_fields(raw_result: Any) -> tuple[dict[str, str], str]:
    """
    ดึงค่าฟิลด์ที่ต้องการจากออบเจกต์ผลลัพธ์ของ zeep
    คืนค่า (dict ของฟิลด์ API, ข้อความหมายเหตุ/ws_status หากมี)
    """
    data = serialize_object(raw_result, target_cls=dict)
    if not isinstance(data, dict):
        return _empty_api_fields(), "ไม่ได้รับข้อมูลตอบกลับจาก สปสช."

    lower_map = {str(k).lower(): v for k, v in data.items()}

    extracted: dict[str, str] = {}
    for field in API_RESULT_FIELDS:
        val = data.get(field)
        if val is None:
            val = lower_map.get(field.lower())
        extracted[field] = "" if val is None else str(val).strip()

    ws_status = str(lower_map.get("ws_status") or "").strip()
    ws_desc = str(lower_map.get("ws_status_desc") or "").strip()
    is_ws_ok = (ws_desc.lower() == "ok") or (ws_status.upper() in ("NHSO-000001", "OK"))
    note = ""
    if not is_ws_ok and (ws_status or ws_desc):
        note = f"{ws_status}: {ws_desc}".strip(": ")
    elif not extracted["status"] and not is_ws_ok:
        note = ws_desc or "ไม่พบข้อมูลสิทธิจาก สปสช."

    return extracted, note


def _is_valid_cid(cid: str) -> bool:
    return len(cid) == 13 and cid.isdigit()


def _is_token_error(error_msg: str) -> bool:
    low = (error_msg or "").lower()
    return any(kw in low for kw in TOKEN_ERROR_KEYWORDS)


def _interruptible_sleep(seconds: float, cancel_event: threading.Event | None) -> bool:
    """
    หน่วงเวลาแบบยกเลิกได้ทันทีเมื่อ cancel_event ถูกตั้งค่า
    คืนค่า True หากถูกยกเลิกกลางคัน
    """
    if seconds <= 0:
        return bool(cancel_event and cancel_event.is_set())
    if cancel_event is not None:
        return cancel_event.wait(seconds)
    time.sleep(seconds)
    return False


class NHSOClient:
    """ตัวจัดการการเชื่อมต่อ SOAP API สปสช. พร้อมระบบหน่วงเวลา พักรอบ และดึง Token ใหม่"""

    def __init__(
        self,
        user_person_id: str,
        smctoken: str,
        wsdl_url: str = DEFAULT_WSDL_URL,
        timeout: int = 15,
        operation_timeout: int = 20,
        api_delay_ms: int = 0,
        api_cooldown_every: int = 0,
        api_cooldown_sec: float = 0.0,
        token_refresher: Callable[[], tuple[str, str]] | None = None,
        on_token_refreshed: Callable[[str, str], None] | None = None,
    ) -> None:
        self.user_person_id = user_person_id.strip()
        self.smctoken = smctoken.strip()
        self.wsdl_url = (wsdl_url or DEFAULT_WSDL_URL).strip()

        self.api_delay_ms = max(0, int(api_delay_ms or 0))
        self.api_cooldown_every = max(0, int(api_cooldown_every or 0))
        self.api_cooldown_sec = max(0.0, float(api_cooldown_sec or 0.0))
        self._token_refresher = token_refresher
        self._on_token_refreshed = on_token_refreshed

        if not self.user_person_id or not self.smctoken:
            raise ValueError("กรุณาตั้งค่า user_person_id และ smctoken ก่อนเริ่มตรวจสอบสิทธิ")

        self._session = requests.Session()
        transport = Transport(
            session=self._session,
            timeout=timeout,
            operation_timeout=operation_timeout,
        )
        self._client = Client(wsdl=self.wsdl_url, transport=transport)

        self._cid_cache: dict[str, tuple[dict[str, str], str]] = {}
        self._real_api_calls = 0
        self._last_refresh_ts = 0.0

    @property
    def real_api_calls(self) -> int:
        return self._real_api_calls

    def close(self) -> None:
        try:
            self._session.close()
        except Exception:
            pass

    def _try_refresh_token(
        self,
        on_status: Callable[[str], None] | None = None,
    ) -> bool:
        """พยายามดึง Token ใหม่จาก HOSxP (จำกัดไม่ถี่กว่าทุก 30 วินาที)"""
        if self._token_refresher is None:
            return False
        now = time.monotonic()
        if now - self._last_refresh_ts < 30.0:
            return False
        self._last_refresh_ts = now

        if on_status is not None:
            on_status("ตรวจพบ Token สปสช. อาจหมดอายุ — กำลังดึง Token ล่าสุดจาก HOSxP อัตโนมัติ...")

        try:
            new_pid, new_token = self._token_refresher()
            new_pid = (new_pid or "").strip()
            new_token = (new_token or "").strip()
            if not new_pid or not new_token:
                return False
            if new_pid == self.user_person_id and new_token == self.smctoken:
                return False

            self.user_person_id = new_pid
            self.smctoken = new_token
            if on_status is not None:
                on_status(f"✔ ดึง Token ใหม่จาก HOSxP สำเร็จ (user_person_id: {new_pid}) — ดำเนินการตรวจสอบต่อ...")
            if self._on_token_refreshed is not None:
                self._on_token_refreshed(new_pid, new_token)
            return True
        except Exception:
            return False

    def _apply_throttle(
        self,
        cancel_event: threading.Event | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> bool:
        """
        หน่วงเวลาหรือพักรอบก่อนยิง API จริง (ไม่ทำงานกับเคสที่ดึงจาก Cache)
        คืนค่า True หากผู้ใช้สั่งหยุดกลางคัน
        """
        if self._real_api_calls <= 0:
            return bool(cancel_event and cancel_event.is_set())

        if (
            self.api_cooldown_every > 0
            and self.api_cooldown_sec > 0
            and self._real_api_calls % self.api_cooldown_every == 0
        ):
            if on_status is not None:
                on_status(
                    f"⏸ พักรอบอัตโนมัติ {self.api_cooldown_sec:g} วินาที "
                    f"(เรียก API ครบ {self._real_api_calls:,} ครั้งเพื่อลดภาระเซิร์ฟเวอร์ สปสช.)..."
                )
            return _interruptible_sleep(self.api_cooldown_sec, cancel_event)

        if self.api_delay_ms > 0:
            return _interruptible_sleep(self.api_delay_ms / 1000.0, cancel_event)

        return bool(cancel_event and cancel_event.is_set())

    def check_single_cid(
        self,
        cid: str,
        retries: int = 1,
        cancel_event: threading.Event | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> tuple[dict[str, str], str]:
        """
        ตรวจสอบสิทธิของเลขบัตรประชาชน 1 ราย (ไม่ผ่าน Cache)
        รองรับ Auto-Refresh Token อัตโนมัติเมื่อตรวจพบว่า Token หมดอายุ
        """
        clean_cid = (cid or "").strip()
        if not _is_valid_cid(clean_cid):
            return _empty_api_fields(), "เลขบัตรประชาชน (CID) ไม่ครบ 13 หลักหรือไม่ถูกต้อง"

        last_err = ""
        for attempt in range(retries + 1):
            if cancel_event is not None and cancel_event.is_set():
                return _empty_api_fields(), "ยกเลิกการตรวจสอบ"
            try:
                result = self._client.service.searchCurrentByPID(
                    user_person_id=self.user_person_id,
                    smctoken=self.smctoken,
                    person_id=clean_cid,
                )
                fields, note = _extract_fields(result)
                if not fields["status"] and note and _is_token_error(note):
                    if self._try_refresh_token(on_status=on_status):
                        result2 = self._client.service.searchCurrentByPID(
                            user_person_id=self.user_person_id,
                            smctoken=self.smctoken,
                            person_id=clean_cid,
                        )
                        return _extract_fields(result2)
                return fields, note
            except Exception as exc:
                last_err = str(exc)
                if _is_token_error(last_err) and self._try_refresh_token(on_status=on_status):
                    continue
                if attempt < retries:
                    if _interruptible_sleep(0.6, cancel_event):
                        return _empty_api_fields(), "ยกเลิกการตรวจสอบ"

        return _empty_api_fields(), f"เรียก API ไม่สำเร็จ: {last_err}"

    def check_cid_cached_throttled(
        self,
        cid: str,
        cancel_event: threading.Event | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> tuple[dict[str, str], str, bool]:
        """
        ตรวจสอบสิทธิพร้อมแคชตาม CID และหน่วงเวลา/พักรอบอัตโนมัติ (ใช้ได้ทั้ง 3 เมนู)
        คืนค่า (api_fields, error_msg, was_cancelled)
        """
        clean_cid = (cid or "").strip()
        if clean_cid and clean_cid in self._cid_cache:
            fields, err = self._cid_cache[clean_cid]
            return fields, err, False

        if not _is_valid_cid(clean_cid):
            return _empty_api_fields(), "เลขบัตรประชาชน (CID) ไม่ครบ 13 หลักหรือไม่ถูกต้อง", False

        if self._apply_throttle(cancel_event=cancel_event, on_status=on_status):
            return _empty_api_fields(), "", True

        self._real_api_calls += 1
        fields, err = self.check_single_cid(
            clean_cid,
            cancel_event=cancel_event,
            on_status=on_status,
        )
        if cancel_event is not None and cancel_event.is_set() and err == "ยกเลิกการตรวจสอบ":
            return _empty_api_fields(), "", True

        if clean_cid and not err.startswith("เรียก API ไม่สำเร็จ"):
            self._cid_cache[clean_cid] = (fields, err)
        return fields, err, False

    def check_batch(
        self,
        patients: list[dict[str, str]],
        cancel_event: threading.Event | None = None,
        on_item_checked: Callable[[int, int, dict[str, str]], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        start_index: int = 0,
        overall_total: int | None = None,
    ) -> list[dict[str, str]]:
        """
        ตรวจสอบสิทธิแบบกลุ่มตามรายการผู้ป่วยจาก HOSxP (รองรับการเรียกทีละ chunk โดยแชร์ CID Cache เดียวกัน)
        """
        total = overall_total if overall_total is not None else len(patients)
        results: list[dict[str, str]] = []

        for offset, patient in enumerate(patients, start=1):
            if cancel_event is not None and cancel_event.is_set():
                break

            cid = (patient.get("cid") or "").strip()
            api_fields, error_msg, cancelled = self.check_cid_cached_throttled(
                cid=cid,
                cancel_event=cancel_event,
                on_status=on_status,
            )
            if cancelled:
                break

            merged = {
                **patient,
                "cid": cid,
                **api_fields,
                "_error": error_msg,
            }
            results.append(merged)

            if on_item_checked is not None:
                on_item_checked(start_index + offset, total, merged)

        return results
