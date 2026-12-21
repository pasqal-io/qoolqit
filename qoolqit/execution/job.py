"""Job submission and results retrieval on local/remote emulators and QPUs."""

from __future__ import annotations

import logging
import math
import random
import time
from abc import ABC, abstractmethod
from typing import Generic, TypeAlias, TypeVar

from pulser.backend import Results, remote
from typing_extensions import override

logger = logging.getLogger(__name__)

ResultType = TypeVar("ResultType")

JobStatus: TypeAlias = remote.JobStatus
"""Alias for :class:`~pulser.backend.remote.JobStatus`.

Terminal states (where :meth:`Job.has_ended` returns ``True``):

- :attr:`~remote.JobStatus.DONE`
- :attr:`~remote.JobStatus.ERROR`
- :attr:`~remote.JobStatus.CANCELED`
"""

_POLL_INITIAL_SECONDS = 2.0
_POLL_MAX_SECONDS = 30.0
# Not the global RNG: polling would consume a user's seeded random state, and
# workers seeded alike would jitter alike.
_JITTER_RNG = random.SystemRandom()


class JobFailedError(Exception):
    """Raised when a job reaches a failed or error state."""


class JobCancelledError(Exception):
    """Raised when a job was cancelled before or during execution."""


class Job(ABC, Generic[ResultType]):
    """Abstract representation of an asynchronous job or task.

    A :class:`Job` tracks the lifecycle of a unit of work submitted
    for execution. It provides methods to inspect its state, wait for
    its result, and cancel it.

    Lifecycle::

        PENDING -> RUNNING -> DONE
                           -> ERROR
                           -> CANCELED

    Concrete backend implementations (:class:`_LocalJob`,
    :class:`_RemoteJob`) must override all abstract methods.
    The leading underscore in their names indicates that they are
    internal to the library and must not be instantiated or
    referenced directly by library consumers.
    Instead, obtain a :class:`Job` from a backend submission
    function such as ``backend.run(program)``.

    Note:
        A submitted job is not necessarily asynchronous. Whether
        execution is synchronous or asynchronous depends on the
        function that creates and returns the :class:`Job` instance
        (e.g. a local backend may execute synchronously and return
        an already-completed job, while a remote backend submits
        the work and returns a job that must be polled).
    """

    @abstractmethod
    def get_status(self) -> JobStatus:
        """Return the current lifecycle state of the job.

        For remote jobs, each call queries the provider. To wait for a
        job to end, use :meth:`results` instead of calling this method
        in a loop.

        Returns:
            JobStatus: The current state of the job.
        """
        ...

    @abstractmethod
    def job_id(self) -> str:
        """Return the unique identifier of the job.

        For remote jobs this is the UUID used to track the job in
        the PASQAL Cloud Portal. For local jobs this is currently
        an empty string.

        Returns:
            str: A string uniquely identifying this job.
        """
        ...

    @abstractmethod
    def results(self, timeout: float = math.inf) -> ResultType:
        """Return the results of the run.

        Waits until the job reaches a terminal state, then returns the
        results.

        Note:
            Local runs are synchronous, so their results are returned
            immediately. For remote runs, the wait lasts as long as the
            job is queued and running on the provider. A
            ``TimeoutError`` doesn't cancel the job: call this method
            again to keep waiting.

        Args:
            timeout (float): Maximum seconds to wait for a remote run,
                ignored for local runs. Defaults to ``math.inf``
                (wait indefinitely).

        Returns:
            ResultType: The result produced by the job.

        Raises:
            TimeoutError: If the job does not complete within
                *timeout* seconds.
            JobFailedError: If the job reached a failed or error state.
            JobCancelledError: If the job was cancelled.
        """
        ...

    @abstractmethod
    def cancel(self) -> None:
        """Request cancellation of the job.

        Has no effect if the job has already reached a terminal state.
        After a successful cancellation, :meth:`get_status` returns
        :attr:`~remote.JobStatus.CANCELED` and :meth:`has_ended` returns
        ``True``.

        Note:
            Some implementations do not support cancellation. In that
            case this method is a no-op and the job status will never
            be :attr:`~remote.JobStatus.CANCELED`.
        """
        ...

    def has_ended(self) -> bool:
        """Return whether the job has reached a terminal state.

        A job has ended when its status is one of
        :attr:`~remote.JobStatus.DONE`, :attr:`~remote.JobStatus.ERROR`, or
        :attr:`~remote.JobStatus.CANCELED`.

        Like :meth:`get_status`, each call queries the provider for
        remote jobs, so use :meth:`results` to wait.

        Returns:
            bool: ``True`` if the job is in a terminal state,
            ``False`` otherwise.
        """
        return self.get_status() in {
            JobStatus.DONE,
            JobStatus.ERROR,
            JobStatus.CANCELED,
        }


