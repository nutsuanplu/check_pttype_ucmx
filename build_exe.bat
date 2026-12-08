@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo กำลังสร้างไฟล์ .exe ด้วย PyInstaller...
pyinstaller --noconfirm --clean --onefile --windowed ^
    --name "NHSO_Check_Right" ^
    --icon "app_icon.ico" ^
    --add-data "app_icon.ico;." ^
    --collect-all customtkinter ^
    --collect-submodules pages ^
    --collect-submodules zeep ^
    --collect-submodules lxml ^
    --hidden-import win32crypt ^
    --hidden-import pymysql ^
    --hidden-import cryptography ^
    --hidden-import openpyxl ^
    app.py

if errorlevel 1 (
    echo.
    echo สร้างไฟล์ .exe ไม่สำเร็จ กรุณาตรวจสอบข้อความด้านบน
    pause
    exit /b 1
)

echo.
echo สร้างไฟล์สำเร็จที่: dist\NHSO_Check_Right.exe
pause
