from __future__ import annotations

import json
from collections.abc import Sequence
from unittest.mock import MagicMock, PropertyMock

import pytest
from pasqal_cloud.backends import RemoteEmulatorBackend
from pulser.backend import BitStrings, EmulationConfig, EmulatorBackend, Results
from pulser.backend.config import BackendConfig
from pulser.backend.qpu import QPUBackend
from pulser.backend.remote import JobParams, RemoteConnection, RemoteResults
from pulser.sequence import Sequence as PulserSequence

from qoolqit.execution import (
    QPU,
    Backend,
    BackendType,
    Emulator,
    EmulatorName,
    LocalEmulator,
    RemoteEmulator,
    from_name,
)
from qoolqit.execution.job import _LocalJob, _RemoteJob
from qoolqit.program import QuantumProgram


class TestBackends:
    mock_connection = MagicMock(spec=RemoteConnection)
    mock_config = MagicMock(spec=EmulationConfig)
    mock_sequence = MagicMock(spec=PulserSequence)
    mock_program_compiled = MagicMock(spec=QuantumProgram, _compiled_sequence=mock_sequence)
    mock_program_not_compiled = MagicMock(
        spec=QuantumProgram, _compiled_sequence=None, is_compiled=False
    )

    class MockEmulatorBackend(EmulatorBackend):
        run_calls = 0
        default_config = EmulationConfig(observables=(BitStrings(),))

        @staticmethod
        def validate_sequence(sequence: PulserSequence, mimic_qpu: bool = False) -> None:
            pass

        def run(self) -> Results | Sequence[Results]:
            self.run_calls += 1
            return MagicMock(spec=Results)

    class MockRemoteEmulatorBackend(RemoteEmulatorBackend):
        run_calls = 0
        default_config = EmulationConfig(observables=(BitStrings(),))

        @staticmethod
        def validate_sequence(sequence: PulserSequence, mimic_qpu: bool = False) -> None:
            pass

        def run(
            self, job_params: list[JobParams] | None = None, wait: bool = False
        ) -> RemoteResults:
            self.run_calls += 1
            mock = MagicMock(spec=RemoteResults, _connection=MagicMock(spec=RemoteConnection))
            type(mock).job_ids = PropertyMock(return_value=["job_id1"])
            return mock

    def test_default_backend(self) -> None:
        backend = LocalEmulator(backend_type=self.MockEmulatorBackend)
        assert backend._backend_type is self.MockEmulatorBackend
        assert backend._num_shots is None

    def test_default_remote_backend(self) -> None:
        backend = RemoteEmulator(
            backend_type=self.MockRemoteEmulatorBackend, connection=self.mock_connection
        )
        assert backend._backend_type is self.MockRemoteEmulatorBackend
        assert backend._connection is self.mock_connection
        assert backend._num_shots is None

    def test_emulator_backend_with_config(self) -> None:
        config: EmulationConfig = EmulationConfig(observables=(BitStrings(num_shots=1117),))
        backend = LocalEmulator(backend_type=self.MockEmulatorBackend, emulation_config=config)

        # convert configs to str
        expected_config_repr = config.to_abstract_repr()
        config_repr = backend._emulation_config.to_abstract_repr()
        assert config_repr == expected_config_repr

    def test_emulator_backend_with_no_num_shots(self) -> None:
        backend = LocalEmulator(backend_type=self.MockEmulatorBackend, num_shots=123)

        config_repr = json.loads(backend._emulation_config.to_abstract_repr())
        bitstrings_repr = config_repr["observables"][0]
        assert bitstrings_repr["num_shots"] == 123

    def test_emulator_backend_default_config(self) -> None:
        backend = LocalEmulator(backend_type=self.MockEmulatorBackend)

        expected_config = backend.default_emulation_config()
        # convert the expected config to a str
        expected_config_repr = json.loads(expected_config.to_abstract_repr())
        expected_obs_repr = expected_config_repr.pop("observables")

        config = backend._emulation_config
        assert isinstance(config, EmulationConfig)
        # convert the saved config to a str
        config_repr = json.loads(config.to_abstract_repr())
        obs_repr = config_repr.pop("observables")

        assert expected_config_repr == config_repr
        # uuid is expected to be different for each instance
        for obs, expected_obs in zip(obs_repr, expected_obs_repr, strict=True):
            expected_obs.pop("uuid")
            obs.pop("uuid")
            assert obs == expected_obs

    def test_check_backend_type(self) -> None:
        with pytest.raises(match="`backend_type` must be a EmulatorBackend type."):
            LocalEmulator(backend_type=int)  # type: ignore[arg-type]

        with pytest.raises(
            match="`backend_type` must be a subtype of both `RemoteBackend` and `EmulatorBackend`."
        ):
            RemoteEmulator(backend_type=str, connection=self.mock_connection)  # type: ignore[arg-type]

    def test_validate_connection(self) -> None:
        backend = RemoteEmulator(
            backend_type=self.MockRemoteEmulatorBackend, connection=self.mock_connection
        )
        connection = backend.validate_connection(self.mock_connection)
        assert connection is self.mock_connection

        with pytest.raises(
            match=f"""Error in `PulserRemoteBackend`:
                `connection` must be of type {RemoteConnection}."""
        ):
            backend.validate_connection(4.0)  # type: ignore[arg-type]

    def test_local_emulator_run(self) -> None:
        backend = LocalEmulator(backend_type=self.MockEmulatorBackend)
        backend.run(self.mock_program_compiled)
        pulser_backend = backend._runner._backend
        assert isinstance(pulser_backend, self.MockEmulatorBackend)
        # assert called once
        assert pulser_backend.run_calls == 1

    def test_remote_run(self) -> None:
        backend = RemoteEmulator(
            backend_type=self.MockRemoteEmulatorBackend, connection=self.mock_connection
        )
        backend.run(self.mock_program_compiled)
        pulser_backend = backend._runner._backend
        assert isinstance(pulser_backend, self.MockRemoteEmulatorBackend)
        # assert called once
        assert pulser_backend.run_calls == 1

    def test_qpu_init(self) -> None:
        qpu = QPU(connection=self.mock_connection, num_shots=123)
        assert qpu._backend_type == QPUBackend
        assert qpu._connection is self.mock_connection
        config = qpu._config
        assert isinstance(config, BackendConfig)
        assert config.default_num_shots == 123

    def test_qpu_init_no_num_shots(self) -> None:
        with pytest.raises(
            ValueError, match="Number of shots must be provided to use the QPU backend."
        ):
            QPU(connection=self.mock_connection)

    def test_remote_emulator_default_backend_type(self) -> None:
        backend = RemoteEmulator(connection=self.mock_connection)
        assert backend._backend_type is BackendType.RemoteEmuFreeBackend


