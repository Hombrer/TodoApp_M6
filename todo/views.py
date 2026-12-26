"""Представления модуля 5: аутентификация, права доступа, сессии.

Просмотр (список и карточка проекта) открыт всем, включая гостей.
Всё, что меняет данные, требует входа (@login_required), а дальше —
подходящей роли в конкретном проекте (todo.permissions).
"""

from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from .forms import (
    MemberAddForm,
    MemberRoleForm,
    ProjectForm,
    RegisterForm,
    SubtaskFormSet,
    TaskForm,
)
from .models import Project, ProjectMembership, Task
from .permissions import (
    DEVELOPER,
    MANAGER,
    OWNER,
    can_delete_project,
    can_delete_tasks,
    can_edit_project,
    can_manage_members,
    can_manage_tasks,
    get_project_role,
    member_users,
    require_project_role,
)

RECENT_SESSION_KEY = "recent_project_slugs"
RECENT_LIMIT = 5


class TodoLoginView(LoginView):
    """Вход: стандартный LoginView + приветствие после успешного входа.

    ?next= обрабатывает сам LoginView: чужой (внешний) адрес он не примет.
    """

    template_name = "registration/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"С возвращением, {self.request.user.username}!")
        return response


def _safe_next(request, default="/"):
    """Следующий адрес после входа/регистрации — только свой хост."""
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}
    ):
        return next_url
    return default


def register(request):
    """Регистрация нового пользователя с автологином."""
    if request.user.is_authenticated:
        return redirect("todo:project_list")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        auth_login(request, user)
        messages.success(request, f"Добро пожаловать, {user.username}!")
        return redirect(_safe_next(request, default=reverse("todo:project_list")))
    return render(
        request,
        "registration/register.html",
        {"form": form, "next": request.GET.get("next", "")},
    )


def remember_recent(request, project):
    """Положить проект в «недавние» в сессии (работает и без аккаунта).

    Сессия без регистрации: данные лежат на сервере (таблица сессий),
    в куке браузера — только ключ. Новому пользователю ничего
    устанавливать не надо, ключ появится при первом обращении.
    """
    slugs = request.session.get(RECENT_SESSION_KEY, [])
    slugs = [slug for slug in slugs if slug != project.slug]
    slugs.insert(0, project.slug)
    # Присваивание нового списка само помечает сессию как изменённую.
    request.session[RECENT_SESSION_KEY] = slugs[:RECENT_LIMIT]


def recent_projects(request):
    """Проекты из сессии в исходном порядке, битые slug'и отбрасываем."""
    slugs = request.session.get(RECENT_SESSION_KEY, [])
    if not slugs:
        return []
    by_slug = {
        project.slug: project
        for project in Project.objects.filter(slug__in=slugs)
    }
    return [by_slug[slug] for slug in slugs if slug in by_slug]


def project_list(request):
    """Список проектов с фильтром по статусу: ?status=active.

    Виден всем, включая гостей. Кнопки «Изменить»/«Удалить» в шаблоне
    зависят от роли текущего пользователя, но это только удобство:
    настоящая проверка делается во вьюхах изменения и удаления.
    """
    projects = Project.objects.select_related("owner").annotate(task_count=Count("tasks"))

    status = request.GET.get("status")
    if status in Project.Status.values:
        projects = projects.filter(status=status)

    roles = {}
    if request.user.is_authenticated:
        roles = dict(
            ProjectMembership.objects.filter(user=request.user, project__in=projects)
            .values_list("project_id", "role")
        )

    for project in projects:
        role = roles.get(project.pk)
        if role is None and project.owner_id == request.user.pk:
            role = OWNER
        project.member_role = role
        project.can_edit = can_edit_project(request.user, project)
        project.can_delete = can_delete_project(request.user, project)

    context = {
        "projects": projects,
        "statuses": Project.Status.choices,
        "current_status": status,
        "recent": recent_projects(request),
    }
    return render(request, "todo/project_list.html", context)


