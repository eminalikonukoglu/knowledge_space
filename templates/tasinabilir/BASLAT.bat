@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

rem KOVAN tasinabilir paket baslatici (petek: @@SLUG@@)
rem Bu dosya paketleyici tarafindan uretilir; elle degistirmeyin (ayarlar icin ayarlar.env).

set "KOVAN_HOME=%~dp0runtime"
set "KOVAN_SPACES_DIR=%~dp0runtime\spaces"
set "KOVAN_SPACE=%~dp0runtime\spaces\@@SLUG@@"
set "KOVAN_MODELS_DIR=%~dp0models\hf"
set "KOVAN_ENV_FILE=%~dp0ayarlar.env"
set "HF_HUB_OFFLINE=1"
set "TRANSFORMERS_OFFLINE=1"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PYTHONDONTWRITEBYTECODE=1"

rem ayarlar.env varsa satir satir yukle (bos degerler mevcut ortami ezmez)
if exist "%~dp0ayarlar.env" (
  for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%~dp0ayarlar.env") do (
    if not "%%A"=="" if not "%%B"=="" set "%%A=%%B"
  )
)

if not exist "%~dp0python\python.exe" (
  echo HATA: python\python.exe bulunamadi. Paket eksik ya da python kopyalanmamis.
  echo Paketi --python-kurulum kopyala ile yeniden uretin veya python klasorunu ekleyin.
  if "%~1"=="" pause
  exit /b 1
)

"%~dp0python\python.exe" "%~dp0runtime\scripts\tasinabilir_ara.py" %*
set "KOVAN_RC=%ERRORLEVEL%"

if "%~1"=="" (
  echo.
  pause
)
endlocal & exit /b %KOVAN_RC%
