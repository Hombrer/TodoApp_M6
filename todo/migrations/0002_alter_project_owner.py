# Миграция модуля 5: владелец проекта становится обязательным.
#
# Автогенератор здесь не справится: в базе модуля 4 есть проекты
# с owner=NULL (создавались анонимно). Сначала раздаём им владельцев:
# суперпользователя, а если его нет — первого пользователя сайта;
# если пользователей нет вовсе, такие проекты удаляем. Затем тем же
# владельцам создаём строки ProjectMembership с ролью OWNER.

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def assign_owners(apps, schema_editor):
    Project = apps.get_model("todo", "Project")
    ProjectMembership = apps.get_model("todo", "ProjectMembership")
    User = apps.get_model(settings.AUTH_USER_MODEL)

    fallback = (
        User.objects.filter(is_superuser=True).order_by("id").first()
        or User.objects.order_by("id").first()
    )
    if fallback is None:
        Project.objects.filter(owner__isnull=True).delete()
        return

    Project.objects.filter(owner__isnull=True).update(owner=fallback)

    for project in Project.objects.select_related("owner").iterator():
        ProjectMembership.objects.get_or_create(
            project=project,
            user=project.owner,
            defaults={"role": ProjectMembership.Role.OWNER},
        )


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("todo", "0001_initial"),
        ("auth", "__first__"),
    ]

    operations = [
        migrations.RunPython(assign_owners, noop),
        migrations.AlterField(
            model_name="project",
            name="owner",
            field=models.ForeignKey(
                help_text="Пользователь, создавший проект. С модуля 5 обязателен.",
                on_delete=django.db.models.deletion.PROTECT,
                related_name="owned_projects",
                to=settings.AUTH_USER_MODEL,
                verbose_name="владелец",
            ),
        ),
    ]
