@echo off
chcp 65001 >nul
setlocal
title FTIR Kemometri & AI Baslatici

echo ========================================================
echo   FTIR Spektrum Analizoru v2 Baslatiliyor...
echo ========================================================
echo.

cd /d "%~dp0"

echo [1/3] FastAPI Backend baslatiliyor (http://127.0.0.1:8000)...
start "FTIR Backend API (Port 8000)" cmd /k "cd /d ""%~dp0"" && python -m uvicorn api.main:app --host 127.0.0.1 --port 8000"

echo [2/3] Web Arayuzu sunucusu baslatiliyor (http://127.0.0.1:5500)...
start "FTIR Web Arayuzu (Port 5500)" cmd /k "cd /d ""%~dp0web"" && python -m http.server 5500"

echo [3/3] Sunucularin hazirlanmasi bekleniyor (3 saniye)...
timeout /t 3 /nobreak >nul

echo Tarayici aciliyor: http://127.0.0.1:5500
start "" "http://127.0.0.1:5500"

echo.
echo Acilan iki terminal penceresini kapatmadiginiz surece uygulama calisacaktir.
echo Durdurmak icin acilan pencerelerde Ctrl+C tuslayabilir veya pencereleri kapatabilirsiniz.
endlocal
