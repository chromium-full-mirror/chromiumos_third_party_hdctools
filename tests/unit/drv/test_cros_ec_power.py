# Copyright 2026 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.
import unittest
import unittest.mock

import mock

from servo.drv import cros_ec_power


class TestCrosECPower(unittest.TestCase):
    """Unit test class for CrosECPower."""

    def _make_driver(self, **extra_params):
        params = {"cmd": "set", **extra_params}
        drv = cros_ec_power.CrosECPower(
            ("localhost", 9999), ("localhost", 9999), mock.Mock(), params
        )
        drv._servod_set = unittest.mock.MagicMock()
        drv._reinitialize_interfaces = unittest.mock.MagicMock()
        return drv

    @unittest.mock.patch("time.sleep")
    def test_power_off_routes_via_active_controller(self, mock_sleep):
        """Test _power_off routes shutdown and powerstate via active controller."""
        drv = self._make_driver(interface_prefix="servo_micro")
        available = {"active_dut_controller", "ccd_gsc_nt.ec_uart_cmd"}
        drv._servod_has_control = unittest.mock.MagicMock(
            side_effect=lambda ctrl: ctrl in available
        )
        values = {
            "active_dut_controller": "ccd_gsc_nt",
            "ccd_gsc_nt.ec_system_powerstate": "G3",
        }
        drv._servod_get = unittest.mock.MagicMock(side_effect=values.__getitem__)

        drv._power_off()

        self.assertEqual(
            drv._servod_get.call_args_list,
            [
                unittest.mock.call("active_dut_controller"),
                unittest.mock.call("ccd_gsc_nt.ec_system_powerstate"),
            ],
        )
        drv._servod_set.assert_has_calls(
            [
                unittest.mock.call("ccd_gsc_nt.ec_uart_regexp", "None"),
                unittest.mock.call("ccd_gsc_nt.ec_uart_multicmd", "apshutdown"),
            ]
        )

    @unittest.mock.patch("time.sleep")
    def test_power_off_falls_back_to_self_prefix(self, mock_sleep):
        """Test _power_off falls back to self._prefix when active is 'neither'."""
        drv = self._make_driver(interface_prefix="ccd_gsc_nt")
        drv._servod_has_control = unittest.mock.MagicMock(
            side_effect=lambda ctrl: ctrl == "active_dut_controller"
        )
        values = {
            "active_dut_controller": "neither",
            "ccd_gsc_nt.ec_system_powerstate": "S5",
        }
        drv._servod_get = unittest.mock.MagicMock(side_effect=values.__getitem__)

        drv._power_off()

        drv._servod_get.assert_any_call("ccd_gsc_nt.ec_system_powerstate")
        drv._servod_set.assert_has_calls(
            [
                unittest.mock.call("ccd_gsc_nt.ec_uart_regexp", "None"),
                unittest.mock.call("ccd_gsc_nt.ec_uart_multicmd", "apshutdown"),
            ]
        )

    @unittest.mock.patch("time.sleep")
    def test_warm_reset_ec_commands_routes_via_active_controller(self, mock_sleep):
        """Test EC-command _warm_reset routes through active_dut_controller."""
        drv = self._make_driver(
            interface_prefix="servo_micro", apreset_ec_commands="apreset"
        )
        available = {"active_dut_controller", "ccd_gsc_nt.ec_uart_cmd"}
        drv._servod_has_control = unittest.mock.MagicMock(
            side_effect=lambda ctrl: ctrl in available
        )
        drv._servod_get = unittest.mock.MagicMock(return_value="ccd_gsc_nt")

        drv._warm_reset()

        drv._servod_get.assert_called_once_with("active_dut_controller")
        drv._servod_set.assert_has_calls(
            [
                unittest.mock.call("ccd_gsc_nt.ec_uart_regexp", "None"),
                unittest.mock.call("ccd_gsc_nt.ec_uart_multicmd", "apreset"),
            ]
        )

    @unittest.mock.patch("time.sleep")
    def test_warm_reset_without_ec_commands_uses_super(self, mock_sleep):
        """Test default _warm_reset toggles warm_reset without querying active."""
        drv = self._make_driver(interface_prefix="servo_micro")
        drv._servod_has_control = unittest.mock.MagicMock(return_value=True)

        drv._warm_reset()

        drv._servod_has_control.assert_not_called()
        drv._servod_set.assert_has_calls(
            [
                unittest.mock.call("warm_reset", "on"),
                unittest.mock.call("warm_reset", "off"),
            ]
        )
