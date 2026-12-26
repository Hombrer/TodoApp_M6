# Module6 Reports

## Как развернуть проект для postgreSQL

Создать переменную окружения (если ее нет, работает с `sqlite`)
```bash
export DATABASE_URL=postgres://todoapp:todoapp@localhost:5432/todoapp
```

Запустить docker контейнер
```bash
docker compose up -d db
```

Дальше как обычно.
```bash
uv run python manage.py migrate
uv run python manage.py seed_demo
uv run python manage.py runserver
```