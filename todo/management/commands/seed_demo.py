"""Наполнение базы демонстрационными данными: uv run python manage.py seed_demo."""

import datetime as dt

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.utils.text import slugify

from todo.forms import russian_slugify
from todo.models import Comment, Project, ProjectMembership, Tag, Task


class Command(BaseCommand):
    help = "Создаёт демо-данные TodoApp: пользователей, проекты, задачи и метки."

    def handle(self, *args, **options):
        User = get_user_model()
        admin, created = User.objects.get_or_create(
            username="admin",
            defaults={"email": "admin@example.com", "is_staff": True, "is_superuser": True},
        )
        if created:
            admin.set_password("admin12345")
            admin.save()
            self.stdout.write(self.style.SUCCESS("Создан пользователь admin / admin12345"))

        dev, created = User.objects.get_or_create(
            username="dev",
            defaults={"email": "dev@example.com", "first_name": "Анна", "last_name": "Смирнова"},
        )
        if created:
            dev.set_password("dev12345")
            dev.save()

        viewer, created = User.objects.get_or_create(
            username="viewer",
            defaults={"email": "viewer@example.com"},
        )
        if created:
            viewer.set_password("viewer12345")
            viewer.save()
            self.stdout.write(self.style.SUCCESS("Создан пользователь viewer / viewer12345 (наблюдатель)"))

        outsider, created = User.objects.get_or_create(
            username="outsider",
            defaults={"email": "outsider@example.com"},
        )
        if created:
            outsider.set_password("outsider12345")
            outsider.save()
            self.stdout.write(self.style.SUCCESS("Создан пользователь outsider / outsider12345 (без участия в проектах)"))

        today = timezone.localdate()
        tags = {}
        for name in ("backend", "frontend", "bug", "docs", "design"):
            tags[name], _ = Tag.objects.get_or_create(name=name, defaults={"slug": slugify(name)})

        projects_data = [
            {
                "title": "Личный кабинет",
                "status": Project.Status.ACTIVE,
                "deadline_offset": 30,
                "description": "Перевод личного кабинета на Django 6.1.",
                "members": [
                    ("dev", ProjectMembership.Role.DEVELOPER),
                    ("viewer", ProjectMembership.Role.VIEWER),
                ],
                "tasks": [
                    {
                        "title": "Спроектировать модели",
                        "status": Task.Status.DONE,
                        "priority": Task.Priority.HIGH,
                        "assignee": admin,
                        "hours": 4,
                        "due_offset": -10,
                        "tags": ["backend", "docs"],
                        "comment": "Модели готовы, можно переходить к формам.",
                    },
                    {
                        "title": "Форма редактирования профиля",
                        "status": Task.Status.IN_PROGRESS,
                        "priority": Task.Priority.CRITICAL,
                        "assignee": dev,
                        "hours": 6,
                        "due_offset": -2,
                        "tags": ["backend", "frontend"],
                        "comment": "Осталось связать форму с шаблоном профиля.",
                    },
                    {
                        "title": "Валидация телефона",
                        "status": Task.Status.TODO,
                        "priority": Task.Priority.NORMAL,
                        "assignee": None,
                        "hours": 2,
                        "due_offset": 5,
                        "tags": ["bug"],
                        "comment": "Нужен номер в формате +7XXXXXXXXXX.",
                    },
                    {
                        "title": "Сброс пароля",
                        "status": Task.Status.TODO,
                        "priority": Task.Priority.HIGH,
                        "assignee": dev,
                        "hours": 3,
                        "due_offset": 10,
                        "tags": ["backend"],
                        "comment": "Используем стандартные вьюхи Django.",
                    },
                    {
                        "title": "Уведомления по email",
                        "status": Task.Status.REVIEW,
                        "priority": Task.Priority.NORMAL,
                        "assignee": admin,
                        "hours": 5,
                        "due_offset": 14,
                        "tags": ["backend", "frontend"],
                        "comment": "Проверить шаблон письма на русском.",
                    },
                    {
                        "title": "Загрузка аватара",
                        "status": Task.Status.TODO,
                        "priority": Task.Priority.LOW,
                        "assignee": dev,
                        "hours": 2,
                        "due_offset": 9,
                        "tags": ["frontend"],
                        "parent_title": "Форма редактирования профиля",
                    },
                ],
            },
            {
                "title": "Внутренний портал",
                "status": Project.Status.PLANNED,
                "deadline_offset": 60,
                "description": "Портал для заявок сотрудников.",
                "members": [
                    ("dev", ProjectMembership.Role.DEVELOPER),
                ],
                "tasks": [
                    {
                        "title": "Согласовать объём",
                        "status": Task.Status.TODO,
                        "priority": Task.Priority.HIGH,
                        "assignee": admin,
                        "hours": 3,
                        "due_offset": 7,
                        "tags": ["docs"],
                        "comment": "Собираем требования у руководителей отделов.",
                    },
                    {
                        "title": "Прототип канбана",
                        "status": Task.Status.TODO,
                        "priority": Task.Priority.LOW,
                        "assignee": None,
                        "hours": 8,
                        "due_offset": 21,
                        "tags": ["design", "frontend"],
                    },
                    {
                        "title": "Схема данных заявок",
                        "status": Task.Status.TODO,
                        "priority": Task.Priority.NORMAL,
                        "assignee": dev,
                        "hours": 4,
                        "due_offset": -3,
                        "tags": ["backend", "docs"],
                        "comment": "Срок уже прошёл — проверьте приоритет.",
                    },
                    {
                        "title": "Настроить CI",
                        "status": Task.Status.TODO,
                        "priority": Task.Priority.NORMAL,
                        "assignee": None,
                        "hours": 2,
                        "due_offset": 30,
                        "tags": ["docs"],
                    },
                ],
            },
            {
                "title": "Мобильное приложение",
                "status": Project.Status.ON_HOLD,
                "deadline_offset": -5,
                "description": "Экспериментальный клиент для iOS и Android.",
                "members": [
                    ("dev", ProjectMembership.Role.DEVELOPER),
                ],
                "tasks": [
                    {
                        "title": "Выбрать стек",
                        "status": Task.Status.DONE,
                        "priority": Task.Priority.HIGH,
                        "assignee": admin,
                        "hours": 2,
                        "due_offset": -20,
                        "tags": ["docs"],
                        "comment": "Остановились на нативном клиенте и REST API.",
                    },
                    {
                        "title": "Прототип экрана входа",
                        "status": Task.Status.IN_PROGRESS,
                        "priority": Task.Priority.CRITICAL,
                        "assignee": dev,
                        "hours": 5,
                        "due_offset": 3,
                        "tags": ["design", "frontend"],
                        "comment": "Макет почти готов.",
                    },
                    {
                        "title": "API авторизации",
                        "status": Task.Status.TODO,
                        "priority": Task.Priority.HIGH,
                        "assignee": dev,
                        "hours": 4,
                        "due_offset": -1,
                        "tags": ["backend"],
                    },
                ],
            },
        ]

        for project_data in projects_data:
            project, _ = Project.objects.get_or_create(
                slug=russian_slugify(project_data["title"]),
                defaults={
                    "title": project_data["title"],
                    "description": project_data["description"],
                    "status": project_data["status"],
                    "deadline": today + dt.timedelta(days=project_data["deadline_offset"]),
                    "owner": admin,
                },
            )
            ProjectMembership.objects.get_or_create(
                project=project, user=admin, defaults={"role": ProjectMembership.Role.OWNER}
            )
            for username, role in project_data["members"]:
                member, _ = User.objects.get_or_create(username=username)
                ProjectMembership.objects.get_or_create(
                    project=project, user=member, defaults={"role": role}
                )

            created_tasks = {}
            for task_data in project_data["tasks"]:
                due_date = today + dt.timedelta(days=task_data["due_offset"])
                parent = created_tasks.get(task_data.get("parent_title"))
                task, _ = Task.objects.get_or_create(
                    project=project,
                    title=task_data["title"],
                    defaults={
                        "status": task_data["status"],
                        "priority": task_data["priority"],
                        "assignee": task_data["assignee"],
                        "estimated_hours": task_data["hours"],
                        "due_date": due_date,
                        "completed_at": (
                            timezone.now()
                            if task_data["status"] == Task.Status.DONE
                            else None
                        ),
                        "parent": parent,
                        "description": f"Подробности по задаче «{task_data['title']}» обсуждаем в комментариях.",
                    },
                )
                task.tags.set([tags[name] for name in task_data["tags"]])
                created_tasks[task.title] = task
                if task_data.get("comment") and not Comment.objects.filter(task=task).exists():
                    Comment.objects.create(
                        task=task,
                        author=admin,
                        text=task_data["comment"],
                    )

        self.stdout.write(
            self.style.SUCCESS(
                f"Демо-данные готовы: {Project.objects.count()} проекта(ов), "
                f"{Task.objects.count()} задач, {Tag.objects.count()} меток."
            )
        )
