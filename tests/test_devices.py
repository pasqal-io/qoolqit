from __future__ import annotations

import random
from unittest.mock import MagicMock

import numpy as np
import pulser
import pytest
from pulser.backend.remote import RemoteConnection

from qoolqit import (
    AnalogDevice,
    AnalogDeviceWithDMM,
    Device,
    DigitalAnalogDevice,
    MockDevice,
)
from qoolqit.devices.unit_converter import UnitConverter


def _validate_invariants(c6: float, t: float, e: float, d: float) -> np.bool:
    # Verify time-energy and energy-interaction invariants
    return np.isclose(t * e, 1) and np.isclose(e * (d**6), c6)


def test_device_pulser_device_type() -> None:
    with pytest.raises(TypeError, match="'pulser_device' must be a Pulser BaseDevice, not 'str'"):
        Device(pulser_device="device")  # type: ignore[arg-type]


def test_unit_converter() -> None:
    # Some arbitrary value for the interaction coefficient
    # that would come from a real device.
    C6 = 5000.0 * random.random()

    with pytest.raises(ValueError, match="Invalid set of factors"):
        converter = UnitConverter(C6, random.random(), random.random(), random.random())

    converter = UnitConverter.from_time(C6, 10.0 * random.random())
    assert _validate_invariants(C6, *converter.factors)

    t, e, d = converter.factors
    with pytest.raises(ValueError, match="Invalid set of factors"):
        # A time factor in ns breaks the time-energy invariant, and nothing else
        UnitConverter(C6, 1000 * t, e, d)

    converter = UnitConverter.from_energy(C6, 10.0 * random.random())
    assert _validate_invariants(C6, *converter.factors)

    converter = UnitConverter.from_distance(C6, 10.0 * random.random())
    assert _validate_invariants(C6, *converter.factors)

    converter.factors = converter.factors_from_time(10.0 * random.random())
    converter.factors = converter.factors_from_energy(10.0 * random.random())
    converter.factors = converter.factors_from_distance(10.0 * random.random())

    with pytest.raises(ValueError, match="requires 3 values"):
        # Wrong number of factors provided
        converter.factors = (random.random(), random.random())

    with pytest.raises(ValueError, match="Invalid set of factors"):
        # Factors that violate the invariants
        converter.factors = (random.random(), random.random(), random.random())


def test_unit_converter_repr() -> None:
    # Time is in µs, so it needs more decimals than the other factors to show anything.
    converter = UnitConverter.from_energy(64.0, 2000.0)
    assert repr(converter) == "UnitConverter(time = 0.000500, energy = 2000.000, distance = 0.563)"


def test_device_default_converter() -> None:
    # The converter given by the caller sets the units: time in µs, energy in rad/µs.
    converter = UnitConverter.from_energy(pulser.AnalogDevice.interaction_coeff, 10.0)
    device = Device(pulser.AnalogDevice, default_converter=converter)
    assert device.converter.factors == converter.factors
    # The device allows 6000 ns = 6 µs, that is 60 units of 0.1 µs.
    assert device.specs["max_duration"] == pytest.approx(60.0)

    device.set_energy_unit(20.0)
    device.reset_converter()
    assert device.converter.factors == converter.factors


@pytest.mark.parametrize(
    "device", [AnalogDevice(), AnalogDeviceWithDMM(), DigitalAnalogDevice(), MockDevice()]
)
def test_device_init_and_units(device: Device) -> None:

    TIME_ORIG, ENERGY_ORIG, DISTANCE_ORIG = device.converter.factors
    assert _validate_invariants(device._C6, *device.converter.factors)

    device.set_energy_unit(10.0)
    assert _validate_invariants(device._C6, *device.converter.factors)

    device.set_distance_unit(10.0)
    assert _validate_invariants(device._C6, *device.converter.factors)

    device.reset_converter()
    TIME_NEW, ENERGY_NEW, DISTANCE_NEW = device.converter.factors
    assert pytest.approx(TIME_NEW) == TIME_ORIG
    assert pytest.approx(ENERGY_NEW) == ENERGY_ORIG
    assert pytest.approx(DISTANCE_NEW) == DISTANCE_ORIG


