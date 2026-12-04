# How to run on macOS / Как запустить на macOS

Status / Статус: UNTESTED on a real Mac. Written from the Windows version; please report problems. / НЕ проверено на настоящем Mac. Сделано по образцу Windows-версии, сообщайте о проблемах.

## English
1. Install Python 3.12, either way works on Apple Silicon (M1/M2/M3...) and Intel:
   - python.org: https://www.python.org/downloads/macos/ (universal installer), or
   - Homebrew: `brew install python@3.12`
2. Unzip the archive. A zip downloaded from a browser is quarantined by Gatekeeper. If double-clicking START-MAC.command says it "cannot be opened", open Terminal in the folder and run:
   `xattr -dr com.apple.quarantine .`
   `chmod +x START-MAC.command`
   Or right-click the file, choose Open, then Open again.
3. Double-click START-MAC.command (or run `./START-MAC.command` in Terminal). The first start installs what it needs (1-2 minutes, internet needed once).
4. The browser opens at http://localhost:8000/sandbox . If not, open that address yourself.
5. To stop: press Ctrl+C in the Terminal window, or close it.

Everything runs on your Mac only. Nothing is sent anywhere.

## Русский
1. Установите Python 3.12 (работает и на Apple Silicon M1/M2/M3, и на Intel):
   - с python.org: https://www.python.org/downloads/macos/ , или
   - через Homebrew: `brew install python@3.12`
2. Распакуйте архив. Zip, скачанный браузером, помечен Gatekeeper как карантинный. Если при двойном щелчке по START-MAC.command пишет, что файл нельзя открыть, откройте Терминал в этой папке и выполните:
   `xattr -dr com.apple.quarantine .`
   `chmod +x START-MAC.command`
   Или правый клик по файлу, "Открыть", ещё раз "Открыть".
3. Дважды щёлкните START-MAC.command (или `./START-MAC.command` в Терминале). При первом запуске он сам всё установит (1-2 минуты, нужен интернет один раз).
4. Браузер откроется на http://localhost:8000/sandbox . Если нет, откройте адрес сами.
5. Чтобы остановить, нажмите Ctrl+C в окне Терминала или закройте его.

Всё работает только на вашем Mac, ничего никуда не отправляется.
