# Copyright 2026 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

"""Unit tests for servo.drv.active_v4_device."""

import logging
import types
import unittest
from unittest import mock

from servo.common.proto import servo_dev_grpc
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

    def test_using_ccd_uartec_tx_handling_for_ti50_vs_cr50(self):
        """Test UARTEC+TX counts as active on Ti50, but stays gated by brdprop on Cr50."""
        # Bit 21 (0x200000) is activeV4Device.BOARD_EC_CR50_COMM_SUPPORT.
        brdprop_with_ec_comm = "0x200042"
        brdprop_without_ec_comm = "0x0"
        # (gsc_fw_type, flags, brdprop_hex, expected_using_ccd)
        cases = [
            ("ti50", "UARTEC+TX", brdprop_with_ec_comm, True),
            ("ti50", "UARTAP UARTEC UARTFPMCU", brdprop_with_ec_comm, False),
            ("cr50", "UARTEC+TX", brdprop_with_ec_comm, False),
            ("cr50", "UARTEC+TX", brdprop_without_ec_comm, True),
        ]
        for fw_type, flags, brdprop, expected in cases:
            with self.subTest(fw_type=fw_type, flags=flags, brdprop=brdprop):
                drv = active_v4_device.activeV4Device.__new__(
                    active_v4_device.activeV4Device
                )
                drv._driver_client = mock.create_autospec(
                    servo_dev_grpc.ServoService, instance=True
                )
                drv._driver_client.IsServoHasAttr.return_value = types.SimpleNamespace(
                    value=True
                )

                controls = {
                    "cr50_ccd_state_flags": flags,
                    "gsc_fw_type": fw_type,
                    "cr50_brdprop": brdprop,
                }

                def fake_get(ctrl, ctrl_map=controls):
                    if ctrl not in ctrl_map:
                        raise AssertionError(f"Unexpected control queried: {ctrl}")
                    return ctrl_map[ctrl]

                drv._servod_get = fake_get
                self.assertEqual(drv._using_ccd(), expected)


if __name__ == "__main__":
    unittest.main()