def test_default_device_specs() -> None:
    mock_device = MockDevice()
    expected_mock_specs = {
        "max_duration": None,
        "max_amplitude": None,
        "max_abs_detuning": None,
        "min_distance": 0,
        "max_radial_distance": None,
    }
    assert mock_device.specs == expected_mock_specs

    analog_device = AnalogDevice()
    expected_analog_specs = {
        "max_duration": 332.43763968,
        "max_amplitude": 0.22680411206965717,
        "max_abs_detuning": 2.268041120696572,
        "min_distance": 1.0,
        "max_radial_distance": 7.6,
    }
    assert analog_device.specs == expected_analog_specs

    digital_analog_device = DigitalAnalogDevice()
    expected_digital_analog_specs = {
        "max_duration": None,
        "max_amplitude": 0.011870467845064849,
        "max_abs_detuning": 0.09496374276051879,
        "min_distance": 1.0,
        "max_radial_distance": 12.5,
    }
    assert digital_analog_device.specs == expected_digital_analog_specs


def test_device_phase_jump_time() -> None:
    # 170 ns on the scale of `specs`, where 6000 ns is max_duration 332.43763968
    assert AnalogDevice().phase_jump_time == pytest.approx(170 * 332.43763968 / 6000)
    assert MockDevice().phase_jump_time == 0.0
    assert DigitalAnalogDevice().phase_jump_time == 0.0


@pytest.mark.parametrize("device", [AnalogDeviceWithDMM(), DigitalAnalogDevice()])
def test_devices_with_dmm(device: Device) -> None:
    pulser_device = device._device
    dmm_channel_ids = tuple(pulser_device.dmm_channels.keys())
    assert dmm_channel_ids == ("dmm_0",)


@pytest.mark.parametrize(
    "device, has_dmm",
    [
        (AnalogDevice(), False),
        (AnalogDeviceWithDMM(), True),
        (DigitalAnalogDevice(), True),
        (MockDevice(), True),
    ],
)
def test_has_dmm(device: Device, has_dmm: bool) -> None:
    assert device.has_dmm is has_dmm


def test_device_properties() -> None:
    mock_device = MockDevice()
    assert mock_device.name == "MockDevice"
    # default value for reference only
    assert mock_device._energy_ratio == 0.03622579298420669
    np.testing.assert_allclose(mock_device._upper_amp, 4 * np.pi)
    np.testing.assert_allclose(mock_device._target_amp, 4 * np.pi)
    np.testing.assert_allclose(mock_device._target_amp_adim, 0.03622579298420669)
    np.testing.assert_allclose(mock_device._upper_amp, 4 * np.pi)
    assert mock_device._lower_distance == 5.0
    np.testing.assert_allclose(mock_device._target_dist, 5.0)
    np.testing.assert_allclose(mock_device._target_dist_adim, 1.0)

    analog_device = AnalogDevice()
    assert analog_device.name == "AnalogDevice"
    assert analog_device._energy_ratio == 0.22680411206965717
    np.testing.assert_allclose(analog_device._upper_amp, 4 * np.pi)
    np.testing.assert_allclose(analog_device._target_amp, 4 * np.pi)
    np.testing.assert_allclose(analog_device._target_amp_adim, 0.22680411206965717)
    np.testing.assert_allclose(analog_device._upper_amp, 4 * np.pi)
    assert analog_device._lower_distance == 5.0
    np.testing.assert_allclose(analog_device._target_dist, 5.0)
    np.testing.assert_allclose(analog_device._target_dist_adim, 1.0)

    digital_analog_device = DigitalAnalogDevice()
    assert digital_analog_device.name == "DigitalAnalogDevice"
    assert digital_analog_device._energy_ratio == 0.011870467845064849
    np.testing.assert_allclose(digital_analog_device._upper_amp, 5 * np.pi)
    np.testing.assert_allclose(digital_analog_device._target_amp, 5 * np.pi)
    np.testing.assert_allclose(digital_analog_device._target_amp_adim, 0.011870467845064849)
    np.testing.assert_allclose(digital_analog_device._upper_amp, 5 * np.pi)
    assert digital_analog_device._lower_distance == 4.0
    np.testing.assert_allclose(digital_analog_device._target_dist, 4.0)
    np.testing.assert_allclose(digital_analog_device._target_dist_adim, 1.0)


@pytest.fixture
def connection() -> MagicMock:
    connection = MagicMock(spec=RemoteConnection)
    connection.fetch_available_devices.return_value = {"AnalogDevice": pulser.AnalogDevice}
    return connection


def test_device_from_connection(connection: MagicMock) -> None:
    device = Device.from_connection(connection, "AnalogDevice")
    assert device._device is pulser.AnalogDevice


def test_device_from_connection_not_available(connection: MagicMock) -> None:
    with pytest.raises(
        ValueError, match="Device HELLO_WORLD is not available through the provided connection"
    ):
        Device.from_connection(connection=connection, name="HELLO_WORLD")
