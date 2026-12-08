# ระบบตรวจสอบสิทธิและข้อมูลผู้รับบริการ (HOSxP Checker)

โปรแกรม Desktop GUI ด้วย Python (`CustomTkinter`) สำหรับเชื่อมต่อฐานข้อมูล **HOSxP (MySQL)** และ **NHSO Web Service (`UCWSTokenP1`)** เพื่อตรวจสอบสิทธิและข้อมูลผู้รับบริการ 3 ระบบงานในโปรแกรมเดียว

---

## ความสามารถหลัก

### 1. ตรวจสอบสิทธิ สปสช. (ลงทะเบียนตามมติกรรมการ)
- เลือกช่วงวันที่รับบริการด้วย **ปฏิทินภาษาไทย (พ.ศ.)** พร้อมจำกัดระยะห่างสูงสุดไม่เกิน 31 วัน
- แบ่งช่วงดึง Query ทีละวันและทีละชุด (`v.vn > last_vn`) เพื่อลดภาระ HOSxP
- แสดงผลการตรวจสอบทุก `status` พร้อม `status_desc`, คัดลอก CID (`ปุ่ม` / `คลิกขวา` / `Ctrl+C`) และดับเบิลคลิกดูรายละเอียด
- ส่งออกไฟล์ Excel เฉพาะเคส `status = '009'`

### 2. Check Death NCDs
- โหลดรายชื่อคลินิกที่เปิดใช้งาน (`active_status = "Y"`) จาก HOSxP
- แบ่งช่วงดึงสมาชิกคลินิกที่กำลังรักษา (`clinic_member_status_id = "1"`) พร้อมคอลัมน์ `regdate` และ `lastvisit`
- ตรวจสอบสิทธิผ่าน NHSO API และส่งออกไฟล์ Excel เฉพาะเคส `status = '003'` (ตาย หรือจำหน่าย)

### 3. HDC DataExchage Check
- แนบไฟล์ Excel จาก HDC Data Exchange (`.xlsx`)
- ค้นหาเลขบัตรประชาชน 13 หลักอัตโนมัติ:
  - ใช้ `pid` ทันทีหากครบ 13 หลัก
  - ค้นหาจาก `person.person_id` เมื่อ `hoscode` ตรงกับรหัสสถานพยาบาลที่ตั้งค่าไว้ (รองรับทั้ง 5 หลักและ 9 หลัก)
  - ค้นหาด้วยเงื่อนไข `cid LIKE` / `birthdate` / `sex` / `fname LIKE` / `lname LIKE` เมื่อ `hoscode` เป็นสถานพยาบาลอื่น
- ดึงข้อมูลผู้ป่วยและที่อยู่ (`hn, pname, fname, lname, addrpart, moopart, full_name, addressid`), ผลตรวจสิทธิ สปสช. 12 คอลัมน์ และ `house_regist_type_id` จาก `person`
- ส่งออกไฟล์ Excel ชื่อ `<ชื่อเดิม>_checked_<YYYYMMDD_HHMMSS>.xlsx`

### 4. การตั้งค่าระบบและความปลอดภัย
- หน้าตั้งค่าแบบเต็มจอ 2 คอลัมน์ ไม่ต้องเลื่อน
- บันทึกข้อมูล MySQL, NHSO Token และรหัสสถานพยาบาลแบบเข้ารหัสด้วย **Windows DPAPI** (`config.enc`)
- รองรับปุ่มทดสอบเชื่อมต่อ MySQL และดึง Token ล่าสุดอัตโนมัติจากตาราง `nhso_token`
- ปรับขนาดรอบดึง Query, หน่วงเวลาเรียก API (`ms`), พักรอบอัตโนมัติ และเปิด-ปิดการดึง Token ใหม่อัตโนมัติเมื่อ Token หมดอายุกลางทางได้

---

## การติดตั้งและใช้งาน (จาก Source Code)

ต้องใช้ Python 3.10 ขึ้นไปบน Windows:

```powershell
pip install -r requirements.txt
python app.py
```

หรือดับเบิลคลิกไฟล์ `run_app.bat`

## การสร้างไฟล์ `.exe` (Windows Standalone)

```powershell
pip install pyinstaller
.\build_exe.bat
```

ไฟล์ที่ได้จะอยู่ที่ `dist\NHSO_Check_Right.exe` (สามารถนำไปใช้งานบนเครื่อง Windows อื่นได้โดยไม่ต้องติดตั้ง Python)

---

## ข้อแนะนำด้านความปลอดภัย
- แนะนำให้เชื่อมต่อกับเครื่อง **HOSxP Slave / Replica** และใช้บัญชี MySQL ที่มีสิทธิ์อ่านอย่างเดียว (`SELECT`)
- **ห้าม** commit ไฟล์ `config.enc` หรือไฟล์ `.xlsx` ที่มีข้อมูลผู้ป่วยขึ้น Git Repository (ระบบตั้งค่า `.gitignore` ป้องกันไว้แล้ว)

---

Developed By : Nuttawut Wongpat [Uthong Hospital Suphanburi]
