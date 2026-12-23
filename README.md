# Информационная система сервисного центра — K=3420

Full-stack учебный проект: FastAPI, PostgreSQL, SQLAlchemy, Alembic, JWT, HTML/CSS/JavaScript и Docker Compose.

## Вариант K=3420

- `3420 mod 6 = 0` — сервисный центр.
- `3420 mod 15 = 0` — скидка 0% при сумме строго больше 342 000 ₽.
- Отчётный период — 3420 дней.
- Фильтр суммы — 171 000–513 000 ₽ включительно.
- Чётный K — синяя тема; пользователь может редактировать собственные заявки.
- Футер: `Зачётка: 3420`.
- Демонстрационные сиды: 34 200 заявок.

## Быстрый запуск

Откройте в VS Code папку, в корне которой непосредственно лежит `compose.yaml`, затем выполните:

```powershell
docker compose up --build -d
docker compose exec app python -m backend.app.seed
```

Сиды достаточно запускать один раз для новой базы данных. Повторный запуск проверяет наличие демонстрационных данных и не дублирует уже загруженные заявки.

- Сайт: http://localhost:8000
- Swagger / REST API: http://localhost:8000/docs
- Проверка БД: http://localhost:8000/health
- Параметры варианта: http://localhost:8000/api/variant

## Демонстрационные аккаунты

- Администратор: `admin@service.local` / `Admin12345!`
- Пользователь: `user@service.local` / `User12345!`

Для локального учебного запуска используются эти демонстрационные пароли. Перед любым публичным развёртыванием замените их и `JWT_SECRET_KEY`.

## Что реализовано

- Регистрация, вход и JWT-аутентификация.
- Роли `admin` и `user`.
- Пользователь создаёт заявки и редактирует только собственные; администратор просматривает заявки и меняет статусы.
- Фильтрация заявок по сумме.
- Расчёт скидки по правилу варианта K.
- Отчёт за период K дней.
- Справочники клиентов, мастеров и услуг через API.
- 8 таблиц: `users`, `customers`, `masters`, `services`, `repair_requests`, `request_services`, `payments`, `status_history`.
- Миграции Alembic и демонстрационное заполнение базы.
- Unit- и integration-тесты в каталоге `tests`.
- GitHub Actions workflow для проверки Python-кода и тестов.

## Проверка тестов

```powershell
docker compose exec app python -m pytest -q
```

Проверка покрытия:

```powershell
docker compose exec app python -m pytest -q --cov=backend.app --cov-report=term-missing
```

Процент покрытия нужно подтвердить реальным запуском на целевой среде; наличие тестов в архиве не означает автоматически, что достигнута планка 60%.

## Git: схема веток

```powershell
git init
git branch -M main
git add .
git commit -m "Initial service center project"
git checkout -b develop
git checkout -b feature/auth-and-repair-requests
```

Если Git ещё не настроен:

```powershell
git config --global user.name "Student"
git config --global user.email "student@example.com"
```

## Остановка

```powershell
docker compose down
```

Не добавляйте `-v`, если хотите сохранить данные PostgreSQL.
