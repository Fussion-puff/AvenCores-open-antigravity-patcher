Linux x64: локальный обход проверки eligibility для Antigravity CLI 1.5.21.

## Что нового

- Новый гейт `CLI_GATE_ELIG_ERR_X64_1521` для CLI 1.5.21 Linux x64 (glibc):
  вход `AuthStatus.EligibilityError` заменяется на `return nil`, поэтому экран
  `Eligibility check failed` больше не блокирует запуск.
- Старый `CLI_GATE_X64` в 1.5.21 попадает в `IneligibilityFromResult`, но
  вызывающий `handleAuthResult.func1` повторяет проверку `byte[rax+8]`, поэтому
  одного старого гейта недостаточно.
- В `test-agy/test_cli_releases.py` добавлена проверка, что новая сигнатура
  встречается ровно один раз в официальном Linux x64 1.5.21.

## Проверки

- `AGY_RELEASE_TAG=1.5.21 python -m unittest discover -s test-agy -v`: 4 теста OK
  (8 официальных архивов, patch/restore roundtrip).
- `python -m unittest discover -s tests -v`: 29 тестов OK, 1 пропущен.
- В режиме `agy -p` локальная проверка больше не блокирует запрос.

Область проверки этого изменения: **только Linux x64 (glibc) CLI 1.5.21**.
Windows, macOS и musl не проверялись; на других сборках сигнатура не совпадает.

## Ограничения

- Патч меняет только локальный экран. Сервер по-прежнему проверяет местоположение
  по IP и при недоступном регионе возвращает 403/400.
- Это source-only релиз: готовый Windows EXE не прилагается, сборка 1.4.0 остаётся
  доступной в предыдущем релизе.
- Успешный вход в Google и работа через API зависят от сервера и аккаунта.
