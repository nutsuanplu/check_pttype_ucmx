@echo off
chcp 65001 >nul
cd /d "%~dp0"
python app.py
if errorlevel 1 (
    echo.
    echo เกิดข้อผิดพลาดในการเปิดโปรแกรม กดปุ่มใดก็ได้เพื่อปิดหน้าต่าง...
    pause >nul
)
