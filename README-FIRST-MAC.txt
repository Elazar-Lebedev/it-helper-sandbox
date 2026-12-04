IT Helper Sandbox on Mac / на Mac  (not tested on a real Mac yet / на настоящем Mac ещё не проверено)

EN
1. Unzip. Open the Terminal app (Cmd+Space, type "Terminal", Enter).
2. Type "cd " (with a space), drag the unzipped folder into the Terminal window, press Enter.
3. Paste this line and press Enter:
     xattr -dr com.apple.quarantine . ; chmod +x START-MAC.command ; ./START-MAC.command
4. If asked "Download and install?", press Y then Enter. The first start takes a few minutes.
Next time just double-click START-MAC.command.
Without Terminal: double-click START-MAC.command, when macOS blocks it go to System Settings > Privacy & Security, scroll down, click "Open Anyway" next to START-MAC.command, confirm.

RU
1. Распакуйте. Откройте программу "Терминал" (Cmd+Пробел, введите "Терминал", Enter).
2. Введите "cd " (с пробелом), перетащите распакованную папку в окно Терминала, нажмите Enter.
3. Вставьте эту строку и нажмите Enter:
     xattr -dr com.apple.quarantine . ; chmod +x START-MAC.command ; ./START-MAC.command
4. Если спросит "Скачать и установить?", нажмите Y (или Д) и Enter. Первый запуск занимает несколько минут.
В следующий раз просто дважды щёлкните START-MAC.command.
Без Терминала: дважды щёлкните START-MAC.command, когда macOS заблокирует, откройте Системные настройки > Конфиденциальность и безопасность, прокрутите вниз, нажмите "Всё равно открыть" рядом с START-MAC.command и подтвердите.
