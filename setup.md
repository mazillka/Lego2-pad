# Legion Go 2 (SteamOS) — настройка и проверка ggglide

## 1. SSH на устройстве (разово)

В Desktop Mode, в Konsole:

    passwd                          # задать пароль пользователю deck, если не задан
    sudo systemctl enable --now sshd

Узнать IP: `ip -4 addr show wlan0 | grep inet`. С мака:

    ssh-copy-id deck@<IP>           # опционально, чтобы не вводить пароль

## 2. Деплой с мака

    GLIDE_HOST=deck@<IP> ./deploy.sh

## 3. Диагностика (первый запуск — обязательно)

    ssh -t deck@<IP> 'cd ggglide && sudo PYTHONPATH=. python3 -m ggglide.diag'

Смотрим:
- есть ли строка `TOUCHPAD CANDIDATE` — и чьё это имя (физический тачпад
  или виртуальное устройство InputPlumber);
- `grab check: FREE` — если `GRABBED`, тачпад держит другой процесс
  (скорее всего InputPlumber) и события к нам могут не приходить;
- статус сервиса inputplumber.

Записать образец флика (10 секунд, сделать несколько быстрых свайпов):

    ssh -t deck@<IP> 'cd ggglide && sudo PYTHONPATH=. python3 -m ggglide.diag \
        --record /dev/input/eventN --out swipe.bin --seconds 10'
    scp deck@<IP>:ggglide/swipe.bin tests/fixtures/

Файл пригодится как фикстура для тестов физики на маке.

## 4. Запуск демона

    ssh -t deck@<IP> 'cd ggglide && sudo PYTHONPATH=. python3 -m ggglide.glide'

Конфиг: скопировать `config.example.json` в `config.json`, править, запускать
с `--config config.json`. Изменение конфига = перезапуск демона (Ctrl+C, снова).

## 5. Flat-профиль акселерации (разово)

Пока демон запущен (виртуальная мышь существует):
System Settings → Mouse & Touchpad → Mouse → выбрать устройство
**ggglide virtual mouse** → Pointer acceleration profile → **Flat**.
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