class TestEmulator:
    mock_connection = MagicMock(spec=RemoteConnection)
    mock_sequence = MagicMock(spec=PulserSequence)
    mock_program_compiled = MagicMock(spec=QuantumProgram, _compiled_sequence=mock_sequence)

    @pytest.mark.parametrize(
        "emulator_name, backend_name",
        [("qutip", "QutipBackendV2"), ("emu_sv", "SVBackend"), ("emu_mps", "MPSBackend")],
    )
    def test_local(self, emulator_name: EmulatorName, backend_name: str) -> None:
        emulator = Emulator(emulator_name=emulator_name)
        assert isinstance(emulator._emulator, LocalEmulator)
        assert emulator._emulator._backend_type is getattr(BackendType, backend_name)

    @pytest.mark.parametrize(
        "emulator_name, backend_name",
        [
            ("qutip", "RemoteEmuFreeBackend"),
            ("emu_sv", "RemoteSVBackend"),
            ("emu_mps", "RemoteMPSBackend"),
        ],
    )
    def test_remote(self, emulator_name: EmulatorName, backend_name: str) -> None:
        emulator = Emulator(emulator_name=emulator_name, connection=self.mock_connection)
        assert isinstance(emulator._emulator, RemoteEmulator)
        assert emulator._emulator._backend_type is getattr(BackendType, backend_name)
        assert emulator._emulator._connection is self.mock_connection

    def test_default(self) -> None:
        emulator = Emulator()
        assert isinstance(emulator._emulator, LocalEmulator)
        assert emulator._emulator._backend_type is BackendType.QutipBackendV2

    @pytest.mark.parametrize("connection", [None, mock_connection])
    def test_invalid_emulator_name(self, connection: RemoteConnection | None) -> None:
        with pytest.raises(ValueError, match="`emulator_name` must be one of"):
            Emulator(emulator_name="foo", connection=connection)  # type: ignore[arg-type]

    @pytest.mark.parametrize("connection", [None, mock_connection])
    def test_forwards_config_and_num_shots(self, connection: RemoteConnection | None) -> None:
        config: EmulationConfig = EmulationConfig(observables=(BitStrings(),))
        emulator = Emulator(connection=connection, emulation_config=config, num_shots=123)
        assert emulator._emulator._num_shots == 123
        emulation_config = emulator._emulator._emulation_config
        assert emulation_config.default_num_shots == 123
        assert any(isinstance(obs, BitStrings) for obs in emulation_config.observables)

    def test_run_delegates(self) -> None:
        emulator = Emulator()
        mock_job = MagicMock()
        mock_emulator = MagicMock(spec=LocalEmulator)
        mock_emulator.run.return_value = mock_job
        emulator._emulator = mock_emulator
        assert emulator.run(self.mock_program_compiled) is mock_job
        mock_emulator.run.assert_called_once_with(self.mock_program_compiled)


