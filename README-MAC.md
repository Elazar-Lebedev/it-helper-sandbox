# How to run on macOS / Как запустить на macOS

Quick start / Быстрый старт: see README-FIRST-MAC.txt.

Status / Статус: UNTESTED on a real Mac. Written from the Windows version; please report problems. / НЕ проверено на настоящем Mac. Сделано по образцу Windows-версии, сообщайте о проблемах.

## English
1. You do not need to install Python. If it is missing, the launcher asks Y/N and then downloads a private Python 3.12 and all libraries into the `.tools` folder (uv from astral-sh, HTTPS, SHA-256 checked, no sudo, nothing system-wide). If you prefer your own: python.org installer or `brew install python@3.12` (Apple Silicon and Intel).
2. Unzip the archive. A zip downloaded from a browser is quarantined by Gatekeeper. If double-clicking START-MAC.command says it "cannot be opened", open Terminal in the folder and run:
   `xattr -dr com.apple.quarantine .`
   `chmod +x START-MAC.command`
   Or right-click the file, choose Open, then Open again.
3. Double-click START-MAC.command (or run `./START-MAC.command` in Terminal). The first start installs what it needs (1-2 minutes, internet needed once).
4. The browser opens at http://localhost:8000/sandbox . If not, open that address yourself.
5. To stop: press Ctrl+C in the Terminal window, or close it.

Everything runs on your Mac only. Nothing is sent anywhere.

## Русский
1. Python ставить не нужно. Если его нет, запускатор спросит Y/N и скачает отдельный Python 3.12 и все библиотеки в папку `.tools` (uv от astral-sh, HTTPS, проверка SHA-256, без sudo, в систему ничего не ставится). Если хотите свой: установщик с python.org или `brew install python@3.12` (Apple Silicon и Intel).
2. Распакуйте архив. Zip, скачанный браузером, помечен Gatekeeper как карантинный. Если при двойном щелчке по START-MAC.command пишет, что файл нельзя открыть, откройте Терминал в этой папке и выполните:
   `xattr -dr com.apple.quarantine .`
   `chmod +x START-MAC.command`
   Или правый клик по файлу, "Открыть", ещё раз "Открыть".
3. Дважды щёлкните START-MAC.command (или `./START-MAC.command` в Терминале). При первом запуске он сам всё установит (1-2 минуты, нужен интернет один раз).
4. Браузер откроется на http://localhost:8000/sandbox . Если нет, откройте адрес сами.
5. Чтобы остановить, нажмите Ctrl+C в окне Терминала или закройте его.

Всё работает только на вашем Mac, ничего никуда не отправляется.
