# Copyright 2026 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.
from collections.abc import Mapping, Sequence
import unittest
from unittest import mock

from servo.common.proto.servo_dev_pb2 import BoolResponse
from servo.drv.hw_driver import HwDriverError
from servo.drv.macro import macro


# Placeholder gRPC address passed to macro driver instances in unit tests.
_TEST_GRPC_ADDRESS = ("localhost", 9999)


def _create_content_macro(
    steps_by_state: Mapping[str, Sequence[str]],
    command_mode: str = "set",
) -> macro:
    """Creates a macro driver configured via XML <content> macro_map.

    Args:
        steps_by_state: Mapping from macro state name to sub-control strings.
        command_mode: Driver mode ('set' or 'get').

    Returns:
        Configured macro driver instance with a mocked interface.
    """
    params = {
        "cmd": command_mode,
        "CONTENT": {
            "macro_map": {
                state: list(steps) for state, steps in steps_by_state.items()
            },
        },
    }
    return macro(
        grpc_core_addr=_TEST_GRPC_ADDRESS,
        grpc_data_addr=_TEST_GRPC_ADDRESS,
        interface=mock.MagicMock(),
        params=params,
    )


class TestMacro(unittest.TestCase):
    def setUp(self):
        self.mock_interface = mock.MagicMock()
        self.mock_logger = mock.MagicMock()
        self.params = {
            "cmd": "set",
            "set_value_on": "subcontrol0:on sleep:5 subcontrol1:18 subcontrol2:on subcontrol3:cmd0 subcontrol3:cmd1",
            "set_value_off": "subcontrol2:off subcontrol0:off subcontrol3:reset",
            "get_controls": "subcontrol0 subcontrol2",
            "CONTENT": None,
        }
        self.instance = macro(
            grpc_core_addr=("localhost", 9999),
            grpc_data_addr=("localhost", 9999),
            interface=self.mock_interface,
            params=self.params,
        )
        response = BoolResponse(value=True)
        self.instance._driver_client.HasControl = mock.MagicMock(return_value=response)

    @mock.patch("servo.drv.macro.macro._servod_get")
    @mock.patch("servo.drv.macro.macro._servod_set")
    def test_set(self, mock_servod_set, mock_servod_get):
        mock_servod_get.return_value = "not_applicable"
        self.instance._set("on")

        mock_servod_set.assert_any_call("subcontrol0", "on")
        mock_servod_set.assert_any_call("sleep", "5")
        mock_servod_set.assert_any_call("subcontrol1", "18")
        mock_servod_set.assert_any_call("subcontrol2", "on")

    @mock.patch("servo.drv.macro.macro._servod_get")
    def test_get(self, mock_servod_get):
        mock_servod_get.return_value = "not_applicable"

        result = self.instance._get()

        self.assertEqual(result, self.instance._STATE_UNKNOWN)

    def test_set_invalid_state(self):
        with self.assertRaises(HwDriverError):
            self.instance._set("invalid_state")

    @mock.patch.object(macro, "_servod_has_control", autospec=True)
    @mock.patch.object(macro, "_servod_get", autospec=True)
    @mock.patch.object(macro, "_servod_set", autospec=True)
    def test_given_ccd_active_when_set_then_caches_prefix_and_routes_to_ccd(
        self,
        mock_servod_set: mock.MagicMock,
        mock_servod_get: mock.MagicMock,
        mock_servod_has_control: mock.MagicMock,
    ) -> None:
        driver = _create_content_macro(
            {
                "on": [
                    "active.ec_uart_regexp:None",
                    "active.ec_uart_cmd:reboot cancel",
                    "active.ec_uart_cmd:apshutdown",
                    "sleep:5",
                    "active.ec_uart_cmd:gpioset en_s5_rails 1",
                ],
            }
        )
        available_controls = frozenset(
            {
                "active_dut_controller",
                "ccd_cr50.ec_uart_regexp",
                "ccd_cr50.ec_uart_cmd",
                "sleep",
            }
        )

        def has_control(_driver: macro, control: str) -> bool:
            return control in available_controls

        mock_servod_has_control.side_effect = has_control
        mock_servod_get.return_value = "ccd_cr50"

        driver._set("on")

        mock_servod_get.assert_called_once_with(driver, "active_dut_controller")
        mock_servod_set.assert_has_calls(
            [
                mock.call(driver, "ccd_cr50.ec_uart_regexp", "None"),
                mock.call(driver, "ccd_cr50.ec_uart_cmd", "reboot cancel"),
                mock.call(driver, "ccd_cr50.ec_uart_cmd", "apshutdown"),
                mock.call(driver, "sleep", "5"),
                mock.call(driver, "ccd_cr50.ec_uart_cmd", "gpioset en_s5_rails 1"),
            ]
        )

    @mock.patch.object(macro, "_servod_has_control", autospec=True)
    @mock.patch.object(macro, "_servod_get", autospec=True)
    @mock.patch.object(macro, "_servod_set", autospec=True)
    def test_given_no_active_controller_when_set_then_uses_main_device(
        self,
        mock_servod_set: mock.MagicMock,
        mock_servod_get: mock.MagicMock,
        mock_servod_has_control: mock.MagicMock,
    ) -> None:
        driver = _create_content_macro({"on": ["active.ec_uart_cmd:apshutdown"]})
        available_controls = frozenset({"ec_uart_cmd"})

        def has_control(_driver: macro, control: str) -> bool:
            return control in available_controls

        mock_servod_has_control.side_effect = has_control

        driver._set("on")

        mock_servod_get.assert_not_called()
        mock_servod_set.assert_called_once_with(driver, "ec_uart_cmd", "apshutdown")

    @mock.patch.object(macro, "_servod_has_control", autospec=True)
    @mock.patch.object(macro, "_servod_get", autospec=True)
    @mock.patch.object(macro, "_servod_set", autospec=True)
    def test_given_neither_active_when_set_then_uses_main_device(
        self,
        mock_servod_set: mock.MagicMock,
        mock_servod_get: mock.MagicMock,
        mock_servod_has_control: mock.MagicMock,
    ) -> None:
        driver = _create_content_macro({"on": ["active.ec_uart_cmd:apshutdown"]})
        available_controls = frozenset({"active_dut_controller", "ec_uart_cmd"})

        def has_control(_driver: macro, control: str) -> bool:
            return control in available_controls

        mock_servod_has_control.side_effect = has_control
        mock_servod_get.return_value = "neither"

        driver._set("on")

        mock_servod_get.assert_called_once_with(driver, "active_dut_controller")
        mock_servod_set.assert_called_once_with(driver, "ec_uart_cmd", "apshutdown")

    @mock.patch.object(macro, "_servod_has_control", autospec=True)
    @mock.patch.object(macro, "_servod_get", autospec=True)
    @mock.patch.object(macro, "_servod_set", autospec=True)
    def test_given_suffixed_device_when_set_then_uses_active_prefix(
        self,
        mock_servod_set: mock.MagicMock,
        mock_servod_get: mock.MagicMock,
        mock_servod_has_control: mock.MagicMock,
    ) -> None:
        driver = _create_content_macro({"on": ["active.ec_uart_cmd:apshutdown"]})
        available_controls = frozenset({"active_dut_controller", "active.ec_uart_cmd"})

        def has_control(_driver: macro, control: str) -> bool:
            return control in available_controls

        mock_servod_has_control.side_effect = has_control
        mock_servod_get.return_value = "ccd_cr50"

        driver._set("on")

        self.assertEqual(
            mock_servod_has_control.call_args_list,
            [
                mock.call(driver, "active_dut_controller"),
                mock.call(driver, "ccd_cr50.ec_uart_cmd"),
                mock.call(driver, "active.ec_uart_cmd"),
            ],
        )
        mock_servod_set.assert_called_once_with(
            driver, "active.ec_uart_cmd", "apshutdown"
        )

    @mock.patch.object(macro, "_servod_has_control", autospec=True)
    @mock.patch.object(macro, "_servod_get", autospec=True)
    @mock.patch.object(macro, "_servod_set", autospec=True)
    def test_given_controller_switch_when_set_then_requeries_active(
        self,
        mock_servod_set: mock.MagicMock,
        mock_servod_get: mock.MagicMock,
        mock_servod_has_control: mock.MagicMock,
    ) -> None:
        driver = _create_content_macro(
            {
                "on": [
                    "active.ec_uart_cmd:apshutdown",
                    "active_dut_controller:ccd_cr50",
                    "active.ec_uart_cmd:version",
                ],
            }
        )
        available_controls = frozenset(
            {
                "active_dut_controller",
                "c2d2.ec_uart_cmd",
                "ccd_cr50.ec_uart_cmd",
            }
        )

        def has_control(_driver: macro, control: str) -> bool:
            return control in available_controls

        mock_servod_has_control.side_effect = has_control
        mock_servod_get.side_effect = ["c2d2", "ccd_cr50"]

        driver._set("on")

        self.assertEqual(mock_servod_get.call_count, 2)
        mock_servod_set.assert_has_calls(
            [
                mock.call(driver, "c2d2.ec_uart_cmd", "apshutdown"),
                mock.call(driver, "active_dut_controller", "ccd_cr50"),
                mock.call(driver, "ccd_cr50.ec_uart_cmd", "version"),
            ]
        )

    @mock.patch.object(macro, "_servod_has_control", autospec=True)
    @mock.patch.object(macro, "_servod_get", autospec=True)
    def test_given_ccd_active_when_get_then_caches_prefix_and_matches(
        self,
        mock_servod_get: mock.MagicMock,
        mock_servod_has_control: mock.MagicMock,
    ) -> None:
        driver = _create_content_macro(
            {
                "on": [
                    "active.ec_uart_regexp:None",
                    "active.ec_uart_cmd:apshutdown",
                ],
            },
            command_mode="get",
        )
        available_controls = frozenset(
            {
                "active_dut_controller",
                "ccd_cr50.ec_uart_regexp",
                "ccd_cr50.ec_uart_cmd",
            }
        )
        value_by_control = {
            "active_dut_controller": "ccd_cr50",
            "ccd_cr50.ec_uart_regexp": "None",
            "ccd_cr50.ec_uart_cmd": "apshutdown",
        }

        def has_control(_driver: macro, control: str) -> bool:
            return control in available_controls

        def get_control(_driver: macro, control: str) -> str:
            return value_by_control[control]

        mock_servod_has_control.side_effect = has_control
        mock_servod_get.side_effect = get_control

        state = driver._get()

        self.assertEqual(state, "on")
        active_controller_calls = [
            call
            for call in mock_servod_get.call_args_list
            if call == mock.call(driver, "active_dut_controller")
        ]
        self.assertEqual(len(active_controller_calls), 1)

    @mock.patch.object(macro, "_servod_has_control", autospec=True)
    @mock.patch.object(macro, "_servod_get", autospec=True)
    @mock.patch.object(macro, "_servod_set", autospec=True)
    def test_given_leading_step_when_set_then_queries_active_before_steps(
        self,
        mock_servod_set: mock.MagicMock,
        mock_servod_get: mock.MagicMock,
        mock_servod_has_control: mock.MagicMock,
    ) -> None:
        driver = _create_content_macro(
            {
                "on": [
                    "cold_reset:on",
                    "active.ec_uart_cmd:apshutdown",
                ],
            }
        )
        available_controls = frozenset(
            {
                "active_dut_controller",
                "cold_reset",
                "ccd_cr50.ec_uart_cmd",
            }
        )
        events: list[str] = []

        def has_control(_driver: macro, control: str) -> bool:
            return control in available_controls

        def get_control(_driver: macro, control: str) -> str:
            events.append(f"get:{control}")
            return "ccd_cr50"

        def set_control(_driver: macro, control: str, value: str) -> None:
            events.append(f"set:{control}:{value}")

        mock_servod_has_control.side_effect = has_control
        mock_servod_get.side_effect = get_control
        mock_servod_set.side_effect = set_control

        driver._set("on")

        self.assertEqual(
            events,
            [
                "get:active_dut_controller",
                "set:cold_reset:on",
                "set:ccd_cr50.ec_uart_cmd:apshutdown",
            ],
        )

    @mock.patch.object(macro, "_servod_has_control", autospec=True)
    @mock.patch.object(macro, "_servod_get", autospec=True)
    @mock.patch.object(macro, "_servod_set", autospec=True)
    def test_given_ccd_active_when_set_then_checks_has_control_once(
        self,
        mock_servod_set: mock.MagicMock,
        mock_servod_get: mock.MagicMock,
        mock_servod_has_control: mock.MagicMock,
    ) -> None:
        driver = _create_content_macro({"on": ["active.ec_uart_cmd:apshutdown"]})
        available_controls = frozenset(
            {"active_dut_controller", "ccd_cr50.ec_uart_cmd"}
        )

        def has_control(_driver: macro, control: str) -> bool:
            return control in available_controls

        mock_servod_has_control.side_effect = has_control
        mock_servod_get.return_value = "ccd_cr50"

        driver._set("on")

        self.assertEqual(
            mock_servod_has_control.call_args_list,
            [
                mock.call(driver, "active_dut_controller"),
                mock.call(driver, "ccd_cr50.ec_uart_cmd"),
            ],
        )
        mock_servod_set.assert_called_once_with(
            driver, "ccd_cr50.ec_uart_cmd", "apshutdown"
        )

    @mock.patch.object(macro, "_servod_has_control", autospec=True)
    @mock.patch.object(macro, "_servod_get", autospec=True)
    @mock.patch.object(macro, "_servod_set", autospec=True)
    def test_given_missing_active_control_when_set_then_logs_and_skips(
        self,
        mock_servod_set: mock.MagicMock,
        mock_servod_get: mock.MagicMock,
        mock_servod_has_control: mock.MagicMock,
    ) -> None:
        driver = _create_content_macro(
            {"on": ["active.ec_uart_cmd:apshutdown", "missing_ctrl:on"]}
        )
        available_controls = frozenset({"active_dut_controller"})

        def has_control(_driver: macro, control: str) -> bool:
            return control in available_controls

        mock_servod_has_control.side_effect = has_control
        mock_servod_get.return_value = "ccd_cr50"

        with self.assertLogs(level="INFO") as captured_logs:
            driver._set("on")

        self.assertEqual(
            mock_servod_has_control.call_args_list,
            [
                mock.call(driver, "active_dut_controller"),
                mock.call(driver, "ccd_cr50.ec_uart_cmd"),
                mock.call(driver, "active.ec_uart_cmd"),
                mock.call(driver, "missing_ctrl"),
            ],
        )
        mock_servod_set.assert_not_called()
        self.assertTrue(
            any("active.ec_uart_cmd" in line for line in captured_logs.output)
        )
        self.assertTrue(any("missing_ctrl" in line for line in captured_logs.output))

    @mock.patch.object(macro, "_servod_has_control", autospec=True)
    @mock.patch.object(macro, "_servod_get", autospec=True)
    def test_given_missing_main_active_control_when_get_then_skips_fallback(
        self,
        mock_servod_get: mock.MagicMock,
        mock_servod_has_control: mock.MagicMock,
    ) -> None:
        driver = _create_content_macro(
            {"on": ["active.ec_uart_cmd:apshutdown", "missing_ctrl:on"]},
            command_mode="get",
        )
        available_controls: frozenset[str] = frozenset()

        def has_control(_driver: macro, control: str) -> bool:
            return control in available_controls

        mock_servod_has_control.side_effect = has_control

        state = driver._get()

        self.assertEqual(state, driver._STATE_UNKNOWN)
        self.assertEqual(
            mock_servod_has_control.call_args_list,
            [
                mock.call(driver, "active_dut_controller"),
                mock.call(driver, "ec_uart_cmd"),
                mock.call(driver, "missing_ctrl"),
            ],
        )
        mock_servod_get.assert_not_called()

    @mock.patch.object(macro, "_servod_has_control", autospec=True)
    @mock.patch.object(macro, "_servod_get", autospec=True)
    def test_given_earlier_state_matches_when_get_then_skips_active(
        self,
        mock_servod_get: mock.MagicMock,
        mock_servod_has_control: mock.MagicMock,
    ) -> None:
        driver = _create_content_macro(
            {
                "off": ["cold_reset:off"],
                "on": ["active.ec_uart_cmd:apshutdown"],
            },
            command_mode="get",
        )
        available_controls = frozenset(
            {"active_dut_controller", "cold_reset", "ccd_cr50.ec_uart_cmd"}
        )

        def has_control(_driver: macro, control: str) -> bool:
            return control in available_controls

        mock_servod_has_control.side_effect = has_control
        mock_servod_get.return_value = "off"

        state = driver._get()

        self.assertEqual(state, "off")
        mock_servod_get.assert_called_once_with(driver, "cold_reset")