class TestBackend:
    """Tests of the generic `Backend` wrapper."""

    mock_sequence = MagicMock(spec=PulserSequence)
    program = MagicMock(spec=QuantumProgram, compiled_sequence=mock_sequence)

    class RecordingBackend(EmulatorBackend):
        """Local backend recording its init and run arguments."""

        default_config = EmulationConfig(observables=(BitStrings(),))
        output: object = None

        @staticmethod
        def validate_sequence(sequence: PulserSequence, mimic_qpu: bool = False) -> None:
            pass

        def __init__(self, sequence: PulserSequence, *, config: EmulationConfig | None = None):
            super().__init__(sequence, config=config)
            self.init_sequence = sequence

        def run(self, *args: object, **kwargs: object) -> Results:
            self.run_args = (args, kwargs)
            return self.output if self.output is not None else MagicMock(spec=Results)  # type: ignore[return-value]

    class RecordingRemoteBackend(QPUBackend):
        """Remote backend returning `RemoteResults` with `n_jobs` job ids."""

        n_jobs = 1

        @staticmethod
        def validate_sequence(sequence: PulserSequence, mimic_qpu: bool = False) -> None:
            pass

        def run(
            self, job_params: list[JobParams] | None = None, wait: bool = False
        ) -> RemoteResults:
            self.run_args = (job_params, wait)
            mock = MagicMock(
                spec=RemoteResults,
                _connection=MagicMock(spec=RemoteConnection),
                batch_id="batch",
            )
            type(mock).job_ids = PropertyMock(return_value=[f"job{i}" for i in range(self.n_jobs)])
            return mock

    def test_rejects_non_pulser_backend(self) -> None:
        with pytest.raises(TypeError, match="pulser.backend.abc.Backend"):
            Backend(int)  # type: ignore[arg-type]
        with pytest.raises(TypeError, match="pulser.backend.abc.Backend"):
            Backend(lambda seq: self.RecordingBackend(seq))

    def test_local_forwards_args_and_returns_local_job(self) -> None:
        config: EmulationConfig = EmulationConfig(observables=(BitStrings(num_shots=7),))
        backend = Backend(self.RecordingBackend, config=config)
        result = backend.run(self.program)

        pulser_backend = backend._backend
        assert isinstance(pulser_backend, self.RecordingBackend)
        assert pulser_backend.init_sequence is self.mock_sequence
        config_repr = json.loads(pulser_backend._config.to_abstract_repr())
        assert config_repr["observables"][0]["num_shots"] == 7
        assert pulser_backend.run_args == ((), {})
        assert isinstance(result, _LocalJob)
        assert isinstance(result.results(), Results)

    def test_new_pulser_backend_per_run(self) -> None:
        backend = Backend(self.RecordingBackend)
        backend.run(self.program)
        first = backend._backend
        backend.run(self.program)
        assert backend._backend is not first

    def test_remote_forwards_args_and_returns_remote_job(self) -> None:
        connection = MagicMock(spec=RemoteConnection)
        backend = Backend(self.RecordingRemoteBackend, connection, config=BackendConfig())
        job_params: list[JobParams] = [{"runs": 5}]
        result = backend.run(self.program, job_params=job_params, wait=True)

        pulser_backend = backend._backend
        assert isinstance(pulser_backend, self.RecordingRemoteBackend)
        assert pulser_backend._connection is connection
        assert pulser_backend.run_args == (job_params, True)
        assert isinstance(result, _RemoteJob)
        assert result.job_id() == "job0"
        assert result._batch_id == "batch"

    def test_remote_with_several_jobs_raises(self) -> None:
        class TwoJobs(self.RecordingRemoteBackend):  # type: ignore[name-defined]
            n_jobs = 2

        backend = Backend(TwoJobs, MagicMock(spec=RemoteConnection))
        with pytest.raises(ValueError, match="single job, got 2"):
            backend.run(self.program)

    def test_unexpected_output_raises(self) -> None:
        class ListOutput(self.RecordingBackend):  # type: ignore[name-defined]
            output = [MagicMock(spec=Results)]

        with pytest.raises(TypeError, match="`Results` or `RemoteResults`"):
            Backend(ListOutput).run(self.program)

    def test_uncompiled_program_raises(self) -> None:
        program = QuantumProgram.__new__(QuantumProgram)
        program._compiled_sequence = None
        with pytest.raises(ValueError, match="not been compiled"):
            Backend(self.RecordingBackend).run(program)


@pytest.mark.parametrize(
    "name, remote, expected",
    [
        ("qutip", False, "QutipBackendV2"),
        ("emu_sv", False, "SVBackend"),
        ("emu_mps", False, "MPSBackend"),
        ("qutip", True, "RemoteEmuFreeBackend"),
        ("emu_sv", True, "RemoteSVBackend"),
        ("emu_mps", True, "RemoteMPSBackend"),
    ],
)
def test_from_name(name: EmulatorName, remote: bool, expected: str) -> None:
    assert from_name(name, remote=remote) is getattr(BackendType, expected)


def test_from_name_invalid() -> None:
    with pytest.raises(ValueError, match="must be one of"):
        from_name("foo")  # type: ignore[call-overload]
