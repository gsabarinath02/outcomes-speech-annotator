"""Shared batch totals and the signed-in user's private daily pace."""
from collections import defaultdict
from datetime import date, datetime, timezone
from math import ceil

from sqlalchemy import and_, func, null, select
from sqlalchemy.orm import Session

from app.models.enums import RoleEnum, TaskStatusEnum
from app.models.task import AnnotationTask, TaskStatusHistory
from app.models.upload import UploadFile, UploadJob
from app.models.user import User
from app.schemas.metrics import PersonalTaskProgress, TaskBatchProgress, TaskProgressResponse
from app.services.metrics_service import (
    PENDING_ANNOTATION_STATUSES,
    SUBMISSION_STATUSES,
    _local_day_end_utc,
    _local_day_start_utc,
    _report_timezone,
)

TEAM_SUBMITTED_STATUSES = SUBMISSION_STATUSES | {TaskStatusEnum.REVIEWED, TaskStatusEnum.APPROVED}


def get_task_progress(db: Session, organization_id: str, viewer: User) -> TaskProgressResponse:
    report_timezone = _report_timezone()
    today = datetime.now(timezone.utc).astimezone(report_timezone).date()

    task = AnnotationTask
    history = TaskStatusHistory
    own = (
        select(task.id, task.upload_job_id, task.status, task.due_date)
        .where(task.organization_id == organization_id, task.assignee_id == viewer.id)
        .cte("own_progress_tasks")
    )
    batch_query = (
        select(UploadJob.id, UploadFile.original_filename.label("name"))
        .join(UploadFile, UploadFile.id == UploadJob.upload_file_id)
        .where(UploadJob.organization_id == organization_id)
        .order_by(UploadJob.created_at.desc(), UploadJob.id)
    )
    if viewer.role != RoleEnum.ADMIN:
        batch_query = batch_query.where(UploadJob.id.in_(select(own.c.upload_job_id)))
    if viewer.role == RoleEnum.ANNOTATOR:
        batch_query = batch_query.add_columns(null().label("total"), null().label("submitted"))
    else:
        batch_query = (
            batch_query.add_columns(
                func.count().label("total"),
                func.count().filter(task.status.in_(TEAM_SUBMITTED_STATUSES)).label("submitted"),
            )
            .join(task, and_(task.upload_job_id == UploadJob.id, task.organization_id == organization_id))
            .group_by(UploadJob.id, UploadFile.original_filename, UploadJob.created_at)
        )
    batch_rows = db.execute(batch_query).all()

    # Select the first qualifying submission before applying today's lower
    # bound, so a reopen or resubmission does not earn a second completion.
    first_today = (
        select(history.task_id)
        .join(own, own.c.id == history.task_id)
        .where(
            history.changed_by_id == viewer.id,
            history.new_status.in_(SUBMISSION_STATUSES),
            history.old_status.notin_(SUBMISSION_STATUSES),
            history.changed_at <= _local_day_end_utc(today, report_timezone),
        )
        .group_by(history.task_id)
        .having(func.min(history.changed_at) >= _local_day_start_utc(today, report_timezone))
        .subquery()
    )
    personal_rows = defaultdict(list)
    for row in db.execute(
        select(
            own.c.upload_job_id,
            own.c.due_date,
            func.count().filter(own.c.status.in_(PENDING_ANNOTATION_STATUSES)).label("pending"),
            func.count(first_today.c.task_id).label("submitted_today"),
            func.count(first_today.c.task_id).filter(
                own.c.status.in_(TEAM_SUBMITTED_STATUSES),
            ).label("current_submissions_today"),
        )
        .outerjoin(first_today, first_today.c.task_id == own.c.id)
        .group_by(own.c.upload_job_id, own.c.due_date)
        .order_by(own.c.due_date.asc().nulls_last())
    ):
        personal_rows[row.upload_job_id].append(row)

    batches = []
    for batch in batch_rows:
        own_rows = personal_rows.get(batch.id)
        personal = None
        if own_rows:
            cumulative_work = 0
            goal = 0
            dated_submissions_today = 0
            next_due_date = None
            for row in own_rows:
                if row.due_date is None:
                    continue
                if row.pending and next_due_date is None:
                    next_due_date = row.due_date
                dated_submissions_today += row.current_submissions_today
                cumulative_work += row.pending + row.current_submissions_today
                days = max(1, (row.due_date - today).days + 1)
                goal = max(goal, ceil(cumulative_work / days))
            personal = PersonalTaskProgress(
                submitted_today=sum(row.submitted_today for row in own_rows),
                pending=sum(row.pending for row in own_rows),
                pending_without_deadline=sum(row.pending for row in own_rows if row.due_date is None),
                goal=goal or None,
                goal_submitted_today=dated_submissions_today,
                next_due_date=next_due_date,
            )
        batches.append(TaskBatchProgress(
            id=batch.id, name=batch.name, submitted=batch.submitted, total=batch.total, personal=personal,
        ))

    # Default to work the viewer can act on, ordered by the nearest deadline.
    batches.sort(key=lambda batch: (
        not (batch.personal and batch.personal.pending),
        batch.personal.next_due_date if batch.personal and batch.personal.next_due_date else date.max,
        batch.total is not None and batch.submitted == batch.total,
    ))
    return TaskProgressResponse(date=today, timezone=report_timezone.key, batches=batches)
