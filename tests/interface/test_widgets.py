# -*- coding: utf-8 -*-
"""
Tests for custom widgets made for Mu.
"""

from unittest import mock
import pytest
import mu.interface.main
import mu.interface.themes
import mu.interface.editor


@pytest.fixture
def device():
    """
    Fixture for easy setup of device device in tests
    """
    device = mu.logic.Device(
        0x0D28,
        0x0204,
        "COM1",
        123456,
        "ARM",
        "Test device",
        "device",
        None,
    )
    return device


@pytest.fixture
def other_device():
    """
    Fixture for easy setup of adafruit feather device in tests
    """
    other_device = mu.logic.Device(
        0x239A,
        0x800B,
        "COM1",
        123456,
        "ARM",
        "TestMode",
        "testmode",
        "Adafruit Feather",
    )
    return other_device


def test_device_selector_device_changed_to_none():
    """
    Check that when device changes to index out of range,
    the device selector emits None on the device_changed signal
    """
    device_selector = mu.interface.main.DeviceSelector()
    device_selector.device_changed = mock.MagicMock()
    device_selector._device_changed(-1)
    device_selector.device_changed.emit.assert_called_once_with(None)


def test_device_selector_selected_device_w_no_devices():
    """
    Test that device_changed signals are emitted, when the user
    changes device.
    """
    device_selector = mu.interface.main.DeviceSelector()
    device_list = []
    device_selector.selector.model = mock.MagicMock(return_value=device_list)
    device = device_selector.selected_device()
    assert device is None


def test_device_selector_device_changed(device, other_device):
    """
    Test that device_changed signals are emitted, when the user
    changes device.
    """
    device_selector = mu.interface.main.DeviceSelector()
    device_selector.device_changed = mock.MagicMock()
    device_list = [device, other_device]
    device_selector.selector.model = mock.MagicMock(return_value=device_list)
    device_selector._device_changed(0)
    device_selector.device_changed.emit.assert_called_once_with(device)
    device_selector._device_changed(1)
    device_selector.device_changed.emit.assert_called_with(other_device)


def test_DeviceSelector_device_connected(device):
    """
    Test that _update_view is called when a device connects
    """
    device_selector = mu.interface.main.DeviceSelector()
    device_selector._update_view = mock.MagicMock()
    device_selector.device_connected(device)
    device_selector._update_view.assert_called_once_with()


def test_DeviceSelector_device_disconnected(device):
    """
    Test that _update_view is called when a device disconnects
    """
    device_selector = mu.interface.main.DeviceSelector()
    device_selector._update_view = mock.MagicMock()
    device_selector.device_disconnected(device)
    device_selector._update_view.assert_called_once_with()


def test_DeviceSelector_update_view_selector_hidden_on_1_device():
    """
    Test that _update_view hides the combobox selector when only
    one device connected
    """
    device_selector = mu.interface.main.DeviceSelector()
    model = mock.MagicMock()
    model.data = mock.MagicMock(return_value="Tooltip text")
    device_selector.selector.model = mock.MagicMock(return_value=model)
    device_selector.selector.count = mock.MagicMock(return_value=1)

    device_selector._update_view()
    assert device_selector.selector.isHidden()


def test_DeviceSelector_update_view_selector_shown_on_2_devices():
    """
    Test that _update_view displays the combobox selector when two
    devices connected
    """
    device_selector = mu.interface.main.DeviceSelector(show_label=True)
    model = mock.MagicMock()
    model.data = mock.MagicMock(return_value="Tooltip text")
    device_selector.selector.model = mock.MagicMock(return_value=model)
    device_selector.selector.count = mock.MagicMock(return_value=2)

    device_selector._update_view()
    assert not device_selector.selector.isHidden()
    assert device_selector.status_label.isHidden()


def test_DeviceSelector_update_view_check_disconnected_icon():
    """
    Test that _update_view displays the disconnected icon when
    no device connected
    """
    device_selector = mu.interface.main.DeviceSelector()
    device_selector.selector.count = mock.MagicMock(return_value=0)
    device_selector.connection_status.setPixmap = mock.MagicMock()

    device_selector._update_view()
    device_selector.connection_status.setPixmap.assert_called_once_with(
        device_selector.disconnected_icon
    )


def test_DeviceSelector_update_view_check_connected_icon():
    """
    Test that _update_view displays the connected icon when
    one device connected
    """
    device_selector = mu.interface.main.DeviceSelector()
    model = mock.MagicMock()
    model.data = mock.MagicMock(return_value="Tooltip text")
    device_selector.selector.model = mock.MagicMock(return_value=model)
    device_selector.selector.count = mock.MagicMock(return_value=1)

    device_selector.connection_status.setPixmap = mock.MagicMock()
    device_selector._update_view()
    device_selector.connection_status.setPixmap.assert_called_once_with(
        device_selector.connected_icon
    )
