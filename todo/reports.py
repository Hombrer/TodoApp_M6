"""Сложные запросы и отчёты модуля 6."""

from decimal import Decimal

from django.db import connection
from django.db.models import (
    Case, Count, DecimalField, Exists, ExpressionWrapper, F, FloatField,
    IntegerField, OuterRef, Prefetch, Q, RowRange, StringAgg, Subquery, Sum,
    Value, When, Window,
)
from django.db.models.functions import Coalesce, DenseRank, Lag, RowNumber
from django.db.utils import NotSupportedError
from django.utils import timezone

from .models import Comment, Project, Tag, Task

HOURS_FIELD = DecimalField(max_digits=9, decimal_places=1)
ZERO_HOURS = Value(Decimal("0.0"))



def project_stats(project) -> dict:
    """Сводка проекта одним агрегатным запросом."""
    today = timezone.localdate()
    stats = project.tasks.aggregate(
        total=Count("id"),
        done=Count("id", filter=Q(status=Task.Status.DONE)),
        overdue=Count(
            "id",
            filter=Q(due_date__lt=today) & ~Q(status=Task.Status.DONE),
        ),
        total_hours=Coalesce(
            Sum("estimated_hours"), ZERO_HOURS, output_field=HOURS_FIELD
        ),
        done_hours=Coalesce(
            Sum("estimated_hours", filter=Q(status=Task.Status.DONE)),
            ZERO_HOURS,
            output_field=HOURS_FIELD,
        ),
    )
    stats["open"] = stats["total"] - stats["done"]
    stats["progress"] = (
        round(stats["done"] * 100 / stats["total"], 1) if stats["total"] else 0.0
    )
    return stats


def assignee_workload(project) -> list[dict]:
    """Загрузка по исполнителям: GROUP BY + условные агрегаты, 1 запрос."""
    today = timezone.localdate()
    rows = list(
        Task.objects.filter(project=project)
        .values("assignee_id", "assignee__username")
        .annotate(
            total=Count("id"),
            done=Count("id", filter=Q(status=Task.Status.DONE)),
            open=Count("id", filter=~Q(status=Task.Status.DONE)),
            overdue=Count(
                "id", filter=Q(due_date__lt=today) & ~Q(status=Task.Status.DONE)
            ),
            total_hours=Coalesce(
                Sum("estimated_hours"), ZERO_HOURS, output_field=HOURS_FIELD
            ),
            done_hours=Coalesce(
                Sum("estimated_hours", filter=Q(status=Task.Status.DONE)),
                ZERO_HOURS,
                output_field=HOURS_FIELD,
            ),
        )
    )
    for row in rows:
        row["label"] = row["assignee__username"] or "Не назначено"
        row["progress"] = (
            round(row["done"] * 100 / row["total"], 1) if row["total"] else 0.0
        )
    rows.sort(
        key=lambda row: (row["assignee_id"] is None, -row["total_hours"], row["label"])
    )
    return rows

def task_tags_map(project) -> dict[int, str]:
    """Строка меток каждой задачи через StringAgg, 1 запрос."""
    rows = (
        Task.objects.filter(project=project)
        .annotate(
            tags_str=StringAgg("tags__name", Value(", "), ordering="tags__name")
        )
        .values_list("pk", "title", "tags_str")
    )
    return {(task_id, title): tags_str or "" for task_id, title, tags_str in rows}

# Приоритет в модели хранится строкой. Лексикографический порядок
# ('critical' < 'high' < 'low' < 'normal') не совпадает с бизнес-порядком,
# поэтому для сортировки и оконных функций строим числовой вес через CASE.
PRIORITY_WEIGHTS = {
    Task.Priority.CRITICAL: 4,
    Task.Priority.HIGH: 3,
    Task.Priority.NORMAL: 2,
    Task.Priority.LOW: 1,
}

def priority_case() -> Case:
    """Числовой вес приоритета для ORDER BY и Window."""
    return Case(
        *(
            When(priority=priority, then=Value(weight))
            for priority, weight in PRIORITY_WEIGHTS.items()
        ),
        default=Value(0),
        output_field=IntegerField(),
    )

def task_ranking(project):
    """Оконная аналитика по задачам проекта, 1 запрос."""
    return (
        project.tasks.select_related("assignee")
        .annotate(priority_weight=priority_case())
        .annotate(
            rank=Window(
                expression=RowNumber(),
                partition_by=[F("project_id")],
                order_by=[
                    F("priority_weight").desc(),
                    F("due_date").asc(nulls_last=True),
                    F("pk").asc(),
                ],
            ),
            dense_priority_rank=Window(
                expression=DenseRank(),
                partition_by=[F("project_id")],
                order_by=[F("priority_weight").desc()],
            ),
            project_total_hours=Window(
                expression=Sum("estimated_hours"),
                partition_by=[F("project_id")],
            ),
            cumulative_hours=Window(
                expression=Sum("estimated_hours"),
                partition_by=[F("project_id")],
                order_by=[F("due_date").asc(nulls_last=True), F("pk").asc()],
                frame=RowRange(start=None, end=0),
            ),
            previous_due=Window(
                expression=Lag("due_date", offset=1),
                partition_by=[F("project_id")],
                order_by=[F("due_date").asc(nulls_last=True), F("pk").asc()],
            ),
        )
        .annotate(
            share_percent=ExpressionWrapper(
                F("estimated_hours") * 100.0 / F("project_total_hours"),
                output_field=FloatField(),
            )
        )
        .order_by("-priority_weight", F("due_date").asc(nulls_last=True), "pk")
    )