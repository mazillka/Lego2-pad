# Legion Go 2 (SteamOS) — настройка и проверка FrickPad

*Идея — порт [ggglide](https://github.com/IOrot/ggglide) (AutoHotkey, Windows); апстрим-проект сохраняет своё название, весь код здесь оригинальный.*

*Это рабочие заметки владельца устройства. Английская инструкция для конечного пользователя — [`INSTALL.md`](INSTALL.md).*

## 1. SSH на устройстве (разово)

В Desktop Mode, в Konsole:

    passwd                          # задать пароль пользователю deck, если не задан
    sudo systemctl enable --now sshd

Узнать IP: `ip -4 addr show wlan0 | grep inet`. С мака:

    ssh-copy-id deck@<IP>           # опционально, чтобы не вводить пароль

## 2. Деплой с мака

    GLIDE_HOST=deck@<IP> ./deploy.sh

> Если на устройстве уже установлена предыдущая версия проекта под старым
> названием — сначала выполни одноразовый ручной перенос по
> `device/MIGRATION-frickpad.md`, прежде чем запускать деплой.

## 3. Диагностика (первый запуск — обязательно)

    ssh -t deck@<IP> 'cd frickpad && sudo PYTHONPATH=. python3 -m frickpad.diag'

Смотрим:
- есть ли строка `TOUCHPAD CANDIDATE` — и чьё это имя (физический тачпад
  или виртуальное устройство InputPlumber);
- `grab check: FREE` — если `GRABBED`, тачпад держит другой процесс
  (скорее всего InputPlumber) и события к нам могут не приходить;
- статус сервиса inputplumber.

Записать образец флика (10 секунд, сделать несколько быстрых свайпов):

    ssh -t deck@<IP> 'cd frickpad && sudo PYTHONPATH=. python3 -m frickpad.diag \
        --record /dev/input/eventN --out swipe.bin --seconds 10'
    scp deck@<IP>:frickpad/swipe.bin tests/fixtures/

Файл пригодится как фикстура для тестов физики на маке.

## 4. Запуск демона

    ssh -t deck@<IP> 'cd frickpad && sudo PYTHONPATH=. python3 -m frickpad.glide'

Конфиг: скопировать `config.example.json` в `config.json`, править, запускать
с `--config config.json`. Изменение конфига = перезапуск демона (Ctrl+C, снова).

## 5. Flat-профиль акселерации (разово)

Пока демон запущен (виртуальная мышь существует):
System Settings → Mouse & Touchpad → Mouse → выбрать устройство
**frickpad virtual mouse** → Pointer acceleration profile → **Flat**.
Без этого libinput применит свою кривую и физика будет неповторяемой.

## 6. Чек-лист ручной проверки

- [ ] Быстрый флик → курсор продолжает движение и плавно затухает.
- [ ] Медленное ведение пальца и обычное отпускание → никакой инерции.
- [ ] Во время глайда коснуться тачпада → курсор останавливается мгновенно.
- [ ] Во время глайда клик кнопкой → останавливается.
- [ ] Диагональный флик летит по диагонали, не по осям.
- [ ] Одинаковый флик → примерно одинаковый пробег (повторяемость).
- [ ] Усыпить/разбудить устройство → демон сам переподхватывает тачпад
      (в логе `device lost` → `using /dev/input/eventN`).
- [ ] Второй палец на тачпаде во время жеста не даёт ложных фликов.

## 7. Тюнинг под себя

- Флики срабатывают слишком легко/тяжело → `flick_threshold` (юниты тачпада/с).
- Курсор летит слишком далеко/близко → `friction` (больше = короче пробег).
- Слишком быстро/медленно летит → `speed_scale`.

## 8. Итоги живой настройки Legion Go 2 (2026-07-30)

Всё ниже уже применено на устройстве; раздел — чтобы повторить после
переустановки/обновления SteamOS.

- **Тачпад заблокирован InputPlumber'ом намеренно**: в стоковом
  `50-legion_go_2.yaml` evdev-тачпад стоит с `blocked: true`, данные идут
  в обход evdev по hidraw. Поэтому «diag показывает GRABBED и ноль событий».
- **`/etc/inputplumber/devices.d` не замещает** одноимённый файл в
  `/usr/share` (IP 0.78.0 грузит оба) — править нужно сам стоковый файл:
  `sudo python3 device/patch-inputplumber.py` (идемпотентен, бэкап кладёт
  рядом с собой). После обновления SteamOS перезапустить его же.
- **Автозапуск демона**: `device/frickpad.service` →
  `sudo cp device/frickpad.service /etc/systemd/system/ &&
  sudo systemctl enable --now frickpad` (юнит в /etc переживает обновления).
- **Flat-профиль без GUI**: `kwriteconfig6 --file kcminputrc --group Libinput
  --group 26471 --group 26471 --group "frickpad virtual mouse"
  --key PointerAccelerationProfile 1`, затем
  `qdbus6 org.kde.KWin /KWin org.kde.KWin.reconfigure` (26471 = 0x6767,
  vendor/product нашей виртуальной мыши).
- **Геометрия тачпада**: ABS 0..1024 по обеим осям, resolution 36 юнит/мм
  (~28 мм). Подобранный конфиг задокументирован в `device/config.legion-go-2.json`
  (порог 2500 юнит/с, трение 3.0, speed_scale 0.85) — это архивный снимок
  плоского v1-конфига (см. `_comment` в самом файле), демон мигрирует такой
  файл в v2 автоматически при загрузке. Для новой установки бери
  `config.example.json`, не этот файл.

## 9. Инпут-лаг и вибрация тачпада (найдено 2026-07-30)

- Тачпад репортит ~250 Гц (p50 4.0 мс, p95 4.5 мс) — железо лага не вносит.
- Физическому тачпаду нужен flat-профиль (адаптивный «зажимает» старт):
  `kwriteconfig6 --file kcminputrc --group Libinput --group 6127 --group 25067
  --group "  Legion Controller  Touchpad" --key PointerAccelerationProfile 1`
- **Вибрация при касании и заметная доля лага — Steam Input**: в десктопе
  Steam обрабатывает контроллер своим Desktop Layout (с тачпад-хаптикой).
  Лечение: Steam → Settings → Controller → Desktop Layout → Edit → убрать
  привязки тачпада (или пустой шаблон). Выход из Steam даёт тот же эффект.
  Game Mode не затрагивается.

## 10. Game Mode (найдено 2026-07-30)

Как устроен ввод тачпада на LGo2 в gamescope и что из этого следует:

- Курсор в Game Mode ведёт **сырой evdev-тачпад** (после патча IP) — захватывать
  его нельзя, курсор исчезает (`grab_in_gamescope` оставлен выключенным).
- Параллельно Steam читает физический контроллер **по hidraw** (не блокируется
  evdev-grab'ом) — отсюда вибрация на тапы и «мерцание» указателя на Home.
  Виртуальный touchpad-таргет IP удалён патчем; остаточное мерцание на Home —
  косметика уровня Steam UI.
- Тачпад **без кликового железа**: BTN_LEFT не эмитится вообще. В десктопе
  кликает tap-to-click KDE; в gamescope его нет, поэтому демон синтезирует
  клики сам (`tap_click_in_gamescope`, тап = касание <180 мс со смещением
  <30 юнитов; тап, погасивший глайд, кликом не считается).
- Инерция в Game Mode работает так же, как в десктопе.

## 11. Деплой Decky-плагина (Phase 2)

Плагин (`plugin/`) — отдельная от демона сборка на маке (node/rollup), не
rsync'ится `deploy.sh`. Одна команда:

    GLIDE_HOST=deck@192.168.50.76 ./deploy-plugin.sh

Делает: `pnpm install && pnpm run build` в `plugin/` (в т.ч. авто-штамп версии
через `prebuild`), `rsync` курированного списка файлов (`dist/`, `main.py`,
`plugin.json`, `package.json`, `version.txt`) в `~/homebrew/plugins/frickpad/`,
`sudo systemctl restart plugin_loader`, и в конце — проверку свежести
(D-22): парсит лог `plugin_loader` на предмет `version=<строка>` и сравнивает
с только что собранной. Три исхода:

- **`DEPLOYED == BUILT (<version>)`, exit 0** — задеплоено и подтверждено;
  плагин точно перезагрузил именно этот билд, а не закешированный CEF-бандл.
- **`STALE: BUILT=... DEPLOYED=...`, exit 1** — рестарт `plugin_loader` не
  подхватил новый код (частый кейс до фикса: рестарт не отработал, либо CEF
  всё равно отдаёт старый бандл).
- **`Deployed version: NOT FOUND`, exit 1** — ни один из кандидатов на лог
  `plugin_loader` не дал строку `version=`; "не задеплоено" никогда не
  репортится как успех молча. Реальный источник лога плагин-лоадера на этой
  версии девайса не был подтверждён исследованием (RESEARCH.md Open Question
  #1) — скрипт пробует по очереди `FRICKPAD_LOG_CMD` (если задан оператором),
  затем 4 кандидатные команды. Как только на девайсе найдётся рабочая
  команда, зафиксировать её через:

      FRICKPAD_LOG_CMD='ssh deck@192.168.50.76 "journalctl --user -u plugin_loader -n 50"' \
        ./deploy-plugin.sh

`--dry-run` собирает и печатает все удалённые команды без обращения к
устройству — полезно проверить сборку на маке без девайса.

**Первый деплой может упасть на rsync** с ошибкой прав, если
`~/homebrew/plugins` на девайсе создан от root (обычно после
свежеустановленного Decky Loader). Скрипт печатает разовое лечение прямо в
сообщении об ошибке:

    ssh deck@192.168.50.76 'sudo chown -R deck:deck ~/homebrew/plugins/frickpad'

После этого повторный запуск `deploy-plugin.sh` проходит нормально.

**CEF remote debugging (порт 8081):** если для отладки фронтенда плагина
включалось удалённое CEF-debugging (`:8081`), это dev-only настройка, а не
часть штатной конфигурации устройства — выключить её по окончании итерации
над `plugin/src/`, чтобы не оставлять открытый отладочный порт на устройстве.