class _LocalJob(Job[Results]):
    """Job implementation for local/synchronous execution.

    The result is determined at construction time: if *result* is
    ``None`` the job is considered failed; otherwise it is considered
    succeeded. :meth:`results` therefore returns immediately without
    any polling.

    Note:
        This class is private. Do not instantiate it directly.
        Obtain instances from the local backend's submission function.

    Args:
        result (Results | None): The result of local execution,
            or ``None`` if execution failed.
    """

    def __init__(self, result: Results | None) -> None:
        super().__init__()
        self._result = result

    @override
    def get_status(self) -> JobStatus:
        """Return ERROR if *result* is ``None``, otherwise DONE."""
        return JobStatus.ERROR if self._result is None else JobStatus.DONE

    @override
    def job_id(self) -> str:
        """Return the job identifier.

        Note:
            Local jobs do not currently have a meaningful identifier.
            This method returns an empty string.

        Returns:
            str: An empty string.
        """
        return ""

    @override
    def cancel(self) -> None:
        """No-op: local jobs complete synchronously and cannot be cancelled."""
        return

    @override
    def results(self, timeout: float = math.inf) -> Results:
        """Return the local execution result immediately.

        The *timeout* argument is accepted for API compatibility but
        is ignored because local execution is synchronous.

        Args:
            timeout (float): Ignored for local jobs.

        Returns:
            Results: The result of the local execution.

        Raises:
            JobFailedError: If the job failed (i.e. *result* was
                ``None`` at construction time).
        """
        if self._result is None:
            raise JobFailedError("Job failed.")
        return self._result


class _RemoteJob(Job[Results]):
    """Job implementation for remote/asynchronous execution.

    Polls the remote connection for status updates until the job
    reaches a terminal state. Status values from Pulser's
    :class:`~pulser.backend.remote.RemoteConnection` are used
    directly via the :data:`JobStatus` alias.

    Note:
        This class is private. Do not instantiate it directly.
        Obtain instances via :func:`retrieve_remote_job` or
        :meth:`_from_remote_results`.

    Args:
        connection (remote.RemoteConnection): The connection used to
            query job progress and results.
        job_id (str): The unique identifier of the remote job.
        batch_id (str): The batch identifier the job belongs to.
            Required by some RemoteConnection implementations to query
            job progress. Defaults to an empty string.
    """

    def __init__(
        self,
        connection: remote.RemoteConnection,
        job_id: str,
        *,
        batch_id: str = "",
    ) -> None:
        super().__init__()
        self._connection = connection
        self._job_id = job_id
        self._batch_id = batch_id

    def _query_job_progress(self) -> tuple[JobStatus, Results | None]:
        """Query the remote connection for the current status and results.

        Returns:
            tuple[JobStatus, Results | None]: A ``(status, results)``
            pair. *results* is ``None`` unless the job has succeeded.

        Raises:
            ValueError: If the job ID is not found in the batch
                returned by the connection.
        """
        jobs = self._connection._query_job_progress(self._batch_id)
        job_id = self.job_id()
        if job_id not in jobs:
            raise ValueError(f"Job {job_id} not found")
        status, results = jobs[job_id]
        return status, results

    @override
    def get_status(self) -> JobStatus:
        """Query the remote connection and return the current job status.

        Returns:
            JobStatus: The current lifecycle state of the job.
        """
        return self._query_job_progress()[0]

    @override
    def job_id(self) -> str:
        """Return the unique identifier of the remote job.

        Returns:
            str: The job UUID string.
        """
        return self._job_id

    @override
    def cancel(self) -> None:
        """Request cancellation of the job.

        Note:
            Cancellation is not yet implemented for remote jobs.
        """
        return

    def _wait_for_job(self, timeout: float) -> tuple[JobStatus, Results | None]:
        """Block until the job ends and return its final status and results.

        Repeatedly calls :meth:`_query_job_progress` until the job
        reaches a terminal state or *timeout* expires, waiting between
        calls with exponential backoff: 2 s, doubling up to 30 s, each
        wait shortened at random by up to 20% so that concurrent jobs
        don't poll in sync. Each change of status is logged at INFO
        level, and each wait at DEBUG level.

        Note:
            Stand-in for ``RemoteConnection._wait_for_job``, proposed for
            Pulser core: Pulser's ``RemoteConnection`` has no waiting
            strategy of its own, and we can't rely on every connection
            throttling its status queries. Once Pulser provides it, call
            it from :meth:`results` instead, and keep this method as the
            fallback for connections that don't support it. Delete it
            once every connection does.

        Args:
            timeout (float): Maximum seconds to wait; ``math.inf`` waits
                indefinitely.

        Returns:
            tuple[JobStatus, Results | None]: The final status, and the
            results if the job is DONE.

        Raises:
            TimeoutError: If the job does not end within *timeout* seconds.
        """
        deadline = time.monotonic() + timeout
        delay = _POLL_INITIAL_SECONDS
        last_status: JobStatus | None = None
        while True:
            status, results = self._query_job_progress()
            if status != last_status:
                logger.info("Job %s is %s.", self.job_id(), status.name)
                last_status = status
            if status in {JobStatus.DONE, JobStatus.ERROR, JobStatus.CANCELED}:
                return status, results
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(
                    f"Job {self.job_id()} did not complete within {timeout} seconds."
                )
            wait = min(delay * _JITTER_RNG.uniform(0.8, 1), remaining)
            logger.debug(
                "Job %s is %s, checking again in %.1f s.", self.job_id(), status.name, wait
            )
            time.sleep(wait)
            delay = min(2 * delay, _POLL_MAX_SECONDS)

    @override
    def results(self, timeout: float = math.inf) -> Results:
        """Block until the remote job completes and return its result.

        Waits for the job to end with :meth:`_wait_for_job`, then
        returns its results, or raises if it failed or was cancelled.

        Args:
            timeout (float): Maximum seconds to wait.
                Defaults to ``math.inf`` (wait indefinitely).

        Returns:
            Results: The result produced by the remote job.

        Raises:
            TimeoutError: If the job does not complete within *timeout*
                seconds.
            JobFailedError: If the job reached ERROR status.
            JobCancelledError: If the job was CANCELED.
        """
        status, results = self._wait_for_job(timeout)
        if status == JobStatus.ERROR:
            raise JobFailedError(f"Job {self.job_id()} failed.")
        if status == JobStatus.CANCELED:
            raise JobCancelledError(f"Job {self.job_id()} was cancelled.")
        assert results is not None
        return results

    @classmethod
    def _from_remote_results(
        cls,
        remote_results: remote.RemoteResults,
        position: int = -1,
        expected_job_count: int | None = None,
    ) -> Job[Results]:
        """Construct a :class:`_RemoteJob` from a RemoteResults object.

        Extracts the connection, job ID, and batch ID from an existing
        :class:`~pulser.backend.remote.RemoteResults` instance. Only the
        selected job is tracked; the other jobs of the batch are ignored.

        Args:
            remote_results (remote.RemoteResults): The RemoteResults
                object returned by a Pulser backend submission.
            position (int): Index into ``remote_results.job_ids`` to
                select the job. Defaults to ``-1`` (last job).
            expected_job_count (int | None): If given, a warning is logged
                when the batch holds a different number of jobs.
                This is checked first, so the warning is also logged when
                one of the errors below is then raised.

        Returns:
            Job[Results]: A :class:`_RemoteJob` connected to the
            selected job.

        Raises:
            ValueError: If ``remote_results`` holds no job.
            IndexError: If *position* is out of range for
                ``remote_results.job_ids``.
        """
        batch_id = remote_results.batch_id
        # Read once: without stored job ids, each read queries the connection.
        job_ids = remote_results.job_ids
        if expected_job_count is not None and len(job_ids) != expected_job_count:
            logger.warning(
                "Expected %d job(s), got %d in batch %r.",
                expected_job_count,
                len(job_ids),
                batch_id,
            )
        if not job_ids:
            msg = f"No job in batch {batch_id!r}."
            raise ValueError(msg)
        try:
            job_id = job_ids[position]
        except IndexError as err:
            msg = f"No job at index {position} in batch {batch_id!r}."
            raise IndexError(msg) from err
        return cls(remote_results._connection, job_id, batch_id=batch_id)