def project_detail(request, slug: str):
    project = get_object_or_404(Project.objects.select_related("owner"), slug=slug)
    remember_recent(request, project)
    # Без prefetch шаблон сделает по запросу на каждую задачу — это N+1.
    tasks = (
        project.tasks.filter(parent__isnull=True)
        .select_related("assignee")
        .prefetch_related("subtasks", "tags")
    )
    role_value = get_project_role(request.user, project)
    role = ProjectMembership.Role(role_value) if role_value else None
    context = {
        "project": project,
        "tasks": tasks,
        "role": role,
        "can_edit_project": can_edit_project(request.user, project),
        "can_delete_project": can_delete_project(request.user, project),
        "can_manage_members": can_manage_members(request.user, project),
        "can_manage_tasks": can_manage_tasks(request.user, project),
        "can_delete_tasks": can_delete_tasks(request.user, project),
        "members_count": project.memberships.count(),
    }
    return render(request, "todo/project_detail.html", context)


@login_required
def project_create(request):
    form = ProjectForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        project = form.save(commit=False)
        # С модуля 5 создатель всегда известен: он и есть владелец.
        project.owner = request.user
        project.save()
        form.save_m2m()
        ProjectMembership.objects.create(
            project=project,
            user=request.user,
            role=ProjectMembership.Role.OWNER,
        )
        messages.success(request, f"Проект «{project.title}» создан.")
        return redirect(project)  # PRG: Post → Redirect → Get

    return render(request, "todo/project_form.html", {"form": form, "is_new": True})


@login_required
def project_update(request, slug: str):
    project = get_object_or_404(Project, slug=slug)
    require_project_role(request.user, project, OWNER, MANAGER)
    form = ProjectForm(request.POST or None, instance=project)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Изменения сохранены.")
        return redirect(project)

    return render(request, "todo/project_form.html", {"form": form, "project": project, "is_new": False})


@login_required
def project_delete(request, slug: str):
    project = get_object_or_404(Project, slug=slug)
    require_project_role(request.user, project, OWNER)
    if request.method == "POST":
        title = project.title
        project.delete()
        messages.warning(request, f"Проект «{title}» удалён вместе со всеми задачами.")
        return redirect("todo:project_list")

    return render(request, "todo/confirm_delete.html", {"project": project})


@login_required
def task_create(request, slug: str):
    project = get_object_or_404(Project, slug=slug)
    require_project_role(request.user, project, OWNER, MANAGER, DEVELOPER)
    members = member_users(project)
    form = TaskForm(
        request.POST or None,
        initial={"project": project},
        member_users=members,
    )

    if request.method == "POST":
        form = TaskForm(request.POST, member_users=members)
        if form.is_valid():
            task = form.save(commit=False)
            task.project = project
            task.parent = None
            formset = SubtaskFormSet(
                request.POST,
                instance=task,
                form_kwargs={"parent": task, "member_users": members},
            )
            if formset.is_valid():
                task.save()
                form.save_m2m()
                formset.save()
                messages.success(request, f"Задача «{task.title}» добавлена.")
                return redirect(project)
        else:
            # Formset всё равно нужно показать, чтобы не потерять введённые данные.
            formset = SubtaskFormSet(
                request.POST,
                form_kwargs={"parent": Task(project=project), "member_users": members},
            )
    else:
        formset = SubtaskFormSet(
            form_kwargs={"parent": Task(project=project), "member_users": members}
        )

    context = {"form": form, "formset": formset, "project": project, "is_new": True}
    return render(request, "todo/task_form.html", context)


@login_required
def task_update(request, pk: int):
    task = get_object_or_404(Task.objects.select_related("project"), pk=pk)
    require_project_role(request.user, task.project, OWNER, MANAGER, DEVELOPER)
    members = member_users(task.project)
    form = TaskForm(request.POST or None, instance=task, member_users=members)
    formset = SubtaskFormSet(
        request.POST or None,
        instance=task,
        form_kwargs={"parent": task, "member_users": members},
    )

    if request.method == "POST" and form.is_valid() and formset.is_valid():
        task = form.save()
        formset.save()
        messages.success(request, "Задача обновлена.")
        return redirect(task.project)

    context = {"form": form, "formset": formset, "task": task, "project": task.project, "is_new": False}
    return render(request, "todo/task_form.html", context)


