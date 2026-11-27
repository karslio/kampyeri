@echo off
rem Takibi arka planda (penceresiz) baslatir. Durdurmak icin durdur.bat
cd /d "%~dp0"
rem Zaten calisan varsa once onu kapat (cift bildirim gelmesin)
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" | Where-Object { $_.CommandLine -like '*izle.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
start "" pythonw "%~dp0izle.py"
echo Takip arka planda basladi. Kayitlar: kayit.log
timeout /t 3 >nul
