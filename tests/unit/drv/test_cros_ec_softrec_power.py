# Copyright 2026 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.
import unittest
import unittest.mock

import mock

from servo.drv import cros_ec_softrec_power
from servo.drv.pty_driver import DEFAULT_UART_TIMEOUT


class TestCrosEcSoftrecPower(unittest.TestCase):
    """
    Unit test class for crosEcSoftrecPower
    """

    def setUp(self):
        intfc = mock.Mock()
        params = {"cmd": "set"}
        self.drv = cros_ec_softrec_power.crosEcSoftrecPower(
            ("localhost", 9999), ("localhost", 9999), intfc, params
        )
        self.drv._driver_client = unittest.mock.MagicMock()
        self.drv._servod_get = unittest.mock.MagicMock(return_value="0")
        self.drv._servod_set = unittest.mock.MagicMock()
        self.drv._servod_has_control = unittest.mock.MagicMock(return_value=False)
        self.drv._cold_reset = unittest.mock.MagicMock()
        self.drv._power_on_ap = unittest.mock.MagicMock()

    @unittest.mock.patch("time.sleep")
    def test_power_on_rec_on_flushes_hostevent(self, mock_sleep):
        """Test that REC_ON sends hostevent with flush=True to avoid console chatter interference."""
        self.drv._power_on_bytype(self.drv.REC_ON, self.drv._REC_TYPE_REC_ON)

        # Verify LimitEcDriverChannel is called twice (once at start, once after reboot)
        self.assertEqual(self.drv._driver_client.LimitEcDriverChannel.call_count, 2)

        # Verify IssueCmdGetResult is called for hostevent with flush=True
        # This asserts our regression fix (b:494270575) stays in place
        self.drv._driver_client.IssueCmdGetResult.assert_any_call(
            cmds=self.drv._HOSTEVENT_CMD_REC_ON,
            regex_list=["Events:"],
            flush=True,
            time_out=DEFAULT_UART_TIMEOUT,
            prefix=self.drv._prefix,
        )

        # Verify RestoreEcDriverChannel is called
        self.drv._driver_client.RestoreEcDriverChannel.assert_called_once()

    @unittest.mock.patch("time.sleep")
    def test_power_on_rec_off_flushes_hostevents(self, mock_sleep):
        """Test that REC_OFF sends hostevents with flush=True."""
        self.drv._power_on_bytype(self.drv.REC_OFF, self.drv._REC_TYPE_REC_OFF)

        # Verify LimitEcDriverChannel is called once
        self.drv._driver_client.LimitEcDriverChannel.assert_called_once()

        # Verify REC_OFF_CLEARB is sent with flush=True
        self.drv._driver_client.IssueCmdGetResult.assert_any_call(
            cmds=self.drv._HOSTEVENT_CMD_REC_OFF_CLEARB,
            regex_list=["Events:"],
            flush=True,
            time_out=DEFAULT_UART_TIMEOUT,
            prefix=self.drv._prefix,
        )

        # Verify REC_OFF is sent with flush=True
        self.drv._driver_client.IssueCmdGetResult.assert_any_call(
            cmds=self.drv._HOSTEVENT_CMD_REC_OFF,
            regex_list=["Events:"],
            flush=True,
            time_out=DEFAULT_UART_TIMEOUT,
            prefix=self.drv._prefix,
        )

    @unittest.mock.patch("time.sleep")
    def test_power_on_rec_on_runs_pre_ec_reset_cmd(self, mock_sleep):
        """Test that pre_ec_reset_cmd is issued before reboot wait-ext."""
        intfc = mock.Mock()
        params = {
            "cmd": "set",
            "pre_ec_reset_cmd": "wdt disable watchdog@4000c000",
        }
        drv = cros_ec_softrec_power.crosEcSoftrecPower(
            ("localhost", 9999), ("localhost", 9999), intfc, params
        )
        drv._driver_client = unittest.mock.MagicMock()
        drv._servod_get = unittest.mock.MagicMock(return_value="0")
        drv._servod_set = unittest.mock.MagicMock()
        drv._servod_has_control = unittest.mock.MagicMock(return_value=False)
        drv._cold_reset = unittest.mock.MagicMock()
        drv._power_on_ap = unittest.mock.MagicMock()

        drv._power_on_bytype(drv.REC_ON, drv._REC_TYPE_REC_ON)

        drv._servod_set.assert_any_call("ec_uart_regexp", "None")
        drv._servod_set.assert_any_call("ec_uart_cmd", "wdt disable watchdog@4000c000")

    def _make_driver(self, **extra_params):
        params = {"cmd": "set", **extra_params}
        drv = cros_ec_softrec_power.crosEcSoftrecPower(
            ("localhost", 9999), ("localhost", 9999), mock.Mock(), params
        )
        drv._driver_client = unittest.mock.MagicMock()
        drv._servod_set = unittest.mock.MagicMock()
        drv._cold_reset = unittest.mock.MagicMock()
        drv._power_on_ap = unittest.mock.MagicMock()
        return drv

    @unittest.mock.patch("time.sleep")
    def test_power_on_rec_on_routes_all_ec_calls_via_active_controller(
        self, mock_sleep
    ):
        """Test REC_ON queries active_dut_controller once and routes all EC calls."""
        drv = self._make_driver(
            interface_prefix="servo_micro",
            pre_ec_reset_cmd="wdt disable watchdog@4000c000",
        )
        available = {"active_dut_controller", "ccd_gsc_nt.ec_uart_cmd"}
        drv._servod_has_control = unittest.mock.MagicMock(
            side_effect=lambda ctrl: ctrl in available
        )
        values = {
            "active_dut_controller": "ccd_gsc_nt",
            "ccd_gsc_nt.ec_feat": "0",
        }
        drv._servod_get = unittest.mock.MagicMock(side_effect=values.__getitem__)

        drv._power_on_bytype(drv.REC_ON, drv._REC_TYPE_REC_ON)

        self.assertEqual(
            drv._servod_get.call_args_list,
            [
                unittest.mock.call("active_dut_controller"),
                unittest.mock.call("ccd_gsc_nt.ec_feat"),
            ],
        )
        drv._servod_set.assert_has_calls(
            [
                unittest.mock.call("ccd_gsc_nt.ec_uart_regexp", "None"),
                unittest.mock.call(
                    "ccd_gsc_nt.ec_uart_cmd", "wdt disable watchdog@4000c000"
                ),
            ]
        )
        self.assertEqual(
            drv._driver_client.LimitEcDriverChannel.call_args_list,
            [
                unittest.mock.call(prefix="ccd_gsc_nt"),
                unittest.mock.call(prefix="ccd_gsc_nt"),
            ],
        )
        self.assertEqual(
            drv._driver_client.IssueCmdGetResult.call_args_list,
            [
                unittest.mock.call(
                    prefix="ccd_gsc_nt",
                    cmds="reboot wait-ext ap-off",
                    regex_list=["Waiting"],
                    flush=True,
                    time_out=6,
                ),
                unittest.mock.call(
                    prefix="ccd_gsc_nt",
                    cmds=drv._HOSTEVENT_CMD_REC_ON,
                    regex_list=["Events:"],
                    flush=True,
                    time_out=DEFAULT_UART_TIMEOUT,
                ),
            ],
        )
        drv._driver_client.RestoreEcDriverChannel.assert_called_once_with(
            prefix="ccd_gsc_nt"
        )

    @unittest.mock.patch("time.sleep")
    def test_power_on_rec_on_falls_back_to_self_prefix(self, mock_sleep):
        """Test REC_ON uses self._prefix when active_dut_controller is 'neither'."""
        drv = self._make_driver(
            interface_prefix="ccd_gsc_nt",
            pre_ec_reset_cmd="wdt disable watchdog@4000c000",
        )
        drv._servod_has_control = unittest.mock.MagicMock(
            side_effect=lambda ctrl: ctrl == "active_dut_controller"
        )
        values = {
            "active_dut_controller": "neither",
            "ccd_gsc_nt.ec_feat": "0",
        }
        drv._servod_get = unittest.mock.MagicMock(side_effect=values.__getitem__)

        drv._power_on_bytype(drv.REC_ON, drv._REC_TYPE_REC_ON)

        drv._servod_get.assert_any_call("ccd_gsc_nt.ec_feat")
        drv._servod_set.assert_has_calls(
            [
                unittest.mock.call("ccd_gsc_nt.ec_uart_regexp", "None"),
                unittest.mock.call(
                    "ccd_gsc_nt.ec_uart_cmd", "wdt disable watchdog@4000c000"
                ),
            ]
        )
        drv._driver_client.RestoreEcDriverChannel.assert_called_once_with(
            prefix="ccd_gsc_nt"
        )

    @unittest.mock.patch("time.sleep")
    def test_power_on_rec_off_routes_via_active_controller(self, mock_sleep):
        """Test REC_OFF routes EC channel and hostevent calls to active controller."""
        drv = self._make_driver(interface_prefix="servo_micro")
        available = {"active_dut_controller", "ccd_gsc_nt.ec_uart_cmd"}
        drv._servod_has_control = unittest.mock.MagicMock(
            side_effect=lambda ctrl: ctrl in available
        )
        drv._servod_get = unittest.mock.MagicMock(return_value="ccd_gsc_nt")

        drv._power_on_bytype(drv.REC_OFF, drv._REC_TYPE_REC_OFF)

        drv._driver_client.LimitEcDriverChannel.assert_called_once_with(
            prefix="ccd_gsc_nt"
        )
        self.assertEqual(
            drv._driver_client.IssueCmdGetResult.call_args_list,
            [
                unittest.mock.call(
                    prefix="ccd_gsc_nt",
                    cmds=drv._HOSTEVENT_CMD_REC_OFF_CLEARB,
                    regex_list=["Events:"],
                    flush=True,
                    time_out=DEFAULT_UART_TIMEOUT,
                ),
                unittest.mock.call(
                    prefix="ccd_gsc_nt",
                    cmds=drv._HOSTEVENT_CMD_REC_OFF,
                    regex_list=["Events:"],
                    flush=True,
                    time_out=DEFAULT_UART_TIMEOUT,
                ),
            ],
        )
        drv._driver_client.RestoreEcDriverChannel.assert_called_once_with(
            prefix="ccd_gsc_nt"
        )

    def test_resolve_ec_prefix_fallbacks(self):
        """Test _resolve_ec_prefix falls back on query error or unknown prefix."""
        drv = self._make_driver(interface_prefix="servo_micro")
        drv._servod_has_control = unittest.mock.MagicMock(
            side_effect=lambda ctrl: ctrl == "active_dut_controller"
        )
        drv._servod_get = unittest.mock.MagicMock(side_effect=RuntimeError("gsc busy"))
        self.assertEqual(drv._resolve_ec_prefix(), "servo_micro")

        drv._servod_get = unittest.mock.MagicMock(return_value="ccd_gsc_nt")
        self.assertEqual(drv._resolve_ec_prefix(), "servo_micro")

    @unittest.mock.patch("time.sleep")
    def test_reset_cycle_pb_init_idle_routes_via_active_controller(self, mock_sleep):
        """Test _reset_cycle routes pb_init_idle checks via active controller."""
        drv = self._make_driver(interface_prefix="servo_micro", pb_init_idle="yes")
        available = {"active_dut_controller", "ccd_gsc_nt.ec_uart_cmd"}
        drv._servod_has_control = unittest.mock.MagicMock(
            side_effect=lambda ctrl: ctrl in available
        )
        drv._power_on = unittest.mock.MagicMock()

        # When DUT is already in S0, do not spuriously call _power_on(REC_OFF).
        values = {
            "active_dut_controller": "ccd_gsc_nt",
            "ccd_gsc_nt.ec_system_powerstate": "S0",
        }
        drv._servod_get = unittest.mock.MagicMock(side_effect=values.__getitem__)
        drv._reset_cycle()

        self.assertEqual(
            drv._servod_get.call_args_list,
            [
                unittest.mock.call("active_dut_controller"),
                unittest.mock.call("ccd_gsc_nt.ec_system_powerstate"),
            ],
        )
        drv._servod_set.assert_called_once_with("ccd_gsc_nt.ec_uart_regexp", "None")
        drv._power_on.assert_not_called()
        drv._cold_reset.assert_called_once()

        # When DUT is in G3, clear regexp on active controller and boot AP first.
        drv._servod_get.reset_mock()
        drv._servod_set.reset_mock()
        drv._cold_reset.reset_mock()
        values["ccd_gsc_nt.ec_system_powerstate"] = "G3"
        drv._reset_cycle()

        drv._servod_set.assert_called_once_with("ccd_gsc_nt.ec_uart_regexp", "None")
        drv._power_on.assert_called_once_with(drv.REC_OFF)
        drv._cold_reset.assert_called_once()
