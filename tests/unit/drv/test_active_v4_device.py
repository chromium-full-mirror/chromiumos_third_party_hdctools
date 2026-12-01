# Copyright 2026 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

"""Unit tests for servo.drv.active_v4_device."""

import logging
import unittest
from unittest import mock

from servo.drv import active_v4_device


def _make_driver(usable_devices, default_device):
    """Build an activeV4Device stub with a real logger and configured v4 info."""
    drv = active_v4_device.activeV4Device.__new__(active_v4_device.activeV4Device)
    drv._logger = logging.getLogger("test_active_v4_device")
    drv.get_v4_device_info = lambda key: (
        usable_devices if key == "usable_devices" else default_device
    )
    return drv


class TestActiveV4Device(unittest.TestCase):
    """Tests for activeV4Device."""

    def test_get_device_empty_usable_devices_returns_neither(self):
        """Test _Get_device returns neither when no usable controller is attached."""
        drv = _make_driver(usable_devices=[], default_device="servo_v4p1")

        self.assertEqual(drv._Get_device(), "neither")

    def test_get_device_single_ccd_returns_ccd_without_tx_lookup(self):
        """Test _Get_device returns the sole CCD device without probing TX flags."""
        drv = _make_driver(usable_devices=["ccd_gsc_nt"], default_device="ccd_gsc_nt")
        with (
            mock.patch.object(
                drv, "_using_servo", autospec=True, return_value=False
            ) as mock_using_servo,
            mock.patch.object(
                drv, "_using_ccd", autospec=True, return_value=False
            ) as mock_using_ccd,
        ):
            self.assertEqual(drv._Get_device(), "ccd_gsc_nt")
            mock_using_servo.assert_not_called()
            mock_using_ccd.assert_not_called()

    def test_get_device_single_servo_flex_still_probes_uart_state(self):
        """Test _Get_device still probes UART state on single servo_micro setups."""
        drv = _make_driver(usable_devices=["servo_micro"], default_device="servo_micro")
        with (
            mock.patch.object(drv, "_using_servo", autospec=True, return_value=False),
            mock.patch.object(drv, "_using_ccd", autospec=True, return_value=False),
        ):
            self.assertEqual(drv._Get_device(), "neither")

    def test_get_device_dual_v4_probes_active_controller(self):
        """Test _Get_device probes servo and CCD across all states on dual-v4."""
        # (using_servo, using_ccd, expected_device)
        cases = [
            (False, False, "neither"),
            (True, True, "neither"),
            (True, False, "servo_micro"),
            (False, True, "ccd_gsc_nt"),
        ]
        for using_servo, using_ccd, expected in cases:
            with self.subTest(using_servo=using_servo, using_ccd=using_ccd):
                drv = _make_driver(
                    usable_devices=["servo_micro", "ccd_gsc_nt"],
                    default_device="servo_micro",
                )
                with (
                    mock.patch.object(
                        drv, "_using_servo", autospec=True, return_value=using_servo
                    ),
                    mock.patch.object(
                        drv, "_using_ccd", autospec=True, return_value=using_ccd
                    ),
                ):
                    self.assertEqual(drv._Get_device(), expected)


if __name__ == "__main__":
    unittest.main()
