"""Тесты модуля 4: формы, представления, PRG."""

import datetime as dt

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import ProjectForm, TaskForm
from .models import Project, ProjectMembership, Task

User = get_user_model()


class ProjectFormTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("tester", password="secret12345")

    def test_slug_is_generated_from_title(self):
        form = ProjectForm(
            data={"title": "Новый проект", "status": Project.Status.PLANNED, "slug": "", "description": ""}
        )
        self.assertTrue(form.is_valid(), form.errors)
        project = form.save(commit=False)
        project.owner = self.user
        project.save()
        self.assertEqual(project.slug, "novyy-proekt")

    def test_past_deadline_is_rejected_for_new_project(self):
        yesterday = timezone.localdate() - dt.timedelta(days=1)
        form = ProjectForm(data={"title": "Старый", "status": Project.Status.PLANNED, "deadline": yesterday})
        self.assertFalse(form.is_valid())
        self.assertIn("deadline", form.errors)

    def test_active_project_requires_deadline(self):
        form = ProjectForm(data={"title": "Без даты", "status": Project.Status.ACTIVE, "deadline": ""})
        self.assertFalse(form.is_valid())
        self.assertIn("дедлайн", str(form.non_field_errors()).lower())

    def test_valid_project_is_saved(self):
        form = ProjectForm(
            data={
                "title": "Портал",
                "slug": "portal",
                "status": Project.Status.PLANNED,
                "deadline": timezone.localdate() + dt.timedelta(days=10),
                "description": "Описание",
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        project = form.save(commit=False)
        project.owner = self.user
        project.save()
        self.assertEqual(Project.objects.count(), 1)


class TaskFormTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("dev", password="secret12345")
        self.project = Project.objects.create(
            title="Проект", slug="project", owner=self.user,
            deadline=timezone.localdate() + dt.timedelta(days=20),
        )

    def task_data(self, **overrides):
        data = {
            "project": self.project.pk,
            "title": "Задача",
            "status": Task.Status.TODO,
            "priority": Task.Priority.NORMAL,
            "assignee": self.user.pk,
            "estimated_hours": "2.0",
            "due_date": "",
            "description": "",
        }
        data.update(overrides)
        return data

    def test_duplicate_title_in_project_is_rejected(self):
        Task.objects.create(project=self.project, title="Задача")
        form = TaskForm(data=self.task_data())
        self.assertFalse(form.is_valid())
        self.assertIn("title", form.errors)

    def test_due_date_after_project_deadline_is_rejected(self):
        form = TaskForm(data=self.task_data(due_date=self.project.deadline + dt.timedelta(days=1)))
        self.assertFalse(form.is_valid())
        self.assertIn("due_date", form.errors)

    def test_done_task_requires_assignee(self):
        form = TaskForm(data=self.task_data(status=Task.Status.DONE, assignee=""))
        self.assertFalse(form.is_valid())
        self.assertIn("assignee", form.errors)

    def test_valid_task_is_saved(self):
        form = TaskForm(data=self.task_data())
        self.assertTrue(form.is_valid(), form.errors)
        task = form.save()
        self.assertEqual(task.project, self.project)


class ProjectViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("user", password="secret12345")
        self.project = Project.objects.create(title="Проект", slug="project", owner=self.user)
        ProjectMembership.objects.create(
            project=self.project, user=self.user, role=ProjectMembership.Role.OWNER
        )

    def test_list_page_is_available(self):
        response = self.client.get(reverse("todo:project_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Проект")

    def test_detail_page_shows_tasks(self):
        Task.objects.create(project=self.project, title="Проверить форму")
        response = self.client.get(self.project.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Проверить форму")

    def test_create_redirects_and_saves(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("todo:project_create"),
            {"title": "Новый", "slug": "", "status": Project.Status.PLANNED, "description": ""},
        )
        self.assertEqual(response.status_code, 302)
        project = Project.objects.get(title="Новый")
        self.assertEqual(project.owner, self.user)
        self.assertTrue(
            ProjectMembership.objects.filter(
                project=project, user=self.user, role=ProjectMembership.Role.OWNER
            ).exists()
        )

    def test_invalid_create_renders_form_with_error(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("todo:project_create"),
            {"title": "", "slug": "", "status": Project.Status.PLANNED, "description": ""},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Обязательное поле")

    def test_delete_requires_post(self):
        self.client.force_login(self.user)
        url = reverse("todo:project_delete", kwargs={"slug": self.project.slug})
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(Project.objects.count(), 1)
        response = self.client.post(url)
        self.assertRedirects(response, reverse("todo:project_list"), fetch_redirect_response=False)
        self.assertEqual(Project.objects.count(), 0)


class TaskViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("user", password="secret12345")
        self.project = Project.objects.create(title="Проект", slug="project", owner=self.user)
        ProjectMembership.objects.create(
            project=self.project, user=self.user, role=ProjectMembership.Role.OWNER
        )
        self.task = Task.objects.create(project=self.project, title="Задача")

    def test_toggle_closes_task(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("todo:task_toggle", kwargs={"pk": self.task.pk}))
        self.assertEqual(response.status_code, 302)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.DONE)
        self.assertIsNotNone(self.task.completed_at)

    def test_toggle_requires_post(self):
        self.client.force_login(self.user)
        self.client.get(reverse("todo:task_toggle", kwargs={"pk": self.task.pk}))
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.TODO)

    def test_create_task_with_subtask_formset(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("todo:task_create", kwargs={"slug": self.project.slug}),
            {
                "project": self.project.pk,
                "title": "Родитель",
                "status": Task.Status.TODO,
                "priority": Task.Priority.NORMAL,
                "estimated_hours": "2.0",
                "description": "",
                "tags": [],
                # formset: одна подзадача, extra=1
                "subtasks-TOTAL_FORMS": "1",
                "subtasks-INITIAL_FORMS": "0",
                "subtasks-MIN_NUM_FORMS": "0",
                "subtasks-MAX_NUM_FORMS": "1000",
                "subtasks-0-title": "Подзадача",
                "subtasks-0-status": Task.Status.TODO,
                "subtasks-0-priority": Task.Priority.LOW,
                "subtasks-0-estimated_hours": "1.0",
            },
        )
        self.assertEqual(response.status_code, 302)
        parent = Task.objects.get(title="Родитель")
        self.assertEqual(parent.subtasks.count(), 1)


class AuthTests(TestCase):
    """Регистрация, вход, выход (модуль 5)."""

    def test_register_creates_user_and_logs_in(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "newbie",
                "email": "",
                "password1": "Str0ng!Passw0rd9",
                "password2": "Str0ng!Passw0rd9",
            },
        )
        self.assertRedirects(
            response, reverse("todo:project_list"), fetch_redirect_response=False
        )
        self.assertTrue(User.objects.filter(username="newbie").exists())
        self.assertIn("_auth_user_id", self.client.session)

    def test_register_rejects_weak_password(self):
        response = self.client.post(
            reverse("register"),
            {"username": "weak", "email": "", "password1": "123", "password2": "123"},
        )
        self.assertEqual(response.status_code, 200)
        # Ошибки валидаторов пароля UserCreationForm вешает на password2.
        self.assertIn("password2", response.context["form"].errors)
        self.assertFalse(User.objects.filter(username="weak").exists())

    def test_login_redirects_to_next(self):
        User.objects.create_user("anna", password="secret12345")
        create_url = reverse("todo:project_create")
        response = self.client.post(
            f"{reverse('login')}?next={create_url}",
            {"username": "anna", "password": "secret12345"},
        )
        self.assertRedirects(response, create_url, fetch_redirect_response=False)

    def test_logout_requires_post(self):
        user = User.objects.create_user("anna", password="secret12345")
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        response = self.client.post(reverse("logout"))
        self.assertRedirects(
            response, reverse("todo:project_list"), fetch_redirect_response=False
        )
        self.assertNotIn("_auth_user_id", self.client.session)


class AccessMatrixTests(TestCase):
    """Матрица прав: гость, viewer, developer, manager, owner, чужой."""

    def setUp(self):
        roles = {
            "owner": ProjectMembership.Role.OWNER,
            "manager": ProjectMembership.Role.MANAGER,
            "developer": ProjectMembership.Role.DEVELOPER,
            "viewer": ProjectMembership.Role.VIEWER,
        }
        self.users = {
            name: User.objects.create_user(name, password="secret12345")
            for name in roles
        }
        self.outsider = User.objects.create_user("outsider", password="secret12345")
        self.project = Project.objects.create(
            title="Проект", slug="project", owner=self.users["owner"]
        )
        for name, role in roles.items():
            ProjectMembership.objects.create(
                project=self.project, user=self.users[name], role=role
            )
        self.task = Task.objects.create(project=self.project, title="Задача")

    def test_guest_can_view_but_not_change(self):
        self.assertEqual(
            self.client.get(reverse("todo:project_list")).status_code, 200
        )
        self.assertEqual(self.client.get(self.project.get_absolute_url()).status_code, 200)

        create_url = reverse("todo:project_create")
        response = self.client.get(create_url)
        self.assertRedirects(
            response,
            f"{reverse('login')}?next={create_url}",
            fetch_redirect_response=False,
        )
        self.client.post(reverse("todo:task_toggle", kwargs={"pk": self.task.pk}))
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.TODO)

    def test_viewer_is_read_only(self):
        self.client.force_login(self.users["viewer"])
        self.assertEqual(self.client.get(self.project.get_absolute_url()).status_code, 200)
        self.assertEqual(
            self.client.get(
                reverse("todo:task_create", kwargs={"slug": self.project.slug})
            ).status_code,
            403,
        )
        self.client.post(reverse("todo:task_toggle", kwargs={"pk": self.task.pk}))
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.TODO)

    def test_developer_manages_tasks_but_not_project(self):
        self.client.force_login(self.users["developer"])
        response = self.client.post(
            reverse("todo:task_create", kwargs={"slug": self.project.slug}),
            {
                "project": self.project.pk,
                "title": "Задача разработчика",
                "status": Task.Status.TODO,
                "priority": Task.Priority.NORMAL,
                "estimated_hours": "1.0",
                "description": "",
                "tags": [],
                "subtasks-TOTAL_FORMS": "1",
                "subtasks-INITIAL_FORMS": "0",
                "subtasks-MIN_NUM_FORMS": "0",
                "subtasks-MAX_NUM_FORMS": "1000",
                "subtasks-0-title": "Подзадача",
                "subtasks-0-status": Task.Status.TODO,
                "subtasks-0-priority": Task.Priority.LOW,
                "subtasks-0-estimated_hours": "1.0",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            Task.objects.filter(title="Задача разработчика").exists()
        )
        # Проект редактировать и удалять разработчик не может.
        self.assertEqual(
            self.client.get(
                reverse("todo:project_update", kwargs={"slug": self.project.slug})
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("todo:project_delete", kwargs={"slug": self.project.slug})
            ).status_code,
            403,
        )
        self.assertTrue(Project.objects.filter(pk=self.project.pk).exists())
        # И удалять задачи — тоже нет прав.
        self.assertEqual(
            self.client.post(
                reverse("todo:task_delete", kwargs={"pk": self.task.pk})
            ).status_code,
            403,
        )

    def test_manager_edits_project_but_cannot_delete_it(self):
        self.client.force_login(self.users["manager"])
        response = self.client.post(
            reverse("todo:project_update", kwargs={"slug": self.project.slug}),
            {
                "title": "Проект менеджера",
                "slug": self.project.slug,
                "status": Project.Status.PLANNED,
                "description": "",
            },
        )
        self.assertRedirects(response, self.project.get_absolute_url(), fetch_redirect_response=False)
        self.project.refresh_from_db()
        self.assertEqual(self.project.title, "Проект менеджера")

        self.assertEqual(
            self.client.post(
                reverse("todo:project_delete", kwargs={"slug": self.project.slug})
            ).status_code,
            403,
        )
        # А вот задачу удалить может.
        self.client.post(reverse("todo:task_delete", kwargs={"pk": self.task.pk}))
        self.assertFalse(Task.objects.filter(pk=self.task.pk).exists())

    def test_outsider_can_view_but_cannot_change(self):
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(self.project.get_absolute_url()).status_code, 200)
        self.assertEqual(
            self.client.get(
                reverse("todo:project_update", kwargs={"slug": self.project.slug})
            ).status_code,
            403,
        )

    def test_superuser_bypasses_membership(self):
        admin = User.objects.create_superuser("root", password="secret12345")
        self.client.force_login(admin)
        response = self.client.post(
            reverse("todo:project_delete", kwargs={"slug": self.project.slug})
        )
        self.assertRedirects(
            response, reverse("todo:project_list"), fetch_redirect_response=False
        )
        self.assertFalse(Project.objects.filter(pk=self.project.pk).exists())

    def test_assignee_choices_are_only_members(self):
        self.client.force_login(self.users["developer"])
        response = self.client.get(
            reverse("todo:task_create", kwargs={"slug": self.project.slug})
        )
        assignees = {
            user.username
            for user in response.context["form"].fields["assignee"].queryset
        }
        self.assertEqual(assignees, {"owner", "manager", "developer", "viewer"})


class MemberManagementTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password="secret12345")
        self.candidate = User.objects.create_user("candidate", password="secret12345")
        self.project = Project.objects.create(
            title="Проект", slug="project", owner=self.owner
        )
        self.owner_membership = ProjectMembership.objects.create(
            project=self.project,
            user=self.owner,
            role=ProjectMembership.Role.OWNER,
        )
        self.members_url = reverse(
            "todo:project_members", kwargs={"slug": self.project.slug}
        )

    def test_owner_adds_and_removes_member(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("todo:project_member_add", kwargs={"slug": self.project.slug}),
            {"user": self.candidate.pk, "role": ProjectMembership.Role.DEVELOPER},
        )
        self.assertRedirects(response, self.members_url, fetch_redirect_response=False)
        membership = ProjectMembership.objects.get(
            project=self.project, user=self.candidate
        )
        self.assertEqual(membership.role, ProjectMembership.Role.DEVELOPER)

        response = self.client.post(
            reverse(
                "todo:project_member_remove",
                kwargs={"slug": self.project.slug, "pk": membership.pk},
            )
        )
        self.assertRedirects(response, self.members_url, fetch_redirect_response=False)
        self.assertFalse(ProjectMembership.objects.filter(pk=membership.pk).exists())

    def test_duplicate_candidate_is_rejected(self):
        ProjectMembership.objects.create(
            project=self.project,
            user=self.candidate,
            role=ProjectMembership.Role.VIEWER,
        )
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("todo:project_member_add", kwargs={"slug": self.project.slug}),
            {"user": self.candidate.pk, "role": ProjectMembership.Role.DEVELOPER},
        )
        # Кандидата уже нет в queryset — форма невалидна, дубля не создаётся.
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["add_form"].errors)
        self.assertEqual(
            ProjectMembership.objects.filter(
                project=self.project, user=self.candidate
            ).count(),
            1,
        )

    def test_owner_membership_is_protected(self):
        self.client.force_login(self.owner)
        self.client.post(
            reverse(
                "todo:project_member_remove",
                kwargs={"slug": self.project.slug, "pk": self.owner_membership.pk},
            )
        )
        self.owner_membership.refresh_from_db()
        self.client.post(
            reverse(
                "todo:project_member_role",
                kwargs={"slug": self.project.slug, "pk": self.owner_membership.pk},
            ),
            {"role": ProjectMembership.Role.MANAGER},
        )
        self.owner_membership.refresh_from_db()
        self.assertEqual(
            self.owner_membership.role, ProjectMembership.Role.OWNER
        )

    def test_non_owner_cannot_open_members_page(self):
        ProjectMembership.objects.create(
            project=self.project,
            user=self.candidate,
            role=ProjectMembership.Role.MANAGER,
        )
        self.client.force_login(self.candidate)
        self.assertEqual(self.client.get(self.members_url).status_code, 403)