@login_required
def task_delete(request, pk: int):
    task = get_object_or_404(Task.objects.select_related("project"), pk=pk)
    require_project_role(request.user, task.project, OWNER, MANAGER)
    if request.method == "POST":
        project = task.project
        task.delete()
        messages.warning(request, f"Задача «{task.title}» удалена.")
        return redirect(project)

    return render(request, "todo/confirm_delete.html", {"task": task, "project": task.project})


@login_required
def task_toggle(request, pk: int):
    """Быстрое закрытие/переоткрытие задачи. Только POST — это меняет данные."""
    task = get_object_or_404(Task, pk=pk)
    require_project_role(request.user, task.project, OWNER, MANAGER, DEVELOPER)
    if request.method == "POST":
        if task.status == Task.Status.DONE:
            task.status = Task.Status.TODO
            task.completed_at = None
            messages.info(request, f"Задача «{task.title}» снова в работе.")
        else:
            task.status = Task.Status.DONE
            task.completed_at = timezone.now()
            messages.success(request, f"Задача «{task.title}» закрыта.")
        task.save(update_fields=["status", "completed_at", "updated_at"])
    return redirect(task.project)


# --- Участники проекта: только владелец ---


def _members_context(project, add_form=None):
    memberships = project.memberships.select_related("user").order_by("user__username")
    rows = [
        (membership, MemberRoleForm(initial={"role": membership.role}))
        for membership in memberships
    ]
    return {
        "project": project,
        "member_rows": rows,
        "add_form": add_form or MemberAddForm(project=project),
    }


@login_required
def project_members(request, slug: str):
    project = get_object_or_404(Project.objects.select_related("owner"), slug=slug)
    require_project_role(request.user, project, OWNER)
    return render(request, "todo/project_members.html", _members_context(project))


@login_required
def project_member_add(request, slug: str):
    project = get_object_or_404(Project, slug=slug)
    require_project_role(request.user, project, OWNER)
    if request.method == "POST":
        form = MemberAddForm(request.POST, project=project)
        if form.is_valid():
            membership = ProjectMembership.objects.create(
                project=project,
                user=form.cleaned_data["user"],
                role=form.cleaned_data["role"],
            )
            messages.success(
                request,
                f"{membership.user.username} добавлен(а) в проект с ролью "
                f"«{membership.get_role_display()}».",
            )
            return redirect("todo:project_members", slug=project.slug)
        return render(
            request,
            "todo/project_members.html",
            _members_context(project, add_form=form),
        )
    return redirect("todo:project_members", slug=project.slug)


@login_required
def project_member_role(request, slug: str, pk: int):
    project = get_object_or_404(Project, slug=slug)
    require_project_role(request.user, project, OWNER)
    membership = get_object_or_404(
        ProjectMembership, pk=pk, project=project
    )
    if membership.role == OWNER or membership.user_id == project.owner_id:
        messages.error(request, "Роль владельца проекта изменить нельзя.")
        return redirect("todo:project_members", slug=project.slug)
    if request.method == "POST":
        form = MemberRoleForm(request.POST)
        if form.is_valid():
            membership.role = form.cleaned_data["role"]
            membership.save(update_fields=["role"])
            messages.success(
                request,
                f"Роль {membership.user.username}: "
                f"«{membership.get_role_display()}».",
            )
    return redirect("todo:project_members", slug=project.slug)


@login_required
def project_member_remove(request, slug: str, pk: int):
    project = get_object_or_404(Project, slug=slug)
    require_project_role(request.user, project, OWNER)
    membership = get_object_or_404(
        ProjectMembership, pk=pk, project=project
    )
    if membership.role == OWNER or membership.user_id == project.owner_id:
        messages.error(request, "Владельца проекта удалить нельзя.")
        return redirect("todo:project_members", slug=project.slug)
    if request.method == "POST":
        username = membership.user.username
        membership.delete()
        messages.warning(request, f"{username} удалён(а) из проекта.")
    return redirect("todo:project_members", slug=project.slug)