def retrieve_remote_job(
    connection: remote.RemoteConnection,
    job_id: str,
    *,
    batch_id: str = "",
) -> Job[Results]:
    """Retrieve a previously submitted remote job by its identifiers.

    Use this to reconnect to a job in a new session, or to monitor a
    job submitted outside the current context.

    Note:
        The *batch_id* argument is required by some
        ``RemoteConnection`` implementations (e.g.
        ``PasqalCloudConnection``) to query job progress. Use
        :func:`get_batch_id` to recover the batch ID from an existing
        :class:`Job` if needed.

        This dependency on *batch_id* is temporary and will be removed
        once ``RemoteConnection`` supports direct lookup by job ID
        alone.

    Args:
        connection (remote.RemoteConnection): The remote connection
            through which to query the job.
        job_id (str): The UUID of the job to retrieve.
        batch_id (str): The batch identifier the job belongs to.
            Defaults to an empty string.

    Returns:
        Job[Results]: A :class:`_RemoteJob` connected to the
        specified job.
    """
    return _RemoteJob(connection, job_id, batch_id=batch_id)


def get_batch_id(job: Job[Results]) -> str:
    """Return the batch ID associated with a remote job.

    Temporary utility for cases where *batch_id* must be persisted
    and later passed to :func:`retrieve_remote_job`. Will be
    deprecated once ``RemoteConnection`` supports direct job lookup
    by job ID alone.

    Args:
        job (Job[Results]): Any :class:`Job` instance.

    Returns:
        str: The batch ID if *job* is a :class:`_RemoteJob`,
        otherwise an empty string.
    """
    if isinstance(job, _RemoteJob):
        return job._batch_id
    return ""