class RecentProjectsSessionTests(TestCase):
    """Сессия без регистрации: недавние проекты гостя."""

    def setUp(self):
        owner = User.objects.create_user("owner", password="secret12345")
        self.first = Project.objects.create(title="Первый", slug="first", owner=owner)
        self.second = Project.objects.create(title="Второй", slug="second", owner=owner)

    def test_guest_recent_projects_are_remembered(self):
        self.client.get(self.first.get_absolute_url())
        self.client.get(self.second.get_absolute_url())
        self.client.get(self.first.get_absolute_url())
        self.assertEqual(
            self.client.session["recent_project_slugs"],
            [self.first.slug, self.second.slug],
        )
        response = self.client.get(reverse("todo:project_list"))
        self.assertContains(response, "Недавние проекты")
        self.assertEqual(
            [project.slug for project in response.context["recent"]],
            [self.first.slug, self.second.slug],
        )

    def test_stale_slug_in_session_is_ignored(self):
        session = self.client.session
        session["recent_project_slugs"] = [self.first.slug, "deleted-project"]
        session.save()
        response = self.client.get(reverse("todo:project_list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [project.slug for project in response.context["recent"]],
            [self.first.slug],
        )


class SecurityHeadersTests(TestCase):
    def test_csp_and_frame_headers_are_set(self):
        response = self.client.get(reverse("todo:project_list"))
        self.assertIn("Content-Security-Policy", response.headers)
        self.assertIn("default-src", response.headers["Content-Security-Policy"])
        self.assertIn("'self'", response.headers["Content-Security-Policy"])
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
