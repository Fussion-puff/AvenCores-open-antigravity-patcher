Linux x64: локальный обход проверки eligibility для Antigravity CLI 1.5.21.

## Скачать и запустить

- **Linux:** скачайте `Open_AG_Patcher_Linux-1.4.01-x64-source.tar.gz` ниже.
  Это пакет исходников со скриптом запуска, требуется Python 3.10+ с модулем venv.
- **Windows GUI:** EXE и ZIP версии 1.4.0 остаются в
  [релизе для Windows](https://github.com/Tupopika228/AvenCores-open-antigravity-patcher/releases/tag/v1.4.0).

Распакуйте Linux-архив, закройте CLI, откройте терминал в распакованной папке
и выполните `./patch-cli.sh` (либо `bash patch-cli.sh`). При первом запуске
скрипт создаст `.venv-linux` и скачает зависимость `packaging` из PyPI.
В меню выберите **PATCH → 3: Antigravity CLI (agy) patch**. Для отката:
**RESTORE → 7: Antigravity CLI**. Если бинарник не найден, задайте путь через меню.
В архиве приложены подробная инструкция, лицензия и исходники принятого изменения.
Контрольная сумма архива находится в `SHA256SUMS-Linux.txt`.

## Что нового

- Новый гейт `CLI_GATE_ELIG_ERR_X64_1521` для CLI 1.5.21 Linux x64 (glibc):
  вход `AuthStatus.EligibilityError` заменяется на `return nil`, поэтому экран
  `Eligibility check failed` больше не блокирует запуск.
- Старый `CLI_GATE_X64` в 1.5.21 попадает в `IneligibilityFromResult`, но
  вызывающий `handleAuthResult.func1` повторяет проверку `byte[rax+8]`, поэтому
  одного старого гейта недостаточно.
- В `test-agy/test_cli_releases.py` добавлена проверка, что новая сигнатура
  встречается ровно один раз в официальном Linux x64 1.5.21.

## Проверки автора изменения

- `AGY_RELEASE_TAG=1.5.21 python -m unittest discover -s test-agy -v`: 4 теста OK
  (8 официальных архивов, patch/restore roundtrip).
- `python -m unittest discover -s tests -v`: 29 тестов OK, 1 пропущен.
- В режиме `agy -p` локальная проверка больше не блокирует запрос.

Эти результаты сообщил [Fussion-puff](https://github.com/Fussion-puff), автор
[принятого PR #1](https://github.com/Tupopika228/AvenCores-open-antigravity-patcher/pull/1).
При подготовке этого пакета сам патч повторно не тестировался.

Область проверки этого изменения: **только Linux x64 (glibc) CLI 1.5.21**.
Windows, macOS и musl не проверялись; на других сборках сигнатура не совпадает.

## Ограничения

- Патч меняет только локальный экран. Сервер по-прежнему проверяет местоположение
  по IP и при недоступном регионе возвращает 403/400.
- В Linux-пакете нет встроенного Python; нужны Python 3.10+, модуль venv и интернет
  для первой установки зависимости. На Ubuntu/Debian: `sudo apt install python3 python3-venv`.
- Проверенная поддержка IDE на Linux этим CLI-исправлением не заявляется.
- Успешный вход в Google и работа через API зависят от сервера и аккаунта.
