"""
Job Service Implementation for YAFR.

Thin compatibility wrapper around ``linkarchivetools.services.backgroundjobs.BackgroundJobService``
that preserves classmethod signatures and commits caller-owned sessions on write operations.
"""

from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from linkarchivetools.model.definitions import BackgroundJob
from linkarchivetools.services.backgroundjobs import BackgroundJobService
from yafr.db.session import get_session


class JobService:
    """
    Domain service managing background task jobs and queue workflows.
    """

    @staticmethod
    def _get_service(
        session: Optional[Session] = None,
    ) -> tuple[BackgroundJobService, Session]:
        sess = session or get_session()
        return BackgroundJobService(session=sess), sess

    @classmethod
    def list_jobs(
        cls,
        enabled: Optional[bool] = None,
        order_by: str = "priority",
        limit: Optional[int] = 50,
        offset: Optional[int] = 0,
        has_errors: Optional[bool] = None,
        job_type: Optional[str] = None,
        session: Optional[Session] = None,
    ) -> List[BackgroundJob]:
        """Retrieves a paginated list of background jobs matching the criteria."""
        svc, _ = cls._get_service(session)
        return svc.list_jobs(
            enabled=enabled,
            order_by=order_by,
            limit=limit,
            offset=offset,
            has_errors=has_errors,
            job_type=job_type,
        )

    @classmethod
    def count_jobs(
        cls,
        enabled: Optional[bool] = None,
        has_errors: Optional[bool] = None,
        job_type: Optional[str] = None,
        session: Optional[Session] = None,
    ) -> int:
        """Counts total background jobs matching the given filters."""
        svc, _ = cls._get_service(session)
        return svc.count_jobs(
            enabled=enabled,
            has_errors=has_errors,
            job_type=job_type,
        )

    @classmethod
    def get_job(
        cls, job_id: int, session: Optional[Session] = None
    ) -> Optional[BackgroundJob]:
        """Retrieves a single background job by primary key."""
        svc, _ = cls._get_service(session)
        return svc.get(job_id)

    @classmethod
    def find_job(
        cls,
        job: str,
        subject: str,
        task: Optional[str] = None,
        args: Optional[str] = None,
        session: Optional[Session] = None,
    ) -> Optional[BackgroundJob]:
        """Searches for an existing background job matching the given properties."""
        svc, _ = cls._get_service(session)
        return svc.find_job(job=job, subject=subject, task=task, args=args)

    @classmethod
    def create_job(
        cls,
        job: str,
        subject: str,
        task: Optional[str] = None,
        args: Optional[str] = None,
        priority: int = 1,
        enabled: bool = True,
        raise_on_duplicate: bool = False,
        session: Optional[Session] = None,
    ) -> BackgroundJob:
        """Enqueues a new background task, avoiding duplicate jobs."""
        svc, sess = cls._get_service(session)
        job_id = svc.create_single_job(
            job_name=job,
            subject=subject,
            args=args or "",
            task=task,
            priority=priority,
            enabled=enabled,
            raise_on_duplicate=raise_on_duplicate,
        )
        if job_id is not None:
            sess.commit()
            return svc.get(job_id)
        return svc.find_job(job=job, subject=subject, task=task, args=args)

    @classmethod
    def pause_job(cls, job_id: int, session: Optional[Session] = None) -> bool:
        """Pauses an active job by setting enabled = False."""
        svc, sess = cls._get_service(session)
        updated = svc.pause_job(job_id)
        if updated:
            sess.commit()
        return updated

    @classmethod
    def resume_job(cls, job_id: int, session: Optional[Session] = None) -> bool:
        """Resumes a paused job by setting enabled = True."""
        svc, sess = cls._get_service(session)
        updated = svc.resume_job(job_id)
        if updated:
            sess.commit()
        return updated

    @classmethod
    def delete_job(cls, job_id: int, session: Optional[Session] = None) -> bool:
        """Deletes a background task by ID."""
        svc, sess = cls._get_service(session)
        deleted = svc.delete_job(job_id)
        if deleted:
            sess.commit()
        return deleted

    @classmethod
    def batch_action(
        cls,
        job_ids: List[int],
        action: str,
        session: Optional[Session] = None,
    ) -> int:
        """Executes a batch mutation across multiple background jobs."""
        if not job_ids:
            return 0
        svc, sess = cls._get_service(session)
        affected = svc.batch_action(job_ids, action)
        sess.commit()
        return affected

    @classmethod
    def get_job_types(cls, session: Optional[Session] = None) -> List[str]:
        """Retrieves all distinct job type names currently in the database."""
        svc, _ = cls._get_service(session)
        return svc.get_job_types()

    @classmethod
    def count_error_jobs(cls, session: Optional[Session] = None) -> int:
        """Retrieves total number of jobs with errors > 0."""
        svc, _ = cls._get_service(session)
        return svc.count_error_jobs()

    @classmethod
    def clear_all_jobs(cls, session: Optional[Session] = None) -> int:
        """Deletes all jobs from the queue."""
        svc, sess = cls._get_service(session)
        deleted = svc.clear_all_jobs()
        sess.commit()
        return deleted

    @classmethod
    def get_jobs_for_subjects(
        cls,
        subjects: List[str],
        include_history: bool = True,
        limit_history: int = 20,
        session: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """Retrieves active jobs and historical records matching any of the given subjects."""
        svc, _ = cls._get_service(session)
        return svc.get_jobs_for_subjects(
            subjects=subjects,
            include_history=include_history,
            limit_history=limit_history,
        )

    @classmethod
    def clear_error_jobs(cls, session: Optional[Session] = None) -> int:
        """Deletes all jobs with errors > 0 from the queue."""
        svc, sess = cls._get_service(session)
        deleted = svc.clear_error_jobs()
        sess.commit()
        return deleted

    @classmethod
    def clear_history(cls, session: Optional[Session] = None) -> int:
        """Clears all records in the backgroundjobhistory table."""
        svc, sess = cls._get_service(session)
        deleted = svc.clear_history()
        sess.commit()
        return deleted

    @classmethod
    def list_history(
        cls,
        job_type: Optional[str] = None,
        order_by: str = "date_created",
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        session: Optional[Session] = None,
    ) -> List[Any]:
        """Lists historical background jobs."""
        svc, _ = cls._get_service(session)
        return svc.list_history(
            job_type=job_type,
            order_by=order_by,
            limit=limit,
            offset=offset,
        )

    @classmethod
    def count_history(
        cls,
        job_type: Optional[str] = None,
        session: Optional[Session] = None,
    ) -> int:
        """Counts historical background jobs matching specified filters."""
        svc, _ = cls._get_service(session)
        return svc.count_history(job_type=job_type)

    @classmethod
    def get_history_job_types(
        cls,
        session: Optional[Session] = None,
    ) -> List[str]:
        """Returns list of distinct job types present in the history table."""
        svc, _ = cls._get_service(session)
        return svc.get_history_job_types()
