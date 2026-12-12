# SpecFlow

Нативное Android-приложение для командной работы над Markdown-спецификациями. Аналитик предлагает изменение, ревьюер проверяет diff, разработчик получает утверждённую версию и может сохранить контекст для AI-агента.

<img src="demo/screenshots/04-review.png" alt="Согласование спецификации в Android-приложении" width="300">

## Локальный запуск

Нужны Docker с Compose v2, Python 3 для подготовки окружения, JDK 17 или 21 и Android SDK с платформой 35. Приложение поддерживает Android 8.0 (API 26) и выше. Проверенная конфигурация эмулятора — Pixel 5, Android 15, API 35. На ARM Mac используйте образ arm64-v8a, на Intel — x86_64.

1. Из корня проекта создайте локальные секреты и поднимите сервер.

   ```sh
   python3 scripts/init_env.py
   docker compose up -d --build
   curl --fail http://127.0.0.1:8000/health
   ```

   Первая команда нужна один раз. PostgreSQL сохраняет данные в именованном томе. API применяет миграции при старте. Если первый запрос опередил запуск, дождитесь сообщения Uvicorn в `docker compose logs api` и повторите. Интерактивное описание API доступно по адресу [localhost:8000/docs](http://127.0.0.1:8000/docs).

2. Для демонстрации создайте данные в запущенном API.

   ```sh
   python3 scripts/demo.py
   ```

   Скрипт проходит реальный цикл согласования, проверяет параллельную публикацию и создаёт независимую команду из четырёх участников. Путь к локальному JSON с логинами и паролями появится в терминале. Файл доступен владельцу и исключён из Git. Каждый повтор создаёт новую команду. Для пустой базы начните с регистрации на экране входа.

3. Откройте каталог `android/` в Android Studio. В SDK Manager установите Platform 35, Build Tools 35.0.0, Platform Tools и Emulator. Создайте устройство API 35 в Device Manager, запустите его и нажмите Run у модуля `app`. Для запуска эмулятора из терминала выполните `$ANDROID_HOME/emulator/emulator -list-avds`, затем `$ANDROID_HOME/emulator/emulator -avd ИМЯ_УСТРОЙСТВА`. Для установки APK в другом терминале укажите `JAVA_HOME`, `ANDROID_HOME` и добавьте `$ANDROID_HOME/platform-tools` в PATH.

   ```sh
   cd android
   ./gradlew :app:installDebug
   adb shell am start -n dev.specflow.mobile/.MainActivity
   ```

   Debug-клиент обращается к хосту эмулятора через `http://10.0.2.2:8000`. Для этой конфигурации оставьте API_PORT=8000. На физическом устройстве для release-сборки укажите свой доступный HTTPS origin через `-PspecflowApiUrl=https://specflow.example.org` и настройте подпись APK по принятой в команде процедуре. Bearer-токен живёт в памяти процесса до выхода или истечения срока в 12 часов.

4. Войдите как Reviewer. Откройте «Входящие» и назначенный запрос. После утверждения войдите как Analyst, откройте вкладку «Ревью» той же спецификации и опубликуйте версию. Под Developer откройте уведомление и сохраните экспорт через системный диалог Android.

Для остановки локальных сервисов выполните `docker compose stop`. Для следующего запуска достаточно `docker compose up -d`.

## Стек и структура

| Компонент | Реализация |
|---|---|
| Android | Kotlin 2.1.20, Jetpack Compose BOM 2025.04.01, Material 3, Markwon 4.6.2, Android Gradle Plugin 8.9.2, Gradle Wrapper 8.14.1 |
| Backend | Python 3.11, FastAPI 0.116.1, Pydantic 2.11.7, SQLAlchemy 2.0.43, Alembic 1.16.5, psycopg 3.2.9 |
| Хранилище | PostgreSQL 16 в Compose; отдельная SQLite на каждый функциональный тест |
| Проверки | Pytest 8.4.1, JUnit 4.13.2, HTTP-приёмка на PostgreSQL, проверка UI на эмуляторе |

`backend/app/api` принимает HTTP-команды, `repositories` проверяет доступ к данным, `services` выполняет переходы ревью, `domain` содержит модели и сравнение текстов, `infrastructure` управляет БД и авторизацией. В Android `WorkspaceModel` хранит состояние экрана и навигацию, `Api` отвечает за транспорт. Экраны используют общие компоненты из `Design.kt`.

## Проверки

Из корня проекта на macOS или Linux:

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-test.txt
(cd backend && ../.venv/bin/python -m pytest -q)
(cd android && ./gradlew :app:testDebugUnitTest :app:assembleDebug)
```

Собранный файл находится в `android/app/build/outputs/apk/debug/app-debug.apk`. Для проверки блокировок именно в PostgreSQL выполните `python3 scripts/demo.py` при запущенном Compose. Два потока пробуют опубликовать разные утверждённые запросы с одной базой. Ожидаются один HTTP 200, один HTTP 409 и прирост номера версии на единицу.

## Подготовка к защите

- [Спецификация](docs/specification.md) и [сценарии ручной приёмки](docs/acceptance.md).
- [Архитектура, ER-диаграмма и разбор публикации](docs/architecture.md).
- [Отчёт проверок и снимки экрана](demo/test-summary.md).
- [Соответствие критериям курса](docs/compliance-review.md) и [журнал использования ИИ](docs/ai-usage.md).

Экспорт JSON распознаёт Markdown-разделы «Требования», «Ограничения» и «Критерии приёмки», а также их английские названия. Полный исходный Markdown входит в JSON и ZIP. Для показа изменения на защите добавьте новое допустимое название раздела в `domain/content.py`, расширьте `test_structured_context` своим примером и выполните `pytest -q -k structured_context` из backend.
