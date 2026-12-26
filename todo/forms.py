"""Формы модуля 4: ModelForm, виджеты, валидация, formset подзадач."""

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.forms import inlineformset_factory
from django.utils import timezone
from django.utils.text import slugify

from .models import Project, ProjectMembership, Task

User = get_user_model()

# slugify() вырезает кириллицу: slugify("Новый проект") == "".
# Для русских названий делаем простую транслитерацию перед slugify.
TRANSLIT_TABLE = str.maketrans(
    {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
        "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
        "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
        "ф": "f", "х": "h", "ц": "c", "ч": "ch", "ш": "sh", "щ": "sch",
        "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    }
)


def russian_slugify(value: str) -> str:
    """Slug для русскоязычного названия: «Новый проект» → «novyy-proekt»."""
    return slugify(value.lower().translate(TRANSLIT_TABLE))



class BootstrapFormMixin:
    """Проставляет Bootstrap-классы всем полям формы.

    Руками прописывать `class="form-control"` у каждого поля скучно
    и легко забыть. Миксин делает это один раз и для всех форм.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            css = widget.attrs.get("class", "")
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs["class"] = f"form-check-input {css}".strip()
            elif isinstance(widget, forms.SelectMultiple):
                widget.attrs["class"] = f"form-select {css}".strip()
                widget.attrs.setdefault("size", 4)
            elif isinstance(widget, forms.Select):
                widget.attrs["class"] = f"form-select {css}".strip()
            else:
                widget.attrs["class"] = f"form-control {css}".strip()


class ProjectForm(BootstrapFormMixin, forms.ModelForm):
    """Создание и редактирование проекта."""

    class Meta:
        model = Project
        fields = ("title", "slug", "description", "status", "deadline")
        widgets = {
            "title": forms.TextInput(
                attrs={"placeholder": "Например, «Личный кабинет»", "autofocus": True}
            ),
            "slug": forms.TextInput(attrs={"placeholder": "оставьте пустым — сгенерируем"}),
            "description": forms.Textarea(attrs={"rows": 4}),
            "deadline": forms.DateInput(attrs={"type": "date"}),
        }
        help_texts = {
            "slug": "Часть адреса страницы: /projects/<слаг>/. Латиница, цифры, дефис.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Слаг необязателен: если пусто — соберём из названия в save().
        self.fields["slug"].required = False

    def clean_deadline(self):
        deadline = self.cleaned_data.get("deadline")
        # Дедлайн в прошлом имеет смысл только при редактировании
        # уже существующего проекта — там он мог просто истечь.
        if deadline and self.instance._state.adding and deadline < timezone.localdate():
            raise forms.ValidationError("Дедлайн нового проекта не может быть в прошлом.")
        return deadline

    def clean(self):
        cleaned_data = super().clean()
        status = cleaned_data.get("status")
        deadline = cleaned_data.get("deadline")
        if status in {Project.Status.ACTIVE, Project.Status.DONE} and not deadline:
            raise forms.ValidationError(
                "Для проекта в работе или завершённого нужен дедлайн — "
                "иначе непонятно, когда подводить итоги."
            )
        return cleaned_data

    def save(self, commit=True):
        project = super().save(commit=False)
        if not project.slug:
            project.slug = self._unique_slug(project.title, project.pk)
        if commit:
            project.save()
            self.save_m2m()
        return project

    @staticmethod
    def _unique_slug(title: str, pk: int | None) -> str:
        base = russian_slugify(title) or "project"
        candidate = base
        suffix = 2
        while Project.objects.filter(slug=candidate).exclude(pk=pk).exists():
            candidate = f"{base}-{suffix}"
            suffix += 1
        return candidate


class TaskForm(BootstrapFormMixin, forms.ModelForm):
    """Создание и редактирование задачи верхнего уровня."""

    class Meta:
        model = Task
        fields = (
            "project",
            "title",
            "description",
            "status",
            "priority",
            "assignee",
            "tags",
            "estimated_hours",
            "due_date",
        )
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "Что нужно сделать?"}),
            "description": forms.Textarea(attrs={"rows": 4}),
            "due_date": forms.DateInput(attrs={"type": "date"}),
            "estimated_hours": forms.NumberInput(attrs={"step": "0.5", "min": "0.5"}),
        }

    def __init__(self, *args, member_users=None, **kwargs):
        super().__init__(*args, **kwargs)
        # С модуля 5 задачу можно назначить только участнику проекта:
        # вьюха передаёт member_users(project), а не всех пользователей базы.
        if member_users is not None:
            self.fields["assignee"].queryset = member_users

    def clean_title(self):
        title = self.cleaned_data.get("title")
        if not title:
            return title
        title = title.strip()
        project = self.cleaned_data.get("project")
        if project:
            duplicates = Task.objects.filter(
                project=project,
                title__iexact=title,
                parent__isnull=True,
            ).exclude(pk=self.instance.pk)
            if duplicates.exists():
                raise forms.ValidationError("В этом проекте уже есть задача с таким названием.")
        return title

    def clean_due_date(self):
        due_date = self.cleaned_data.get("due_date")
        project = self.cleaned_data.get("project")
        if not due_date:
            return due_date
        if project and project.deadline and due_date > project.deadline:
            raise forms.ValidationError(
                f"Срок задачи позже дедлайна проекта ({project.deadline:%d.%m.%Y})."
            )
        if self.instance._state.adding and due_date < timezone.localdate():
            raise forms.ValidationError("Нельзя поставить срок в прошлом.")
        return due_date

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("status") == Task.Status.DONE and not cleaned_data.get("assignee"):
            self.add_error("assignee", "Закрытую задачу нужно на кого-то записать.")
        return cleaned_data


class SubtaskForm(BootstrapFormMixin, forms.ModelForm):
    """Подзадача: проект и родитель берутся из родительской задачи."""

    class Meta:
        model = Task
        fields = ("title", "status", "priority", "assignee", "estimated_hours", "due_date")
        widgets = {"due_date": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, parent=None, member_users=None, **kwargs):
        # Родитель приходит из formset'а: form_kwargs={"parent": task}.
        # У ещё не сохранённой задачи instance.parent пуст, поэтому
        # одним self.instance.parent здесь не обойтись.
        self.parent_task = parent or self.instance.parent
        super().__init__(*args, **kwargs)
        if member_users is not None:
            self.fields["assignee"].queryset = member_users

    def clean(self):
        cleaned_data = super().clean()
        parent = self.parent_task
        due_date = cleaned_data.get("due_date")
        if parent and parent.due_date and due_date and due_date > parent.due_date:
            self.add_error("due_date", "Срок подзадачи не может быть позже срока родителя.")
        return cleaned_data

    def save(self, commit=True):
        task = super().save(commit=False)
        # Формсет проставляет только parent. project у подзадачи обязателен,
        # поэтому наследуем его от родительской задачи.
        if self.parent_task:
            task.project = self.parent_task.project
        if commit:
            task.save()
            self.save_m2m()
        return task


SubtaskFormSet = inlineformset_factory(
    Task,
    Task,
    form=SubtaskForm,
    fk_name="parent",
    extra=1,
    can_delete=True,
    validate_min=False,
)


# --- Формы модуля 5: регистрация и участники проекта ---


class RegisterForm(BootstrapFormMixin, UserCreationForm):
    """Регистрация: username, необязательный email и два пароля.

    Валидаторы пароля из settings.AUTH_PASSWORD_VALIDATORS подключаются
    автоматически — UserCreationForm прогоняет пароль через
    validate_password().
    """

    email = forms.EmailField(label="Email", required=False)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")


def _assignable_roles():
    """Роли, которые можно выдать участнику. OWNER здесь нет:
    владелец проекта ровно один — его создатель (Project.owner)."""
    return [
        (role.value, role.label)
        for role in ProjectMembership.Role
        if role != ProjectMembership.Role.OWNER
    ]


class MemberAddForm(BootstrapFormMixin, forms.Form):
    """Добавить существующего пользователя в проект."""

    user = forms.ModelChoiceField(
        queryset=User.objects.none(),
        label="Пользователь",
        help_text="Уже зарегистрированный пользователь сайта.",
    )
    role = forms.ChoiceField(label="Роль", choices=_assignable_roles())

    def __init__(self, *args, project=None, **kwargs):
        self.project = project
        super().__init__(*args, **kwargs)
        if project is not None:
            # Кандидаты — все, кого в проекте ещё нет. Владелец сюда
            # не попадает, даже если строки membership у него нет.
            self.fields["user"].queryset = (
                User.objects.exclude(memberships__project=project)
                .exclude(pk=project.owner_id)
                .order_by("username")
            )

    def clean_user(self):
        user = self.cleaned_data.get("user")
        if (
            self.project is not None
            and user is not None
            and ProjectMembership.objects.filter(
                project=self.project, user=user
            ).exists()
        ):
            raise forms.ValidationError("Этот пользователь уже участник проекта.")
        return user


class MemberRoleForm(BootstrapFormMixin, forms.Form):
    """Сменить роль участника (роль владельца не меняется — см. вьюху)."""

    role = forms.ChoiceField(label="Роль", choices=_assignable_roles())
