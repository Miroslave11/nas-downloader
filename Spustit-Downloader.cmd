@echo off
rem Spouštěč NAS Downloaderu na tomto PC (pro vývoj a ruční testy).
rem Dvojklik: připraví prostředí, spustí server a otevře prohlížeč.
rem Ukončení: zavři toto okno nebo stiskni Ctrl+C.
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title NAS Downloader – lokální server

set "PY=.venv\Scripts\python.exe"
set "URL=http://127.0.0.1:8080"
set "PYTHONUTF8=1"

if not exist "%PY%" (
    echo Připravuji prostředí ^(jen poprvé, chvíli to trvá^)...
    py -3.12 -m venv .venv || goto :chyba
)

echo Kontroluji knihovny...
"%PY%" -m pip install -q --disable-pip-version-check -e ".[dev]" || goto :chyba

rem Port 8080 musí být volný. Starší server Downloaderu (např. z jiného okna) ukončíme,
rem cizí program necháme být a jen upozorníme.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$c = Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue; if (-not $c) { exit 0 }; try { $h = Invoke-RestMethod http://127.0.0.1:8080/api/health -TimeoutSec 3 } catch { exit 2 }; if (-not $h.version) { exit 2 }; Write-Host ('Ukončuji starší běžící server Downloaderu (verze ' + $h.version + ')...'); $c | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }; Start-Sleep -Seconds 1; exit 1"
if errorlevel 2 goto :port_obsazen

if not defined NO_BROWSER start "" /b cmd /c "timeout /t 3 >nul & start "" %URL%"

echo.
echo  Server běží na %URL%
echo  Ukončení: zavři toto okno nebo stiskni Ctrl+C.
echo.
"%PY%" -m downloader
echo.
echo Server se ukončil.
pause
exit /b 0

:port_obsazen
echo.
echo Port 8080 používá jiný program než Downloader. Ukonči ho a spusť spouštěč znovu.
pause
exit /b 1

:chyba
echo.
echo Nepodařilo se připravit prostředí. Je nainstalovaný Python 3.12 (příkaz "py -3.12")?
pause
exit /b 1
