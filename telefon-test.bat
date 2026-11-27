@echo off
rem Telefona ve bilgisayara deneme bildirimi gonderir.
cd /d "%~dp0"
python "%~dp0izle.py" --test
timeout /t 3 >nul
