"""Backends to run quantum programs on local/remote emulators and QPUs.

Pulser backends require a compiled sequence at initialization. QoolQit backends
lift this limitation: they instantiate the underlying Pulser backend in `run`,
from the `QuantumProgram` being executed, so the same backend can run many programs.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import (
    Any,
    Concatenate,
    Generic,
    Literal,
    ParamSpec,
    Protocol,
    TypeAlias,
    TypeVar,
)

import pulser
import pulser.backends as BackendType
from pulser.backend import BackendConfig, BitStrings, Results
from pulser.backend.abc import Backend as PulserBackend
from pulser.backend.abc import EmulatorBackend
from pulser.backend.config import EmulationConfig
from pulser.backend.qpu import QPUBackend
from pulser.backend.remote import RemoteBackend, RemoteConnection, RemoteResults

from qoolqit.execution import job
from qoolqit.program import QuantumProgram

EmulatorName = Literal["qutip", "emu_sv", "emu_mps"]
"""Names of the emulators, accepted as `backend_type` by
[`LocalEmulator`][qoolqit.execution.LocalEmulator] and
[`RemoteEmulator`][qoolqit.execution.RemoteEmulator]."""

# Emulator name to backend name in `pulser.backends`, resolved lazily so that
# optional packages (`emu_sv`, `emu_mps`) are only imported when used.
_LOCAL_BACKENDS: dict[EmulatorName, str] = {
    "qutip": "QutipBackendV2",
    "emu_sv": "SVBackend",
    "emu_mps": "MPSBackend",
}
_REMOTE_BACKENDS: dict[EmulatorName, str] = {
    "qutip": "RemoteEmuFreeBackend",
    "emu_sv": "RemoteSVBackend",
    "emu_mps": "RemoteMPSBackend",
}


def _from_name(name: EmulatorName, *, remote: bool) -> type[PulserBackend]:
    """Return the Pulser backend type for an emulator name.

    Raises:
        ValueError: if `name` is not a valid emulator name.
        AttributeError: if the package providing the backend is not installed
            (`emu-sv` for `"emu_sv"`, `emu-mps` for `"emu_mps"`).
    """
    names = _REMOTE_BACKENDS if remote else _LOCAL_BACKENDS
    if name not in names:
        raise ValueError(
            f"`backend_type` must be a backend type or one of {list(names)}, got {name!r}."
        )
    backend_type: type[PulserBackend] = getattr(BackendType, names[name])
    return backend_type


class PulserEmulatorBackend:
    """Base class for QoolQit emulator backends (local and remote).

    Provides the shared emulation config handling, ensuring bitstrings are always sampled.

    Args:
        num_shots: number of bitstrings sampled from the final quantum state.
            If None, `default_num_shots` of the
            [`EmulationConfig`][qoolqit.execution.EmulationConfig] is used.
    """

    def __init__(self, num_shots: int | None = None) -> None:
        """Initialize the backend with the number of shots."""
        self._num_shots = num_shots

    def validate_emulation_config(
        self, emulation_config: EmulationConfig | None
    ) -> EmulationConfig:
        """Return a valid emulation config, ensuring bitstrings are sampled.

        Args:
            emulation_config: optional emulation config.
                If None, `default_emulation_config` is used.

        Returns:
            The default config if `emulation_config` is None. Otherwise `emulation_config`,
            with a `BitStrings` observable added if missing. In both cases, `default_num_shots`
            is set to `num_shots` when provided.
        """
        if emulation_config is None:
            emulation_config = self.default_emulation_config()
        else:
            has_bitstrings = any(
                isinstance(obs, BitStrings) for obs in emulation_config.observables
            )
            if not has_bitstrings:
                updated_obs = (*emulation_config.observables, BitStrings(num_shots=self._num_shots))
                emulation_config = emulation_config.with_changes(observables=updated_obs)

        if self._num_shots is not None:
            emulation_config = emulation_config.with_changes(default_num_shots=self._num_shots)

        return emulation_config

    def default_emulation_config(self) -> EmulationConfig:
        """Return the default emulation config, shared by all emulators.

        It only asks for the final bitstrings, sampled `num_shots` times.
        """
        return EmulationConfig(observables=(BitStrings(num_shots=self._num_shots),))


class PulserRemoteBackend:
    """Base class for QoolQit remote backends (remote emulators and QPUs).

    Provides validation of the `RemoteConnection` used to submit jobs.
    """

    @staticmethod
    def validate_connection(connection: RemoteConnection) -> RemoteConnection:
        """Validate the connection required by remote emulators and QPUs.

        Remote emulators and QPUs require a `pulser.backend.remote.RemoteConnection`, or a
        subclass, to send jobs. Validation also happens inside the backend. Early validation
        just makes the error easier to understand.

        Args:
            connection: the connection to validate.

        Returns:
            The same `connection`, if valid.

        Raises:
            TypeError: if `connection` is not a `RemoteConnection`.
        """
        if not isinstance(connection, RemoteConnection):
            raise TypeError(f"""Error in `PulserRemoteBackend`:
                `connection` must be of type {RemoteConnection}.""")
        return connection


class LocalEmulator(PulserEmulatorBackend):
    """Run QoolQit `QuantumProgram`s on Pasqal local emulator backends.

    Args:
        backend_type: emulator name, or backend type, subtype of
            `pulser.backend.EmulatorBackend`. `"emu_sv"` and `"emu_mps"` require
            `pip install "qoolqit[extras]"`.

            | `backend_type` | Pulser backend   |
            |----------------|------------------|
            | `"qutip"`      | `QutipBackendV2` |
            | `"emu_sv"`     | `SVBackend`      |
            | `"emu_mps"`    | `MPSBackend`     |
        emulation_config: optional emulation config. If None,
            [`default_emulation_config`][qoolqit.execution.LocalEmulator.default_emulation_config]
            is used.
        num_shots: number of bitstrings sampled from the final quantum state.
            If None, `default_num_shots` of the
            [`EmulationConfig`][qoolqit.execution.EmulationConfig] is used.

    Examples:
        ```python
        from qoolqit.execution import LocalEmulator
        backend = LocalEmulator(backend_type="qutip")
        job = backend.run(program)
        results = job.results()
        ```
    """

    def __init__(
        self,
        *,
        backend_type: type[EmulatorBackend] | EmulatorName = "qutip",
        emulation_config: EmulationConfig | None = None,
        num_shots: int | None = None,
    ) -> None:
        """Instantiate a LocalEmulator."""
        super().__init__(num_shots=num_shots)
        resolved_type = (
            _from_name(backend_type, remote=False)
            if isinstance(backend_type, str)
            else backend_type
        )
        if not (isinstance(resolved_type, type) and issubclass(resolved_type, EmulatorBackend)):
            raise TypeError(
                "Error in `LocalEmulator`: `backend_type` must be a EmulatorBackend type."
            )
        self._emulation_config = self.validate_emulation_config(emulation_config)
        self._runner = Backend(resolved_type, config=self._emulation_config)

    def run(self, program: QuantumProgram) -> job.Job[Results]:
        """Run a compiled QuantumProgram and return a job handler.

        Args:
            program: the compiled quantum program to run.

        Returns:
            A `Job` handler, to retrieve the results with `job.results()`.

        Note:
            `LocalEmulator` runs synchronously: `run` waits for the job to be done before
            returning, so `job.results()` can be called directly, without checking the status.
            This may become asynchronous in a future version.
        """
        return self._runner.run(program)


class RemoteEmulator(PulserEmulatorBackend, PulserRemoteBackend):
    """Run QoolQit `QuantumProgram`s on Pasqal remote emulator backends.

    Works like [`LocalEmulator`][qoolqit.execution.LocalEmulator], but requires a `connection`
    to submit jobs, either through [Pasqal Cloud](https://docs.pasqal.com/cloud/set-up/) or
    through one of the
    [third-party cloud providers](https://docs.pasqal.com/third-party-cloud-providers/#create-a-connection).

    Args:
        backend_type: emulator name, or backend type, subtype of both
            `pulser.backend.remote.RemoteBackend` and `pulser.backend.EmulatorBackend`.
            Names resolve to the Pasqal Cloud backends:

            | `backend_type` | Pulser backend         |
            |----------------|------------------------|
            | `"qutip"`      | `RemoteEmuFreeBackend` |
            | `"emu_sv"`     | `RemoteSVBackend`      |
            | `"emu_mps"`    | `RemoteMPSBackend`     |
        connection: connection to execute the program on remote backends.
        emulation_config: optional emulation config. If None,
            [`default_emulation_config`][qoolqit.execution.RemoteEmulator.default_emulation_config]
            is used.
        num_shots: number of bitstrings sampled from the final quantum state.
            If None, `default_num_shots` of the
            [`EmulationConfig`][qoolqit.execution.EmulationConfig] is used.

    Examples:
        ```python
        from pasqal_cloud import PasqalCloudConnection
        from qoolqit.execution import RemoteEmulator
        connection = PasqalCloudConnection(username=..., password=..., project_id=...)
        backend = RemoteEmulator(backend_type="qutip", connection=connection)
        job = backend.run(program)
        ```
        See [`run`][qoolqit.execution.RemoteEmulator.run] to retrieve the results.
    """

    def __init__(
        self,
        *,
        backend_type: type[RemoteBackend] | EmulatorName = "qutip",
        connection: RemoteConnection,
        emulation_config: EmulationConfig | None = None,
        num_shots: int | None = None,
    ) -> None:
        """Instantiate a RemoteEmulator."""
        super().__init__(num_shots=num_shots)
        resolved_type = (
            _from_name(backend_type, remote=True) if isinstance(backend_type, str) else backend_type
        )
        if not (
            isinstance(resolved_type, type)
            and issubclass(resolved_type, RemoteBackend)
            and issubclass(resolved_type, EmulatorBackend)
        ):
            raise TypeError(
                "Error in `RemoteEmulator`: `backend_type` must be a subtype of both "
                "`RemoteBackend` and `EmulatorBackend`."
            )
        # Annotated: mypy can't infer these after narrowing `resolved_type` to both
        # RemoteBackend and EmulatorBackend ("Cannot determine type").
        self._connection: RemoteConnection = self.validate_connection(connection)
        self._emulation_config = self.validate_emulation_config(emulation_config)
        self._runner: Backend[..., ...] = Backend(
            resolved_type, connection=self._connection, config=self._emulation_config
        )

    def run(self, program: QuantumProgram) -> job.Job[Results]:
        """Submit a compiled QuantumProgram and return a job handler.

        `run` returns as soon as the job is submitted, the job runs remotely.

        Args:
            program: the compiled quantum program to run.

        Returns:
            A `Job` handler, to check the status and retrieve the results.

        Examples:
            Wait for the results, with a timeout. On timeout the job keeps running,
            and `job.results()` can be called again later:
            ```python
            job = backend.run(program)
            try:
                results = job.results(timeout=600)
            except TimeoutError:
                print(f"Job {job.job_id()} still running")
            ```

            Check the status without blocking:
            ```python
            job = backend.run(program)
            job.get_status()  # e.g. JobStatus.PENDING
            job.has_ended()  # True once DONE, ERROR or CANCELED
            results = job.results()  # blocks until the job has ended
            ```

            Reconnect later, for long jobs (e.g. QPU queues), possibly from a new session:
            ```python
            from qoolqit.execution import get_batch_id, retrieve_remote_job
            job = backend.run(program)
            job_id, batch_id = job.job_id(), get_batch_id(job)  # store these
            # later
            job = retrieve_remote_job(connection, job_id, batch_id=batch_id)
            results = job.results()
            ```
        """
        # Each run submits a single job, in a new batch.
        return self._runner.run(program, wait=False)


class QPU(PulserRemoteBackend):
    """Execute QoolQit QuantumPrograms on Pasqal quantum processing units.

    Runs on actual QPU hardware and requires an authenticated `connection`.

    Args:
        connection: Authenticated connection to the remote QPU backend.
        num_shots: Number of runs of the program on the QPU. Required.

    Examples:
        Using Pasqal Cloud:
        ```python
        from pasqal_cloud import PasqalCloudConnection
        from qoolqit.execution import QPU
        connection = PasqalCloudConnection(username=..., password=..., project_id=...)
        backend = QPU(connection=connection, num_shots=100)
        job = backend.run(program)
        ```

        Using Atos MyQLM:
        ```python
        from pulser_myqlm import PulserQLMConnection
        from qoolqit.execution import QPU
        connection = PulserQLMConnection()
        backend = QPU(connection=connection, num_shots=100)
        job = backend.run(program)
        ```
        See [`run`][qoolqit.execution.QPU.run] to retrieve the results.

    Note:
        Contact your quantum computing provider for credentials and connection setup:

        - [Pasqal Cloud](https://docs.pasqal.com/cloud/set-up/)
        - [Third-party cloud providers](https://docs.pasqal.com/third-party-cloud-providers/#create-a-connection)
        - [Atos MyQLM Framework](https://github.com/pasqal-io/Pulser-myQLM)
    """

    def __init__(
        self,
        *,
        connection: RemoteConnection,
        num_shots: int | None = None,
    ) -> None:
        """Instantiate a QPU backend."""
        self._connection = self.validate_connection(connection)
        if num_shots is None:
            raise ValueError(
                """Number of shots must be provided to use the QPU backend.
                Please specify `num_shots` when creating the QPU instance.
                For example: QPU(connection=..., num_shots=100)""",
            )
        self._config = BackendConfig(default_num_shots=num_shots)
        self._runner = Backend(QPUBackend, self._connection, config=self._config)

    def run(self, program: QuantumProgram) -> job.Job[Results]:
        """Submit a compiled QuantumProgram and return a job handler.

        `run` returns as soon as the job is submitted, the job runs remotely.

        Args:
            program: the compiled quantum program to run.

        Returns:
            A `Job` handler, to check the status and retrieve the results.

        Examples:
            Wait for the results, with a timeout. On timeout the job keeps running,
            and `job.results()` can be called again later:
            ```python
            job = backend.run(program)
            try:
                results = job.results(timeout=600)
            except TimeoutError:
                print(f"Job {job.job_id()} still running")
            ```

            Check the status without blocking:
            ```python
            job = backend.run(program)
            job.get_status()  # e.g. JobStatus.PENDING
            job.has_ended()  # True once DONE, ERROR or CANCELED
            results = job.results()  # blocks until the job has ended
            ```

            Reconnect later, for long jobs (e.g. QPU queues), possibly from a new session:
            ```python
            from qoolqit.execution import get_batch_id, retrieve_remote_job
            job = backend.run(program)
            job_id, batch_id = job.job_id(), get_batch_id(job)  # store these
            # later
            job = retrieve_remote_job(connection, job_id, batch_id=batch_id)
            results = job.results()
            ```
        """
        # Each run submits a single job, in a new batch.
        return self._runner.run(program, wait=False)


P = ParamSpec("P")
Q = ParamSpec("Q")
R_co = TypeVar("R_co", covariant=True)


class _HasRun(Protocol[Q, R_co]):
    """Anything with a `run` method. Only used to infer the `run` parameters of a backend."""

    def run(self, *args: Q.args, **kwargs: Q.kwargs) -> R_co: ...


_PulserBackendType: TypeAlias = Callable[Concatenate[pulser.Sequence[Any], P], _HasRun[Q, Any]]
"""A Pulser backend type, built from a sequence plus the init parameters `P`, whose `run`
takes the parameters `Q`."""


class Backend(Generic[P, Q]):
    """Run QoolQit `QuantumProgram`s on any Pulser backend.

    Building block for applications, such as qubo-solver, that design their own
    backend solution on top of QoolQit.

    Thin wrapper around a Pulser backend: it takes the same arguments as the Pulser
    backend, except `sequence`, which comes from the program given to `run`.
    Type checkers and IDEs infer these arguments from `backend_type` when Pulser
    types it precisely (e.g. `QutipBackendV2`, `QPUBackend`). Pulser types
    `BackendType.SVBackend`, `BackendType.MPSBackend` and the remote backends as
    `type[Backend]`, so their arguments are only checked when `run` creates the
    Pulser backend.

    Args:
        backend_type: the Pulser backend type, subtype of `pulser.backend.abc.Backend`.
        *args: positional arguments of `backend_type`, after `sequence`.
        **kwargs: keyword arguments of `backend_type`.

    Raises:
        TypeError: if `backend_type` is not a Pulser backend type.

    Examples:
        ```python
        from pulser.backend import BackendConfig
        from pulser.backend.qpu import QPUBackend
        from qoolqit.execution import BackendType, EmulationConfig
        from qoolqit.execution.backends import Backend

        local = Backend(BackendType.QutipBackendV2, config=EmulationConfig(...))
        results = local.run(program).results()

        remote = Backend(BackendType.RemoteMPSBackend, connection=connection)
        job = remote.run(program, wait=False)

        config = BackendConfig(default_num_shots=100)
        qpu = Backend(QPUBackend, connection=connection, config=config)
        job = qpu.run(program, job_params=[{"runs": 500}])
        ```
    """

    def __init__(
        self,
        backend_type: _PulserBackendType[P, Q],
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> None:
        """Instantiate a Backend."""
        # Stored before the check below narrows `backend_type` and loses `P` and `Q`.
        self._backend_type = backend_type
        if not (isinstance(backend_type, type) and issubclass(backend_type, PulserBackend)):
            raise TypeError(
                "Error in `Backend`: `backend_type` must be a `pulser.backend.abc.Backend` subtype."
            )
        self._args = args
        self._kwargs = kwargs
        self._backend: PulserBackend | None = None

    def run(self, program: QuantumProgram, *args: Q.args, **kwargs: Q.kwargs) -> job.Job[Results]:
        """Run a compiled QuantumProgram and return a job handler.

        Args:
            program: the compiled quantum program to run.
            *args: positional arguments of the Pulser backend's `run`.
            **kwargs: keyword arguments of the Pulser backend's `run`.

        Returns:
            A `Job` handler, to check the status and retrieve the results.

        Raises:
            ValueError: if the Pulser backend submitted more than one job.
            TypeError: if the Pulser backend returned neither `Results` nor `RemoteResults`
                (e.g. a sequence of results).
        """
        backend = self._backend_type(program.compiled_sequence, *self._args, **self._kwargs)
        assert isinstance(backend, PulserBackend)
        self._backend = backend
        out = backend.run(*args, **kwargs)
        if isinstance(out, RemoteResults):
            # Read once: without stored job ids, each read queries the connection.
            job_ids = out.job_ids
            if len(job_ids) != 1:
                raise ValueError(
                    f"Error in `Backend.run`: expected a single job, got {len(job_ids)} "
                    f"in batch {out.batch_id!r}."
                )
            return job._RemoteJob(out._connection, job_ids[0], batch_id=out.batch_id)
        if isinstance(out, Results):
            return job._LocalJob(out)
        raise TypeError(
            "Error in `Backend.run`: expected the Pulser backend to return `Results` or "
            f"`RemoteResults`, got {type(out)}."
        )
