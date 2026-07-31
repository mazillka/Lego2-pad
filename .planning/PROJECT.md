# FrickPad — инерция тачпада для Legion Go 2

## What This Is

FrickPad даёт тачпаду Lenovo Legion Go 2 на SteamOS инерцию курсора «как на макбуке»: флик пальцем — курсор продолжает лететь с плавным затуханием; касание — мгновенно останавливается. Состоит из системного демона (чистый Python, evdev/uinput) и — в текущей вехе — Decky Loader-плагина для управления из игрового оверлея. Порт идеи IOrot/ggglide (Windows AutoHotkey) для одного пользователя-владельца устройства.

## Core Value

Флик по тачпаду ощущается предсказуемо и повторяемо — физика инерции работает в десктопе и Game Mode и настраивается с самого девайса без SSH.

## Requirements

### Validated

- ✓ Демон инерции: детект флика по сырому evdev-потоку, глайд через uinput-мышь, отмена касанием/кликом/скроллом — работает на девайсе (десктоп + Game Mode)
- ✓ Тап-в-клик в gamescope (у тачпада нет кликового железа; в десктопе кликает KDE)
- ✓ Автозапуск демона (systemd-юнит в /etc), автоподхват тачпада после сна/пересоздания
- ✓ Патч InputPlumber (разблокировка evdev-тачпада + удаление touchpad-таргета), идемпотентный скрипт для повтора после обновлений SteamOS
- ✓ Диагностика: diag.py (список устройств, grab-проба, запись потока)
- ✓ Деплой одной командой (deploy.sh, rsync по SSH)

- ✓ SIGHUP-reload: демон перечитывает конфиг на лету, без рестарта — Phase 1
- ✓ Параметр физики `curve` (0..1) с сохранением длины пробега — Phase 1
- ✓ Пресеты в демоне (default + 3 custom) и авто-переключение по режиму — Phase 1
- ✓ Миграция конфига v1 → v2 без потери настроек — Phase 1
- ✓ Decky-бэкенд (root): get_state / toggle_service / save_config+SIGHUP — Phase 2
- ✓ Decky-фронтенд: тумблер, пресеты, живые слайдеры, авто-режим, advanced — Phase 3
- ✓ Деплой плагина одной командой (deploy-plugin.sh, staleness-гейт) — Phase 2
- ✓ Дистрибуция: sideload-ZIP (frickpad.zip), one-press установка/удаление демона из root-бэкенда, детект и одно-теп ремонт InputPlumber-блока, эвристика выбора тачпада, INSTALL.md — Phase 4 (проверено на девайсе 2026-07-31)

- ✓ Первый GitHub Release: v1.0.0 — CI собрал и опубликовал frickpad.zip; холодная установка с Releases-страницы проверена на девайсе — Phase 4 (2026-07-31)

### Active

*(пусто — веха v1.0 закрыта)*

### Out of Scope

- Публикация в Decky store — сначала пожить с плагином самим
- Ease-in (разгон после отрыва пальца) — ломает физику инерции; скорость старта регулирует speed_scale
- Правый/двухпальцевый тап-клик, скролл-жесты — не нужны для core value, усложняют трекер
- Инерция для других устройств (мыши, другие тачпады) — устройство одно, YAGNI
- Game Mode EVIOCGRAB-захват тачпада — экспериментально проверено: gamescope сам ведёт курсор от raw evdev, захват убивает указатель (флаг grab_in_gamescope оставлен выключенным)
- Устранение мерцания иконки курсора на Home-экране Steam — источник в hidraw-канале Steam Input, ниже evdev не достать

## Current State

**Shipped v1.0 (2026-07-31).** Systemd-демон (чистый stdlib Python, 270 pytest) + Decky-плагин FrickPad (root-бэкенд, React QAM-панель, 38 node:test) + дистрибуция: GitHub Release v1.0.0 с sideload-ZIP, one-press установка/удаление демона, детект и одно-теп ремонт InputPlumber-блока после обновлений SteamOS. Полный путь «незнакомец ставит FrickPad без SSH и пароля» проверен вхолодную на живом девайсе. ~30k строк, 189 коммитов, 2 дня.

