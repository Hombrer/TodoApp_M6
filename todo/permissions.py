"""Объектные права доступа к проектам (модуль 5).

Здесь вся логика «кто что может делать в этом проекте». Вьюхи только
спрашивают: ``can_edit_project(user, project)`` — и получают ответ.
Скрывать кнопки в шаблонах недостаточно: проверку надо делать на сервере,
иначе запрос можно отправить вручную через curl/Postman.

Роли задаёт ProjectMembership. Суперпользователь сайта (!) обходит
проверки приложения: у него своя зона ответственности — админка Django.
"""

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db.models import Q

from .models import ProjectMembership

User = get_user_model()

OWNER = ProjectMembership.Role.OWNER
MANAGER = ProjectMembership.Role.MANAGER
DEVELOPER = ProjectMembership.Role.DEVELOPER
VIEWER = ProjectMembership.Role.VIEWER


def get_project_role(user, project):
    """Роль пользователя в проекте или None, если он не участник.

    Запасной вариант: если пользователь — владелец проекта (поле
    ``Project.owner``), но строки membership нет (данные, созданные
    до модуля 5), ролью считаем OWNER.
    """
    if not getattr(user, "is_authenticated", False):
        return None
    if project.owner_id == user.pk:
        return OWNER
    membership = (
        ProjectMembership.objects.filter(project=project, user=user)
        .values_list("role", flat=True)
        .first()
    )
    return membership


def member_users(project):
    """Пользователи, которым можно назначать задачи этого проекта.

    Только участники (и владелец) — постороннему пользователю задачу
    назначить нельзя, даже если его имя есть в выпадающем списке формы.
    """
    return User.objects.filter(
        Q(memberships__project=project) | Q(pk=project.owner_id)
    ).order_by("username").distinct()


def _allowed(user, project, *roles):
    if getattr(user, "is_superuser", False):
        return True
    return get_project_role(user, project) in roles


def can_edit_project(user, project):
    return _allowed(user, project, OWNER, MANAGER)


def can_delete_project(user, project):
    return _allowed(user, project, OWNER)


def can_manage_members(user, project):
    return _allowed(user, project, OWNER)


def can_manage_tasks(user, project):
    """Создавать и менять задачи может любой рабочий участник."""
    return _allowed(user, project, OWNER, MANAGER, DEVELOPER)


def can_delete_tasks(user, project):
    return _allowed(user, project, OWNER, MANAGER)


def require_project_role(user, project, *roles):
    """Пропустить, если роль подходит, иначе — 403 PermissionDenied."""
    if getattr(user, "is_superuser", False):
        return
    if get_project_role(user, project) not in roles:
        raise PermissionDenied("Недостаточно прав для этого действия.")
