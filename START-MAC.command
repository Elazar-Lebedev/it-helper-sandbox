#!/bin/bash
# IT Helper Sandbox: macOS launcher (Apple Silicon and Intel). Untested on a real Mac.
# If Python 3.10+ is missing it offers (yes/no) to fetch a PRIVATE Python into ./.tools using uv
# from astral-sh (GitHub releases, HTTPS, SHA-256 checked). Nothing outside this folder is changed, no sudo.
cd "$(dirname "$0")" || exit 1
HERE="$PWD"
pause() { read -r -p "Press Enter to close / Нажмите Enter, чтобы закрыть" _; }
fail() { echo; echo "ERROR / ОШИБКА: $1"; pause; exit 1; }

if [ ! -x .venv/bin/python ]; then
  rm -rf .venv
  PY=""
  if [ -z "$ITSB_FORCE_NO_SYSTEM_PYTHON" ]; then
    for c in python3.12 python3.13 python3.11 python3.10 python3; do
      if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then PY="$c"; break; fi
    done
  fi
  if [ -n "$PY" ]; then
    echo "First start: setting up, 1-2 minutes (internet needed once)... / Первый запуск: настройка, 1-2 минуты..."
    "$PY" -m venv .venv && .venv/bin/python -m pip install -r requirements.txt || { rm -rf .venv; fail "setup failed / не удалось установить"; }
  else
    cat <<'TXT'
Python 3.10 or newer was not found on this Mac.
I can download a small private copy of Python (about 200 MB with libraries) into the ".tools" folder next to this file.
 - Source: github.com/astral-sh/uv (tool "uv") and its Python builds, over HTTPS, checksum verified.
 - Nothing is installed system-wide, no password, nothing outside this folder. Delete the folder to remove it all.
 - Then the program's libraries are installed too. Needs internet, 2-5 minutes.

Python 3.10+ на этом Mac не найден.
Я могу скачать маленькую отдельную копию Python (около 200 МБ вместе с библиотеками) в папку ".tools" рядом с этим файлом.
 - Источник: github.com/astral-sh/uv (программа uv) и её сборки Python, по HTTPS, с проверкой контрольной суммы.
 - В систему ничего не ставится, пароль не нужен, за пределы этой папки ничего не пишется. Удалите папку, и всё исчезнет.
 - Затем автоматически ставятся библиотеки программы. Нужен интернет, 2-5 минут.
TXT
    read -r -p "Download and install? / Скачать и установить? [y/N] " ans
    case "$ans" in y|Y|yes|YES|д|Д|да|Да) ;; *) echo "Cancelled. / Отменено."; pause; exit 1;; esac
    case "$(uname -s)-$(uname -m)" in
      Darwin-arm64) A=uv-aarch64-apple-darwin;;
      Darwin-x86_64) A=uv-x86_64-apple-darwin;;
      Linux-x86_64) A=uv-x86_64-unknown-linux-gnu;;
      Linux-aarch64) A=uv-aarch64-unknown-linux-gnu;;
      *) fail "unsupported system / система не поддерживается";;
    esac
    mkdir -p .tools/dl && cd .tools/dl || fail "cannot create .tools"
    U="https://github.com/astral-sh/uv/releases/latest/download/$A.tar.gz"
    echo "Downloading uv... / Скачиваю uv..."
    curl -fsSL --proto '=https' --tlsv1.2 -o "$A.tar.gz" "$U" && curl -fsSL --proto '=https' --tlsv1.2 -o "$A.tar.gz.sha256" "$U.sha256" || fail "download failed / не удалось скачать"
    want="$(awk '{print $1}' "$A.tar.gz.sha256")"
    if command -v shasum >/dev/null 2>&1; then got="$(shasum -a 256 "$A.tar.gz" | awk '{print $1}')"; else got="$(sha256sum "$A.tar.gz" | awk '{print $1}')"; fi
    [ -n "$want" ] && [ "$want" = "$got" ] || fail "checksum mismatch, file discarded / контрольная сумма не совпала, файл отброшен"
    tar xzf "$A.tar.gz" || fail "unpack failed / не удалось распаковать"
    cd "$HERE" && cp ".tools/dl/$A/uv" .tools/uv && chmod +x .tools/uv && rm -rf .tools/dl
    export UV_PYTHON_INSTALL_DIR="$HERE/.tools/python" UV_CACHE_DIR="$HERE/.tools/cache" UV_NO_CONFIG=1
    echo "Fetching Python 3.12 and libraries... / Скачиваю Python 3.12 и библиотеки..."
    .tools/uv venv --python 3.12 .venv && .tools/uv pip install --python .venv/bin/python -r requirements.txt || { rm -rf .venv; fail "setup failed / не удалось установить"; }
  fi
fi

echo "Starting. Your browser will open. Press Ctrl+C or close this window to stop. / Запуск. Откроется браузер. Для остановки Ctrl+C или закройте окно."
PORT=$(.venv/bin/python scripts/freeport.py 2>/dev/null || echo 8000)
[ "$PORT" != "8000" ] && echo "Port 8000 is busy (an older copy is probably running). Using port $PORT. / Порт 8000 занят, использую $PORT."
( sleep 3; open "http://localhost:$PORT/sandbox?r=$RANDOM$RANDOM" 2>/dev/null || xdg-open "http://localhost:$PORT/sandbox?r=$RANDOM$RANDOM" 2>/dev/null ) &
.venv/bin/python -m uvicorn app.main:app --port $PORT
