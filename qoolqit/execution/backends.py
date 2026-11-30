"""Backends to run quantum programs on local/remote emulators and QPUs.

Pulser backends require a compiled sequence at initialization. QoolQit backends
lift this limitation: they instantiate the underlying Pulser backend in `run`,
from the `QuantumProgram` being executed, so the same backend can run many programs.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import (
    TYPE_CHECKING,
    Any,
    Concatenate,
    Generic,
    Literal,
    ParamSpec,
    Protocol,
    TypeAlias,
    TypeVar,
    overload,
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

if TYPE_CHECKING:
    # Only for the return types of `from_name`: these optional packages are imported lazily.
    from emu_mps import MPSBackend  # noqa: TID251
    from emu_sv import SVBackend  # noqa: TID251
    from pasqal_cloud.backends import (  # noqa: TID251
        RemoteEmuFreeBackend,
        RemoteMPSBackend,
        RemoteSVBackend,
    )
    from pulser_simulation import QutipBackendV2  # noqa: TID251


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
        backend_type: backend type. Must be a subtype of `pulser.backend.EmulatorBackend`.
        emulation_config: optional emulation config. If None,
            [`default_emulation_config`][qoolqit.execution.LocalEmulator.default_emulation_config]
            is used.
        num_shots: number of bitstrings sampled from the final quantum state.
            If None, `default_num_shots` of the
            [`EmulationConfig`][qoolqit.execution.EmulationConfig] is used.

    Examples:
        ```python
        from qoolqit.execution import LocalEmulator, BackendType
        backend = LocalEmulator(backend_type=BackendType.QutipBackendV2)
        job = backend.run(program)
        results = job.results()
        ```
    """

    def __init__(
        self,
        *,
        backend_type: type[EmulatorBackend] | None = None,
        emulation_config: EmulationConfig | None = None,
        num_shots: int | None = None,
    ) -> None:
        """Instantiate a LocalEmulator."""
        super().__init__(num_shots=num_shots)
        backend_type = backend_type or from_name("qutip")
        if not issubclass(backend_type, EmulatorBackend):
            raise TypeError(
                "Error in `LocalEmulator`: `backend_type` must be a EmulatorBackend type."
            )
        self._backend_type = backend_type
        self._emulation_config = self.validate_emulation_config(emulation_config)
        self._runner = Backend(backend_type, config=self._emulation_config)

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
        backend_type: backend type. Must be a subtype of both
            `pulser.backend.remote.RemoteBackend` and `pulser.backend.EmulatorBackend`.
            If None, `BackendType.RemoteEmuFreeBackend` is used (requires `pasqal-cloud`).
        connection: connection to execute the program on remote backends.
        emulation_config: optional emulation config. If None,
            [`default_emulation_config`][qoolqit.execution.RemoteEmulator.default_emulation_config]
            is used.
        num_shots: number of bitstrings sampled from the final quantum state.
            If None, `default_num_shots` of the
            [`EmulationConfig`][qoolqit.execution.EmulationConfig] is used.

    Note:
        The Pasqal remote emulator backends (`RemoteEmuFreeBackend`, `RemoteSVBackend`,
        `RemoteMPSBackend`) are provided by the `pasqal-cloud` package, which is not installed
        with QoolQit. Install it with `pip install pasqal-cloud`, or with
        `pip install "qoolqit[extras]"`.

    Examples:
        ```python
        from pasqal_cloud import PasqalCloudConnection
        from qoolqit.execution import RemoteEmulator, BackendType
        connection = PasqalCloudConnection(username=..., password=..., project_id=...)
        backend = RemoteEmulator(
            backend_type=BackendType.RemoteEmuFreeBackend, connection=connection
        )
        job = backend.run(program)
        ```
        See [`run`][qoolqit.execution.RemoteEmulator.run] to retrieve the results.
    """

    def __init__(
        self,
        *,
        backend_type: type[EmulatorBackend] | None = None,
        connection: RemoteConnection,
        emulation_config: EmulationConfig | None = None,
        num_shots: int | None = None,
    ) -> None:
        """Instantiate a RemoteEmulator."""
        super().__init__(num_shots=num_shots)
        # Resolved lazily: only this default requires `pasqal-cloud`.
        # Typed `Any`: "subtype of both RemoteBackend and EmulatorBackend" is checked at runtime.
        resolved_type: Any = backend_type or BackendType.RemoteEmuFreeBackend
        if not (
            isinstance(resolved_type, type)
            and issubclass(resolved_type, RemoteBackend)
            and issubclass(resolved_type, EmulatorBackend)
        ):
            raise TypeError(
                "Error in `RemoteEmulator`: `backend_type` must be a subtype of both "
                "`RemoteBackend` and `EmulatorBackend`."
            )
        # Annotated: mypy can't infer these attributes here ("Cannot determine type").
        self._backend_type: Any = resolved_type
        self._connection: RemoteConnection = self.validate_connection(connection)
        self._emulation_config: EmulationConfig = self.validate_emulation_config(emulation_config)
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


EmulatorName = Literal["qutip", "emu_sv", "emu_mps"]
"""Names of the emulators available through [`Emulator`][qoolqit.execution.Emulator]."""

# Names of the Pulser backends in `pulser.backends`, resolved lazily so that optional
# packages (`emu_sv`, `emu_mps`, `pasqal_cloud`) are only imported when used.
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


class Emulator:
    """Run QoolQit `QuantumProgram`s on Pasqal emulators, locally or remotely.

    Picks the emulator by name, and runs it locally if no `connection` is given, remotely
    otherwise. It wraps a [`LocalEmulator`][qoolqit.execution.LocalEmulator] or a
    [`RemoteEmulator`][qoolqit.execution.RemoteEmulator], which give full control over
    the Pulser backend used.

    | `emulator_name` | Local backend    | Remote backend         |
    |-----------------|------------------|------------------------|
    | `"qutip"`       | `QutipBackendV2` | `RemoteEmuFreeBackend` |
    | `"emu_sv"`      | `SVBackend`      | `RemoteSVBackend`      |
    | `"emu_mps"`     | `MPSBackend`     | `RemoteMPSBackend`     |

    Args:
        emulator_name: name of the emulator, see the table above.
        connection: optional connection to submit jobs to remote emulators, through
            [Pasqal Cloud](https://docs.pasqal.com/cloud/set-up/) or one of the
            [third-party cloud providers](https://docs.pasqal.com/third-party-cloud-providers/#create-a-connection).
            If None, the emulator runs locally. Remote emulators require the `pasqal-cloud`
            package: `pip install pasqal-cloud`, or `pip install "qoolqit[extras]"`.
        emulation_config: optional emulation config. If None, the default config of the
            underlying [`LocalEmulator`][qoolqit.execution.LocalEmulator] or
            [`RemoteEmulator`][qoolqit.execution.RemoteEmulator] is used.
        num_shots: number of bitstrings sampled from the final quantum state.
            If None, `default_num_shots` of the
            [`EmulationConfig`][qoolqit.execution.EmulationConfig] is used.

    Raises:
        ValueError: if `emulator_name` is not a valid emulator name.
        AttributeError: if the package providing the selected backend is not installed
            (e.g. `emu-mps` for `"emu_mps"`, `pasqal-cloud` for remote emulators).

    Examples:
        Run locally:
        ```python
        from qoolqit.execution import Emulator
        emulator = Emulator(emulator_name="emu_mps")
        job = emulator.run(program)
        results = job.results()
        ```

        Run remotely:
        ```python
        from pasqal_cloud import PasqalCloudConnection
        from qoolqit.execution import Emulator
        connection = PasqalCloudConnection(username=..., password=..., project_id=...)
        emulator = Emulator(emulator_name="emu_mps", connection=connection)
        job = emulator.run(program)
        ```
        See [`RemoteEmulator.run`][qoolqit.execution.RemoteEmulator.run] to retrieve the
        results of remote jobs.
    """

    def __init__(
        self,
        *,
        emulator_name: EmulatorName = "qutip",
        connection: RemoteConnection | None = None,
        emulation_config: EmulationConfig | None = None,
        num_shots: int | None = None,
    ) -> None:
        """Instantiate an Emulator."""
        if emulator_name not in _LOCAL_BACKENDS:
            raise ValueError(
                f"Error in `Emulator`: `emulator_name` must be one of {list(_LOCAL_BACKENDS)}, "
                f"got {emulator_name!r}."
            )
        # Typed `Any`: LocalEmulator / RemoteEmulator check the backend type at runtime.
        pulser_backend_type: Any = from_name(emulator_name, remote=connection is not None)

        self._emulator: LocalEmulator | RemoteEmulator
        if connection is None:
            self._emulator = LocalEmulator(
                backend_type=pulser_backend_type,
                emulation_config=emulation_config,
                num_shots=num_shots,
            )
        else:
            self._emulator = RemoteEmulator(
                backend_type=pulser_backend_type,
                connection=connection,
                emulation_config=emulation_config,
                num_shots=num_shots,
            )

    def run(self, program: QuantumProgram) -> job.Job[Results]:
        """Run a compiled QuantumProgram and return a job handler.

        Local emulators run synchronously, see
        [`LocalEmulator.run`][qoolqit.execution.LocalEmulator.run]. Remote emulators return
        as soon as the job is submitted, see
        [`RemoteEmulator.run`][qoolqit.execution.RemoteEmulator.run].

        Args:
            program: the compiled quantum program to run.

        Returns:
            A `Job` handler, to check the status and retrieve the results.
        """
        return self._emulator.run(program)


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
        self._backend_type = QPUBackend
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


@overload
def from_name(
    name: Literal["qutip"], *, remote: Literal[False] = False
) -> type[QutipBackendV2]: ...
@overload
def from_name(name: Literal["emu_sv"], *, remote: Literal[False] = False) -> type[SVBackend]: ...
@overload
def from_name(name: Literal["emu_mps"], *, remote: Literal[False] = False) -> type[MPSBackend]: ...
@overload
def from_name(name: Literal["qutip"], *, remote: Literal[True]) -> type[RemoteEmuFreeBackend]: ...
@overload
def from_name(name: Literal["emu_sv"], *, remote: Literal[True]) -> type[RemoteSVBackend]: ...
@overload
def from_name(name: Literal["emu_mps"], *, remote: Literal[True]) -> type[RemoteMPSBackend]: ...
@overload
def from_name(name: EmulatorName, *, remote: bool = False) -> type[PulserBackend]: ...
def from_name(name: EmulatorName, *, remote: bool = False) -> type[PulserBackend]:
    """Return the Pulser emulator backend type with the given name.

    Meant to be given to [`Backend`][qoolqit.execution.Backend]: type checkers and IDEs then
    infer the arguments of the selected backend. The optional package providing the backend
    is only imported when this function is called.

    | `name`      | `remote=False`   | `remote=True`          |
    |-------------|------------------|------------------------|
    | `"qutip"`   | `QutipBackendV2` | `RemoteEmuFreeBackend` |
    | `"emu_sv"`  | `SVBackend`      | `RemoteSVBackend`      |
    | `"emu_mps"` | `MPSBackend`     | `RemoteMPSBackend`     |

    Args:
        name: name of the emulator, see the table above.
        remote: whether to return the remote backend, run through a `connection`.
            Remote backends require the `pasqal-cloud` package: `pip install pasqal-cloud`,
            or `pip install "qoolqit[extras]"`.

    Returns:
        The Pulser backend type.

    Raises:
        ValueError: if `name` is not a valid emulator name.
        AttributeError: if the package providing the backend is not installed
            (e.g. `emu-mps` for `"emu_mps"`, `pasqal-cloud` for remote emulators).

    Examples:
        ```python
        from qoolqit.execution import Backend, from_name
        local = Backend(from_name("emu_mps"), config=EmulationConfig(...))
        remote = Backend(from_name("emu_mps", remote=True), connection=connection)
        ```
    """
    backends = _REMOTE_BACKENDS if remote else _LOCAL_BACKENDS
    if name not in backends:
        raise ValueError(
            f"Error in `from_name`: `name` must be one of {list(backends)}, got {name!r}."
        )
    backend_type: type[PulserBackend] = getattr(BackendType, backends[name])
    return backend_type


class Backend(Generic[P, Q]):
    """Run QoolQit `QuantumProgram`s on any Pulser backend.

    Thin wrapper around a Pulser backend: it takes the same arguments as the Pulser
    backend, except `sequence`, which comes from the program given to `run`.
    Type checkers and IDEs infer the arguments of `__init__` and `run` from `backend_type`.
    Get emulator backend types by name with [`from_name`][qoolqit.execution.from_name].
    Prefer it, or a direct import, to `BackendType.<name>`: except for `QPUBackend` and
    `QutipBackendV2`, `BackendType` attributes are typed as the abstract Pulser `Backend`.

    Args:
        backend_type: the Pulser backend type, subtype of `pulser.backend.abc.Backend`.
        *args: positional arguments of `backend_type`, after `sequence`.
        **kwargs: keyword arguments of `backend_type`.

    Raises:
        TypeError: if `backend_type` is not a Pulser backend type.

    Examples:
        ```python
        from pulser.backend.qpu import QPUBackend
        from qoolqit.execution import Backend, BackendConfig, EmulationConfig, from_name

        local = Backend(from_name("qutip"), config=EmulationConfig(...))
        results = local.run(program).results()

        remote = Backend(from_name("emu_mps", remote=True), connection=connection)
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
            if len(out.job_ids) != 1:
                raise ValueError(
                    f"Error in `Backend.run`: expected a single job, got {len(out.job_ids)}."
                )
            return job._RemoteJob._from_remote_results(out)
        if isinstance(out, Results):
            return job._LocalJob(out)
        raise TypeError(
            "Error in `Backend.run`: expected the Pulser backend to return `Results` or "
            f"`RemoteResults`, got {type(out)}."
        )
