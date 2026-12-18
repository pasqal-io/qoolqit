from __future__ import annotations

import json
import logging
import sys
from collections.abc import Sequence
from typing import ClassVar
from unittest.mock import MagicMock, PropertyMock

import pytest
from pulser.backend import BitStrings, EmulationConfig, EmulatorBackend, Results
from pulser.backend.config import BackendConfig
from pulser.backend.qpu import QPUBackend
from pulser.backend.remote import JobParams, RemoteBackend, RemoteConnection, RemoteResults
from pulser.sequence import Sequence as PulserSequence
from typing_extensions import override

from qoolqit.execution import (
    QPU,
    BackendType,
    EmulatorName,
    LocalEmulator,
    RemoteEmulator,
)
from qoolqit.execution.backends import Backend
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

        @override
        def run(self) -> Results | Sequence[Results]:
            self.run_calls += 1
            return MagicMock(spec=Results)

    class MockRemoteEmulatorBackend(RemoteBackend, EmulatorBackend):  # type: ignore[misc]
        run_calls = 0
        default_config = EmulationConfig(observables=(BitStrings(),))

        @staticmethod
        def validate_sequence(sequence: PulserSequence, mimic_qpu: bool = False) -> None:
            pass

        @override
        def run(
            self, job_params: list[JobParams] | None = None, wait: bool = False
        ) -> RemoteResults:
            self.run_calls += 1
            mock = MagicMock(spec=RemoteResults, _connection=MagicMock(spec=RemoteConnection))
            type(mock).job_ids = PropertyMock(return_value=["job_id1"])
            return mock

    def test_default_backend(self) -> None:
        backend = LocalEmulator(backend_type=self.MockEmulatorBackend)
        assert backend._runner._backend_type is self.MockEmulatorBackend
        assert backend._num_shots is None

    def test_default_remote_backend(self) -> None:
        backend = RemoteEmulator(
            backend_type=self.MockRemoteEmulatorBackend, connection=self.mock_connection
        )
        assert backend._runner._backend_type is self.MockRemoteEmulatorBackend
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
        with pytest.raises(match="`backend_type` must be a EmulatorBackend type"):
            LocalEmulator(backend_type=int)  # type: ignore[arg-type]
        with pytest.raises(TypeError, match="`backend_type` must be a EmulatorBackend type"):
            LocalEmulator(backend_type=5)  # type: ignore[arg-type]

        with pytest.raises(
            match="`backend_type` must be a subtype of both `RemoteBackend` and `EmulatorBackend`"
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
        assert qpu._runner._backend_type is QPUBackend
        assert qpu._connection is self.mock_connection
        config = qpu._config
        assert isinstance(config, BackendConfig)
        assert config.default_num_shots == 123

    def test_qpu_init_no_num_shots(self) -> None:
        with pytest.raises(
            ValueError, match="Number of shots must be provided to use the QPU backend"
        ):
            QPU(connection=self.mock_connection)

    def test_remote_emulator_default_backend_type(self) -> None:
        backend = RemoteEmulator(connection=self.mock_connection)
        assert backend._runner._backend_type is BackendType.RemoteEmuFreeBackend


class TestEmulatorNames:
    """`LocalEmulator` and `RemoteEmulator` accept emulator names as `backend_type`."""

    mock_connection = MagicMock(spec=RemoteConnection)

    @pytest.mark.parametrize(
        "emulator_name, backend_name",
        [
            ("qutip", "QutipBackendV2"),
            ("emu_sv", "SVBackend"),
            ("emu_mps", "MPSBackend"),
        ],
    )
    def test_local(self, emulator_name: EmulatorName, backend_name: str) -> None:
        emulator = LocalEmulator(backend_type=emulator_name)
        assert emulator._runner._backend_type is getattr(BackendType, backend_name)

    @pytest.mark.parametrize(
        "emulator_name, backend_name",
        [
            ("qutip", "RemoteEmuFreeBackend"),
            ("emu_sv", "RemoteSVBackend"),
            ("emu_mps", "RemoteMPSBackend"),
        ],
    )
    def test_remote(self, emulator_name: EmulatorName, backend_name: str) -> None:
        emulator = RemoteEmulator(backend_type=emulator_name, connection=self.mock_connection)
        assert emulator._runner._backend_type is getattr(BackendType, backend_name)
        assert emulator._connection is self.mock_connection

    def test_local_default(self) -> None:
        assert LocalEmulator()._runner._backend_type is BackendType.QutipBackendV2

    def test_invalid_name_local(self) -> None:
        with pytest.raises(ValueError, match="`backend_type` must be a backend type or one of"):
            LocalEmulator(backend_type="foo")  # type: ignore[arg-type]

    def test_invalid_name_remote(self) -> None:
        with pytest.raises(ValueError, match="`backend_type` must be a backend type or one of"):
            RemoteEmulator(
                backend_type="foo",  # type: ignore[arg-type]
                connection=self.mock_connection,
            )

    @pytest.mark.parametrize("name, module", [("emu_sv", "emu_sv"), ("emu_mps", "emu_mps")])
    def test_missing_optional_package(
        self, monkeypatch: pytest.MonkeyPatch, name: EmulatorName, module: str
    ) -> None:
        # `None` in `sys.modules` makes `import module` raise `ModuleNotFoundError`.
        monkeypatch.setitem(sys.modules, module, None)
        with pytest.raises(AttributeError, match=f"requires the '{module}' package"):
            LocalEmulator(backend_type=name)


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

        def __init__(
            self, sequence: PulserSequence, *, config: EmulationConfig | None = None
        ) -> None:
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
        with pytest.raises(TypeError, match=r"pulser\.backend\.abc\.Backend"):
            Backend(int)  # type: ignore[arg-type]
        with pytest.raises(TypeError, match=r"pulser\.backend\.abc\.Backend"):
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

    def test_remote_with_no_job_raises(self) -> None:
        class NoJob(self.RecordingRemoteBackend):  # type: ignore[name-defined]
            n_jobs = 0

        backend = Backend(NoJob, MagicMock(spec=RemoteConnection))
        with pytest.raises(ValueError, match="No job in batch 'batch'"):
            backend.run(self.program)

    def test_remote_with_several_jobs_warns_and_tracks_last(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        class TwoJobs(self.RecordingRemoteBackend):  # type: ignore[name-defined]
            n_jobs = 2

        backend = Backend(TwoJobs, MagicMock(spec=RemoteConnection))
        with caplog.at_level(logging.WARNING, logger="qoolqit.execution.job"):
            result = backend.run(self.program)
        assert "Expected 1 job(s), got 2 in batch 'batch'" in caplog.text
        assert isinstance(result, _RemoteJob)
        assert result.job_id() == "job1"

    def test_unexpected_output_raises(self) -> None:
        class ListOutput(self.RecordingBackend):  # type: ignore[name-defined]
            output: ClassVar[object] = [MagicMock(spec=Results)]

        with pytest.raises(TypeError, match="`Results` or `RemoteResults`"):
            Backend(ListOutput).run(self.program)

    def test_uncompiled_program_raises(self) -> None:
        program = QuantumProgram.__new__(QuantumProgram)
        program._compiled_sequence = None
        with pytest.raises(ValueError, match="not been compiled"):
            Backend(self.RecordingBackend).run(program)
