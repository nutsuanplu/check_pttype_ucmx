"""
ระบบจัดเก็บการตั้งค่าแบบปลอดภัย (Secure Configuration Manager)
เข้ารหัสข้อมูลฐานข้อมูล MySQL และ NHSO Token ก่อนบันทึกลงดิสก์
โดยใช้ Windows DPAPI (win32crypt) ผูกกับบัญชีผู้ใช้ Windows ปัจจุบัน
พร้อม fallback เป็น Fernet (AES-128 + HMAC-SHA256) หากระบบไม่รองรับ DPAPI
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

try:
    import win32crypt  # type: ignore

    HAS_WIN32CRYPT = True
except Exception:
    HAS_WIN32CRYPT = False


def get_app_dir() -> Path:
    """คืนโฟลเดอร์ที่โปรแกรมอยู่จริง (รองรับทั้งรัน .py และไฟล์ .exe จาก PyInstaller)"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


APP_DIR = get_app_dir()
CONFIG_FILE = APP_DIR / "config.enc"

DEFAULT_WSDL_URL = "http://ucws.nhso.go.th:80/ucwstokenp1/UCWSTokenP1?WSDL"


@dataclass
class AppConfig:
    """โครงสร้างข้อมูลการตั้งค่าระบบ"""

    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_user: str = ""
    db_password: str = ""
    db_name: str = "hos"
    db_charset: str = "utf8mb4"
    nhso_user_person_id: str = ""
    nhso_smctoken: str = ""
    nhso_wsdl_url: str = DEFAULT_WSDL_URL
    hospcode_5: str = ""
    hospcode_9: str = ""
    query_batch_size: int = 500
    api_delay_ms: int = 100
    api_cooldown_every: int = 300
    api_cooldown_sec: float = 3.0
    auto_refresh_token: bool = True

    def is_db_configured(self) -> bool:
        return bool(self.db_host.strip() and self.db_user.strip() and self.db_name.strip())

    def is_nhso_configured(self) -> bool:
        return bool(self.nhso_user_person_id.strip() and self.nhso_smctoken.strip())

    def get_hospcodes(self) -> set[str]:
        """คืนชุดรหัสสถานพยาบาลที่ตั้งค่าไว้ (รองรับทั้ง 5 หลัก และ 9 หลัก)"""
        codes: set[str] = set()
        if self.hospcode_5.strip():
            codes.add(self.hospcode_5.strip().upper())
        if self.hospcode_9.strip():
            codes.add(self.hospcode_9.strip().upper())
        return codes

    def is_hospcode_configured(self) -> bool:
        return bool(self.get_hospcodes())

    def get_hospcode_display(self) -> str:
        parts = [c for c in (self.hospcode_5.strip(), self.hospcode_9.strip()) if c]
        return " / ".join(parts)


def _get_fallback_fernet() -> Fernet:
    """สร้างคีย์ Fernet แบบผูกกับเครื่องและผู้ใช้ (ใช้เฉพาะกรณีไม่มี win32crypt)"""
    seed = f"{platform.node()}|{os.getlogin() if hasattr(os, 'getlogin') else ''}|ucmx_nhso_v1"
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def _encrypt_bytes(raw: bytes) -> bytes:
    """เข้ารหัสข้อมูลไบต์ด้วย Windows DPAPI หรือ Fernet fallback"""
    if HAS_WIN32CRYPT:
        protected = win32crypt.CryptProtectData(
            raw,
            "NHSO_UCMX_CONFIG",
            None,
            None,
            None,
            0x01,  # CRYPTPROTECT_UI_FORBIDDEN
        )
        return b"DPAPI:" + base64.b64encode(protected)

    token = _get_fallback_fernet().encrypt(raw)
    return b"FERNET:" + token


def _decrypt_bytes(blob: bytes) -> bytes:
    """ถอดรหัสข้อมูลที่บันทึกไว้"""
    if blob.startswith(b"DPAPI:"):
        if not HAS_WIN32CRYPT:
            raise RuntimeError("ไม่สามารถถอดรหัสไฟล์ DPAPI บนสภาพแวดล้อมนี้ได้")
        encoded = blob[len(b"DPAPI:") :]
        raw_protected = base64.b64decode(encoded)
        _, decrypted = win32crypt.CryptUnprotectData(
            raw_protected,
            None,
            None,
            None,
            0x01,  # CRYPTPROTECT_UI_FORBIDDEN
        )
        return decrypted

    if blob.startswith(b"FERNET:"):
        token = blob[len(b"FERNET:") :]
        try:
            return _get_fallback_fernet().decrypt(token)
        except InvalidToken as exc:
            raise RuntimeError("ไม่สามารถถอดรหัสไฟล์ตั้งค่าได้ (คีย์ไม่ตรงกันหรือไฟล์เสียหาย)") from exc

    raise RuntimeError("รูปแบบไฟล์ตั้งค่าไม่ถูกต้อง")


def get_encryption_method_label() -> str:
    """คืนชื่อวิธีการเข้ารหัสที่ใช้งานอยู่สำหรับแสดงผล"""
    if HAS_WIN32CRYPT:
        return "Windows DPAPI (ผูกบัญชีผู้ใช้เครื่องนี้)"
    return "Fernet AES-128 + HMAC"


def save_config(cfg: AppConfig, path: Path = CONFIG_FILE) -> None:
    """บันทึกการตั้งค่าแบบเข้ารหัสลงไฟล์"""
    payload = json.dumps(asdict(cfg), ensure_ascii=False).encode("utf-8")
    encrypted = _encrypt_bytes(payload)

    tmp_path = path.with_suffix(".enc.tmp")
    tmp_path.write_bytes(encrypted)
    tmp_path.replace(path)


def load_config(path: Path = CONFIG_FILE) -> AppConfig:
    """โหลดและถอดรหัสการตั้งค่าจากไฟล์ (คืนค่าเริ่มต้นหากยังไม่มีไฟล์)"""
    if not path.exists():
        return AppConfig()

    blob = path.read_bytes()
    decrypted = _decrypt_bytes(blob)
    data = json.loads(decrypted.decode("utf-8"))

    valid_keys = set(AppConfig.__dataclass_fields__.keys())
    filtered = {k: v for k, v in data.items() if k in valid_keys}
    if "db_port" in filtered:
        try:
            filtered["db_port"] = int(filtered["db_port"])
        except (TypeError, ValueError):
            filtered["db_port"] = 3306
    for int_key, default_val, min_val in (
        ("query_batch_size", 500, 50),
        ("api_delay_ms", 100, 0),
        ("api_cooldown_every", 300, 0),
    ):
        if int_key in filtered:
            try:
                filtered[int_key] = max(min_val, int(filtered[int_key]))
            except (TypeError, ValueError):
                filtered[int_key] = default_val
    if "api_cooldown_sec" in filtered:
        try:
            filtered["api_cooldown_sec"] = max(0.0, float(filtered["api_cooldown_sec"]))
        except (TypeError, ValueError):
            filtered["api_cooldown_sec"] = 3.0
    if "auto_refresh_token" in filtered:
        filtered["auto_refresh_token"] = bool(filtered["auto_refresh_token"])
    return AppConfig(**filtered)