Tech debt (9 minor items): см. milestones/v1.0-MILESTONE-AUDIT.md.

## Next Milestone Goals

Не выбраны — запустить `/gsd-new-milestone`. Кандидаты из отложенного:

- Update path: индикатор «доступна новая версия» / самообновление (sideload-плагины не обновляются сами)
- Panel device picker (dropdown устройств → device_filter) — если появятся не-Legion пользователи
- Decky store submission — tier-3, если ZIP приживётся
- Мелкий техдолг из аудита (Info-находки ревью, Node 20 CI-warnings, doc-drift в архивных требованиях)

## Context

Однодневный (2026-07-30) путь от пустой папки до рабочей системы. Вся механика демона написана, отревьюена (SDD: per-task ревью + финальное) и проверена на живом девайсе. Ключевые знания об устройстве задокументированы в setup.md §8–10:

- Тачпад: ABS 0..1024, ~250 Гц, без кликовой кнопки; InputPlumber в стоке блокирует его evdev намеренно (данные идут по hidraw)
- `/etc/inputplumber/devices.d` НЕ замещает одноимённые конфиги в /usr/share (IP 0.78.0 грузит оба) — патчится стоковый файл
- Steam читает контроллер по hidraw параллельно всем evdev-потокам
- Decky Loader v3.2.8-pre1 установлен, 10 плагинов (есть с чем сверять конвенции)
- Девайс: ssh deck@192.168.50.76 (ключ установлен, sudo-пароль <redacted>)

Дизайн-спека текущей вехи утверждена: docs/superpowers/specs/2026-07-30-decky-plugin-design.md. Предыдущие спеки/планы — в docs/superpowers/.

Отложенный техдолг (из финального ревью): identity-guard в OSError-ветке Glider, инъекционный шов для тестов Glider, фикстура swipe.bin.

## Constraints

- **Tech stack**: демон — только stdlib Python ≥3.10 — на SteamOS нет pip-зависимостей и компилятора
- **Совместимость**: плагин против Decky Loader v3.2.8 (@decky/ui, @decky/api); бэкенд с флагом root
- **Архитектура**: плагин — тонкий пульт; демон самодостаточен (systemd), работает без Decky — инерция не должна умирать вместе с оверлеем
- **Тестируемость**: физика и логика конфига тестируются pytest на маке без девайса; устройство-зависимое — вручную по чек-листу
- **Деплой**: только rsync/ssh на deck@192.168.50.76; изменения в /usr/share слетают при обновлении SteamOS (повтор патча задокументирован)

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Чистый Python + stdlib вместо python-evdev/Rust | Нет C-расширений на immutable SteamOS; мгновенная итерация по SSH | ✓ Good |
| Сначала standalone-демон, Decky потом | Доказать физику до вложений в UI | ✓ Good |
| Плагин = тонкий пульт к systemd-демону (SIGHUP + JSON) | Демон живёт без Decky; минимум машинерии | ✓ Good — демон пережил удаление плагина на девайсе (Check 10) |
| Пресеты и авто-режим в демоне, не в плагине | Работает даже при закрытом оверлее | ✓ Good |
| Патч стокового yaml InputPlumber (не /etc-оверрайд) | devices.d не замещает; проверено экспериментально | ✓ Good |
| Тап-клик синтезирует демон только в gamescope | В десктопе кликает KDE — дублирование недопустимо | ✓ Good |
| curve вместо ease-in/ease-out пары | Ease-in физически бессмыслен для инерции | ✓ Good |
| Payload демона внутри плагин-ZIP, установка = локальная копия (D-45/D-46) | Версии плагина и демона не могут разъехаться; установка офлайн, без пароля | ✓ Good — Check 4 |
| Uninstall = полный wipe; Decky-хук _uninstall = no-op (D-49/D-50) | Обновление плагина не убивает демон; явный выход через кнопку | ✓ Good — Checks 9/10 |
| Display-имя FrickPad, лог-путь от имени папки (D-58) | Ресёрч показал: миграция дир на девайсе не нужна | ✓ Good — Check 1 |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-07-31 after v1.0 milestone*
