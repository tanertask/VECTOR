@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYVER=3.12.7"
echo ==== ARI CNC VECTOR - Portable hazirlama (yalnizca bir kez, internet gerekir) ====
if exist "python\python.exe" goto deps
echo [1/4] Python %PYVER% indiriliyor...
powershell -NoProfile -Command "Invoke-WebRequest -Uri https://www.python.org/ftp/python/%PYVER%/python-%PYVER%-embed-amd64.zip -OutFile python.zip"
if errorlevel 1 (echo HATA: Python indirilemedi. Internet baglantinizi kontrol edin. & pause & exit /b 1)
echo [2/4] Python klasore aciliyor...
powershell -NoProfile -Command "Expand-Archive -Force -Path python.zip -DestinationPath python"
del python.zip
> python\python312._pth (
  echo python312.zip
  echo ..\libs
  echo ..\app
  echo Lib\site-packages
  echo import site
)
echo [3/4] pip kuruluyor...
powershell -NoProfile -Command "Invoke-WebRequest -Uri https://bootstrap.pypa.io/get-pip.py -OutFile get-pip.py"
python\python.exe get-pip.py --no-warn-script-location
if errorlevel 1 (echo HATA: pip kurulamadi. & pause & exit /b 1)
del get-pip.py
:deps
echo [4/4] Kutuphaneler kuruluyor (birkac dakika surebilir)...
python\python.exe -m pip install --target libs -r app\requirements.txt --no-warn-script-location
if errorlevel 1 (echo HATA: kutuphane kurulumu basarisiz. Son satiri bildirin. & pause & exit /b 1)
echo.
echo Tamam. Artik ARI_CNC_VECTOR.bat ile acabilirsiniz.
pause
