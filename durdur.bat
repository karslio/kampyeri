@echo off
rem Arka planda calisan takibi durdurur.
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" | Where-Object { $_.CommandLine -like '*izle.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host 'Durduruldu:' $_.ProcessId }"
timeout /t 3 >nul
