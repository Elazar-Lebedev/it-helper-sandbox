@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto run

set "PY="
python -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>nul && set "PY=python"
if not defined PY py -3 -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>nul && set "PY=py -3"
if defined PY goto syspy

echo Python 3.10 or newer was not found on this PC.
echo I can download a small private copy of Python (about 200 MB with libraries) into the ".tools" folder next to this file.
echo  - Source: github.com/astral-sh/uv (tool "uv") and its Python builds, over HTTPS, checksum verified.
echo  - Nothing is installed system-wide, no administrator rights. Delete the folder to remove it all.
echo  - Then the program's libraries are installed too. Needs internet, 2-5 minutes.
echo.
echo Python 3.10+ на этом ПК не найден.
echo Я могу скачать маленькую отдельную копию Python (около 200 МБ вместе с библиотеками) в папку ".tools" рядом с этим файлом.
echo  - Источник: github.com/astral-sh/uv (программа uv) и её сборки Python, по HTTPS, с проверкой контрольной суммы.
echo  - В систему ничего не ставится, права администратора не нужны. Удалите папку, и всё исчезнет.
echo  - Затем автоматически ставятся библиотеки программы. Нужен интернет, 2-5 минут.
echo.
choice /c YN /n /m "Download and install? / Скачать и установить? [Y=Да / N=Нет] "
if errorlevel 2 goto cancelled

set "A=uv-x86_64-pc-windows-msvc"
if /i "%PROCESSOR_ARCHITECTURE%"=="ARM64" set "A=uv-aarch64-pc-windows-msvc"
if not exist ".tools" mkdir ".tools"
echo Downloading uv... / Скачиваю uv...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $a='%A%'; $u='https://github.com/astral-sh/uv/releases/latest/download/'+$a+'.zip'; $z='.tools\uv.zip'; Invoke-WebRequest -UseBasicParsing -Uri $u -OutFile $z; $want=((Invoke-WebRequest -UseBasicParsing -Uri ($u+'.sha256')).Content -split '\s+')[0].Trim().ToLower(); $got=(Get-FileHash $z -Algorithm SHA256).Hash.ToLower(); if($want -ne $got){ Remove-Item $z; Write-Host 'Checksum mismatch / контрольная сумма не совпала'; exit 2 }; Expand-Archive -Force $z '.tools\uvx'; Copy-Item '.tools\uvx\uv.exe' '.tools\uv.exe' -Force; Remove-Item -Recurse -Force '.tools\uvx'; Remove-Item $z"
if errorlevel 1 goto failed
if not exist ".tools\uv.exe" goto failed
set "UV_PYTHON_INSTALL_DIR=%CD%\.tools\python"
set "UV_CACHE_DIR=%CD%\.tools\cache"
set "UV_NO_CONFIG=1"
echo Fetching Python 3.12 and libraries... / Скачиваю Python 3.12 и библиотеки...
".tools\uv.exe" venv --python 3.12 .venv
if errorlevel 1 goto failed
".tools\uv.exe" pip install --python .venv\Scripts\python.exe -r requirements.txt
if errorlevel 1 goto failed
goto run

:syspy
echo First start: setting up, 1-2 minutes (internet needed once)... / Первый запуск: настройка, 1-2 минуты...
%PY% -m venv .venv
if errorlevel 1 goto failed
.venv\Scripts\python -m pip install -r requirements.txt
if errorlevel 1 goto failed

:run
echo Starting. Your browser will open. Close this window to stop. / Запуск. Откроется браузер. Чтобы остановить, закройте это окно.
set "PORT=8000"
for /f %%p in ('.venv\Scripts\python scripts\freeport.py') do set "PORT=%%p"
if not "%PORT%"=="8000" echo Port 8000 is busy, an older copy is probably still running. Using port %PORT%. / Порт 8000 занят, возможно ещё работает старая копия. Использую порт %PORT%.
echo Folder / Папка: "%CD%"
start "" "http://localhost:%PORT%/sandbox?r=%RANDOM%%RANDOM%"
.venv\Scripts\python -m uvicorn app.main:app --port %PORT%
pause
exit /b 0

:cancelled
echo Cancelled. / Отменено.
pause
exit /b 1

:failed
if exist ".venv" rmdir /s /q ".venv"
echo.
echo ERROR / ОШИБКА: setup failed. Check the internet connection and run again. / не удалось установить. Проверьте интернет и запустите снова.
pause
exit /b 1
