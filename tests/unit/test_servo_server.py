# Copyright 2022 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

from collections.abc import Sequence
import json
import os
from typing import Any
import unittest
import unittest.mock

from servo.common import servo_dev_templates
from servo.core import servo_dev
from servo.core import servo_server
from servo.utils import diagnose


def _make_mock_servo_device(
    device_type: str,
    hwinit_controls: Sequence[tuple[str, str]],
    child_devices: Sequence[Any] = (),
    root_hub_device: Any = None,
) -> unittest.mock.MagicMock:
    """Builds a mock ServoDevice configured with a real template and hierarchy.

    Args:
      device_type: Servo template TYPE string (for example "servo_v4p1").
      hwinit_controls: Sequence of (control_name, init_value) tuples.
      child_devices: Child ServoDevice mocks hanging off this device.
      root_hub_device: Root hub ServoDevice mock, or None for standalone.

    Returns:
      Configured MagicMock with spec=servo_dev.ServoDevice.
    """
    device = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
    device.template = servo_dev_templates.get_template_class_by_name(device_type)
    device.get_hwinit_controls.return_value = list(hwinit_controls)
    device.get_child_devices.return_value = list(child_devices)
    device.get_root_hub_device.return_value = root_hub_device
    return device


class TestServod(unittest.TestCase):
    """Test Servod."""

    def test_add_device(self):
        """Test add_device()."""
        servod = servo_server.Servod()
        servod.add_serial_number = unittest.mock.MagicMock()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev.get_id = unittest.mock.MagicMock(return_value="id")
        dev.add_prefix = unittest.mock.MagicMock()
        dev._serial = "serial"

        servod.add_device(dev, "main")

        self.assertEqual(servod._unique_devices["id"], dev)
        self.assertEqual(servod._devices["main"], dev)
        self.assertEqual(servod._devices[""], dev)
        servod.add_serial_number.assert_any_call("main", "serial")
        servod.add_serial_number.assert_any_call("", "serial")

    def test_add_device_error(self):
        """Test add_device()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev2 = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._devices["main"] = dev

        with self.assertRaisesRegex(
            servo_server.ServodError,
            "ServoDevice prefix main already represents device",
        ):
            servod.add_device(dev2, "main")

    def test_add_device_duplicate_device(self):
        """Test add_device()."""
        servod = servo_server.Servod()
        servod._logger.debug = unittest.mock.MagicMock()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._devices["main"] = dev

        servod.add_device(dev, "main")

        servod._logger.debug.assert_any_call(
            "ServoDevice prefix %s is already added as %s.", "main", dev
        )

    def test_reinitialize(self):
        """Test reinitialize()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev2 = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev.reinitialize = unittest.mock.MagicMock()
        dev2.reinitialize = unittest.mock.MagicMock()
        servod._unique_devices = {"dev": dev, "dev2": dev2}

        servod.reinitialize()

        dev.reinitialize.assert_called_once()
        dev2.reinitialize.assert_called_once()

    def test_close(self):
        """Test close()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev2 = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev.close = unittest.mock.MagicMock()
        dev2.close = unittest.mock.MagicMock()
        servod._unique_devices = {"dev": dev, "dev2": dev2}

        servod.close()

        dev.close.assert_called_once()
        dev2.close.assert_called_once()

    def test_get_devices(self):
        """Test get_devices()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev2 = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._unique_devices = {"dev": dev, "dev2": dev2}

        self.assertEqual(servod.get_devices(), [dev, dev2])

    def test_get_control_prefix_and_name(self):
        """Test _get_control_prefix_and_name()."""
        self.assertEqual(
            servo_server.Servod._get_control_prefix_and_name("cold_reset"),
            ("", "cold_reset"),
        )
        self.assertEqual(
            servo_server.Servod._get_control_prefix_and_name("ccd_cr50.cold_reset"),
            ("ccd_cr50", "cold_reset"),
        )
        with self.assertRaisesRegex(
            servo_server.ServodError,
            "Name 'ccd.cr50.cold_reset' is malformed: at most one '.' is allowed.",
        ):
            servo_server.Servod._get_control_prefix_and_name("ccd.cr50.cold_reset")

    def test_is_main_dev_prefix(self):
        """Test _is_main_dev_prefix()."""
        servod = servo_server.Servod()
        self.assertTrue(servod._is_main_dev_prefix(""))
        self.assertTrue(servod._is_main_dev_prefix("main"))
        self.assertFalse(servod._is_main_dev_prefix("testing"))

    @unittest.mock.patch(
        "servo.core.servo_server.Servod._get_control_prefix_and_name",
        unittest.mock.MagicMock(return_value=("", "cold_reset")),
    )
    def test_get_dev_and_name(self):
        """Test _get_dev_and_name()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev2 = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._devices = {"dev": dev, "dev2": dev2, "": dev, "main": dev, "root": dev2}
        dev.is_control = unittest.mock.MagicMock(return_value=False)
        dev2.is_control = unittest.mock.MagicMock(return_value=True)

        self.assertEqual(servod._get_dev_and_name("cold_reset"), (dev2, "cold_reset"))

    @unittest.mock.patch(
        "servo.core.servo_server.Servod._get_control_prefix_and_name",
        unittest.mock.MagicMock(return_value=("testing", "cold_reset")),
    )
    def test_get_dev_and_name_invalid_prefix(self):
        """Test _get_dev_and_name() in case the prefix is invalid."""
        servod = servo_server.Servod()
        with self.assertRaisesRegex(
            servo_server.ServodError, "No servo device registered for prefix testing"
        ):
            servod._get_dev_and_name("ccd_cr50.cold_reset")

    @unittest.mock.patch(
        "servo.core.servo_server.Servod._get_control_prefix_and_name",
        unittest.mock.MagicMock(return_value=("", "cold_reset")),
    )
    def test_get_dev_and_name_error(self):
        """Test _get_dev_and_name() in case the control does not exist."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev2 = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._devices = {"dev": dev, "dev2": dev2, "": dev, "main": dev, "root": dev2}
        dev.is_control = unittest.mock.MagicMock(return_value=False)
        dev2.is_control = unittest.mock.MagicMock(return_value=False)
        servod._controls = ["main.cold_reset", "root.cold_reset", "ccd_cr50.cold_reset"]

        with self.assertRaisesRegex(
            servo_server.ServodError,
            "No control named 'cold_reset' registered with any connected servo device.",
        ):
            servod._get_dev_and_name("cold_reset")

    def test_get(self):
        """Test get()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._get_dev_and_name = unittest.mock.MagicMock(
            return_value=(dev, "cold_reset")
        )
        dev.get = unittest.mock.MagicMock(return_value="on")

        self.assertEqual(servod.get("cold_reset"), "on")

    def test_get_serial(self):
        """Test get()."""
        servod = servo_server.Servod()
        servod.get_legacy_serial_number = unittest.mock.MagicMock(return_value="12345")

        self.assertEqual(servod.get("ccd_serialname"), "12345")

    def test_get_legacy_serial_number(self):
        """Test get_legacy_serial_number()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev2 = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev3 = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev.template = servo_dev_templates.get_template_class_by_name("servo_v4p1")
        dev2.template = servo_dev_templates.get_template_class_by_name("ccd_cr50")
        dev3.template = servo_dev_templates.get_template_class_by_name("c2d2")
        servod._unique_devices = {"dev": dev, "dev2": dev2, "dev3": dev3}
        dev._serial = "dev_serial"
        dev2._serial = "dev2_serial"
        dev3._serial = "dev3_serial"
        servod.get_main_device = unittest.mock.MagicMock(return_value=dev)
        self.assertEqual(servod.get("_serialname"), "dev_serial")
        self.assertEqual(servod.get("111._serialname"), "dev_serial")
        self.assertEqual(servod.get("ccd_serialname"), "dev2_serial")
        self.assertEqual(servod.get("c_serialname"), "unknown")
        self.assertEqual(servod.get("servo_micro_serialname"), "unknown")

    def test_set(self):
        """Test set()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._get_dev_and_name = unittest.mock.MagicMock(
            return_value=(dev, "cold_reset")
        )
        dev.set = unittest.mock.MagicMock()

        servod.set("cold_reset", "on")
        dev.set.assert_called_once_with("cold_reset", "on")

    def test_update_known_ctrls(self):
        """Test update_known_ctrls()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev2 = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._devices = {"dev": dev, "dev2": dev2, "": dev, "root": dev2}
        dev.get_all_controls = unittest.mock.MagicMock(
            return_value=set(["ctrl1", "ctrl2"])
        )
        dev2.get_all_controls = unittest.mock.MagicMock(
            return_value=set(["ctrl1", "ctrl2"])
        )

        servod.update_known_ctrls()
        self.assertEqual(
            servod._controls,
            [
                "ctrl1",
                "ctrl2",
                "dev.ctrl1",
                "dev.ctrl2",
                "dev2.ctrl1",
                "dev2.ctrl2",
                "root.ctrl1",
                "root.ctrl2",
            ],
        )

    def test_has_control(self):
        """Test has_control()."""
        servod = servo_server.Servod()
        servod._controls = [
            "cold_reset",
            "main.cold_reset",
            "root.cold_reset",
            "ccd_cr50.cold_reset",
        ]

        self.assertTrue(servod.has_control("root.cold_reset"))
        self.assertFalse(servod.has_control("warm_reset"))

    def test_doc_all(self):
        """Test doc_all()."""
        servod = servo_server.Servod()
        servod.update_known_ctrls = unittest.mock.MagicMock()
        servod._controls = [
            "cold_reset",
            "main.cold_reset",
            "root.cold_reset",
            "ccd_cr50.cold_reset",
        ]
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._get_dev_and_name = unittest.mock.MagicMock(
            return_value=(dev, "cold_reset")
        )
        dev.get_control_str = unittest.mock.MagicMock(return_value="ctrl_str")

        self.assertEqual(servod.doc_all(), "ctrl_str\nctrl_str\nctrl_str\nctrl_str")

    def test_doc(self):
        """Test doc()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._get_dev_and_name = unittest.mock.MagicMock(
            return_value=(dev, "cold_reset")
        )
        dev.doc = unittest.mock.MagicMock(return_value="doc_res")

        self.assertEqual(servod.doc("cold_reset"), "doc_res")

    def test_set_get_all(self):
        """Test set_get_all()."""
        servod = servo_server.Servod()
        servod.set = unittest.mock.MagicMock(return_value="set_res")
        servod.get = unittest.mock.MagicMock(return_value="get_res")

        self.assertEqual(
            servod.set_get_all(["cold_reset", "cold_reset:on", "warm_reset"]),
            ["get_res", "set_res", "get_res"],
        )

    def test_get_all(self):
        """Test get_all()."""
        servod = servo_server.Servod()
        servod.update_known_ctrls = unittest.mock.MagicMock()
        servod._controls = [
            "cold_reset",
            "main.cold_reset",
            "root.cold_reset",
            "ccd_cr50.cold_reset",
        ]
        servod.get = unittest.mock.MagicMock(side_effect=["on", ValueError("valueerr")])

        self.assertEqual(
            servod.get_all(False), "ccd_cr50.cold_reset:ERR\ncold_reset:on"
        )

    def test_get_all_verbose(self):
        """Test get_all()."""
        servod = servo_server.Servod()
        servod.update_known_ctrls = unittest.mock.MagicMock()
        servod._controls = [
            "cold_reset",
            "main.cold_reset",
            "root.cold_reset",
            "ccd_cr50.cold_reset",
        ]
        servod.get = unittest.mock.MagicMock(side_effect=["on", ValueError("valueerr")])
        servod.doc = unittest.mock.MagicMock(return_value="doc")

        self.assertEqual(
            servod.get_all(True),
            "GET ccd_cr50.cold_reset = ERR :: doc\nGET cold_reset = on :: doc",
        )

    def test_echo(self):
        """Test echo()."""
        servod = servo_server.Servod()
        self.assertEqual(servod.echo("cold_reset"), "ECH0ING: cold_reset")

    def test_get_board(self):
        """Test get_board()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev.board = "atlas"
        servod.get_main_device = unittest.mock.MagicMock(return_value=dev)
        self.assertEqual(servod.get_board(), "atlas")

    def test_get_base_board(self):
        """Test get_base_board()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev.base_board = "atlas"
        servod.get_main_device = unittest.mock.MagicMock(return_value=dev)
        self.assertEqual(servod.get_base_board(), "atlas")

    def test_get_servo_serials(self):
        """Test get_servo_serials()."""
        servod = servo_server.Servod()
        servod.add_serial_number("dev", "serial")
        self.assertEqual(servod.get_servo_serials(), {"dev": "serial"})

    def test_add_serial_number(self):
        """Test add_serial_number()."""
        servod = servo_server.Servod()
        servod.add_serial_number("dev", "serial")
        self.assertEqual(servod._serialnames["dev"], "serial")

    def test_get_main_device(self):
        """Test get_main_device()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev2 = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._devices = {"dev": dev, "dev2": dev2, "main": dev}
        self.assertEqual(servod.get_main_device(), dev)

    def test_get_root_device(self):
        """Test get_root_device()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev2 = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._devices = {"dev": dev, "dev2": dev2, "": dev}
        self.assertIsNone(servod.get_root_device())

        servod._devices[servo_dev_templates.ROOT_DEV_PREFIX] = dev2
        self.assertEqual(servod.get_root_device(), dev2)

    def test_get_controls_for_tag(self):
        """Test get_controls_for_tag()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev2 = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._devices = {"dev": dev, "dev2": dev2, "": dev}
        servod.get_main_device = unittest.mock.MagicMock(return_value=dev)
        servod.get_root_device = unittest.mock.MagicMock(return_value=dev2)
        dev.get_controls_for_tag = unittest.mock.MagicMock(
            return_value=["ctrl1", "ctrl2"]
        )
        dev2.get_controls_for_tag = unittest.mock.MagicMock(
            return_value=["ctrl1", "ctrl2"]
        )

        self.assertEqual(servod.get_controls_for_tag("tag"), ["ctrl1", "ctrl2"])

    def test_get_config_files(self):
        """Test get_config_files()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev2 = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev.get_config_files = unittest.mock.MagicMock(return_value=["file1", "file2"])
        dev2.get_config_files = unittest.mock.MagicMock(return_value=["file3"])
        servod._devices = {"dev-p": dev, "dev2-p": dev2}

        self.assertEqual(
            servod.get_config_files(),
            {"dev-p": ["file1", "file2"], "dev2-p": ["file3"]},
        )

    def test_get_metadata_bypass(self):
        """Test that metadata controls bypass the driver and return directly."""
        servod = servo_server.Servod()
        # Mock dependencies
        servod.get_config_files = unittest.mock.MagicMock(
            return_value={"main": ["config1.xml"]}
        )
        servod._get_version = unittest.mock.MagicMock(return_value="servo_v4p1")

        mock_dev = unittest.mock.MagicMock()
        mock_dev._serial = "12345"
        mock_dev.to_json.return_value = '{"serial": "12345"}'

        servod.get_devices = unittest.mock.MagicMock(return_value=[mock_dev])
        servod.get_root_device = unittest.mock.MagicMock(return_value=mock_dev)
        servod.get_servo_serials = unittest.mock.MagicMock(
            return_value={"main": "12345"}
        )

        # Test config_files
        res = servod.get("config_files")
        config = json.loads(res)
        self.assertEqual(config["main"], ["config1.xml"])

        # Test servo_type
        res = servod.get("servo_type")
        self.assertEqual(res, "servo_v4p1")

        # Test serialname
        res = servod.get("serialname")
        self.assertEqual(res, "12345")

        # Test serialnames
        res = servod.get("serialnames")
        serials = json.loads(res)
        self.assertEqual(serials["main"], "12345")

        # Test devices
        res = servod.get("devices")
        devices = json.loads(res)
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0]["serial"], "12345")

        # Test servod_pid
        res = servod.get("servod_pid")
        self.assertEqual(res, os.getpid())

    def test_get_interface_list(self):
        """Test get_interface_list()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev2 = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev.__str__ = unittest.mock.MagicMock(return_value="dev-p")
        dev2.__str__ = unittest.mock.MagicMock(return_value="dev2-p")
        dev.get_interface_list = unittest.mock.MagicMock(
            return_value=["interface1", "interface2"]
        )
        dev2.get_interface_list = unittest.mock.MagicMock(return_value=["interface3"])
        servod._unique_devices = {"dev": dev, "dev2": dev2}

        self.assertEqual(
            servod.get_interface_list(),
            [
                ("dev-p", "interface1"),
                ("dev-p", "interface2"),
                ("dev2-p", "interface3"),
            ],
        )

    def test_validate_dut_controller(self):
        """Test validate_dut_controller()."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev2 = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        dev.template = servo_dev_templates.get_template_class_by_name("servo_v4")
        dev.template = servo_dev_templates.get_template_class_by_name("ccd_cr50")
        servod._unique_devices = {"dev": dev, "dev2": dev2}
        servod.validate_dut_controller()

    def test_validate_dut_controller_no_board(self):
        """Test validate_dut_controller() in case no board is specified."""
        servod = servo_server.Servod()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._unique_devices = {"dev": dev}
        dev.template = servo_dev_templates.get_template_class_by_name("servo_v4")
        servod.get_board = unittest.mock.MagicMock(return_value=None)
        servod.validate_dut_controller()

    @unittest.mock.patch("servo.utils.diagnose.diagnose_ccd")
    @unittest.mock.patch("servo.core.recovery.is_recovery_active")
    def test_validate_dut_controller_recovery(
        self, mock_is_recovery_active, mock_diagnose_ccd
    ):
        """Test validate_dut_controller() under recovery mode."""
        servod = servo_server.Servod()
        servod._logger.error = unittest.mock.MagicMock()
        servod._logger.info = unittest.mock.MagicMock()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._unique_devices = {"dev": dev}
        dev.template = servo_dev_templates.get_template_class_by_name("servo_v4")
        servod.get_board = unittest.mock.MagicMock(return_value="atlas")
        servod.get = unittest.mock.MagicMock(return_value="type-c")
        servod.set = unittest.mock.MagicMock()
        servod.get_main_device = unittest.mock.MagicMock(return_value=dev)
        mock_diagnose_ccd.return_value = [diagnose.SBU_VOLTAGE_FLOAT]
        mock_is_recovery_active.return_value = True

        servod.validate_dut_controller()

        servod.set.assert_has_calls(
            [
                unittest.mock.call("dut_sbu_voltage_float_fault", "on"),
                unittest.mock.call("dut_controller_missing_fault", "on"),
            ]
        )
        servod._logger.error.assert_has_calls(
            [
                unittest.mock.call(
                    "No Servo Micro, C2D2, or CCD detected for %s", "board atlas"
                ),
                unittest.mock.call(
                    (
                        "Try flipping the USB type C cable if you were using servo v4"
                        " type C."
                    )
                ),
                unittest.mock.call(
                    "If flipping the cable allows CCD, please file a bug "
                    "against the DUT platform with reproducing details."
                ),
            ]
        )
        servod._logger.info.assert_called_once_with(
            "Will continue startup as recovery mode has been requested"
        )

    @unittest.mock.patch("servo.utils.diagnose.diagnose_ccd")
    @unittest.mock.patch("servo.core.recovery.is_recovery_active")
    def test_validate_dut_controller_erro(
        self, mock_is_recovery_active, mock_diagnose_ccd
    ):
        """Test validate_dut_controller() in case of error not under recovery mode."""
        servod = servo_server.Servod()
        servod._logger.error = unittest.mock.MagicMock()
        servod._logger.fatal = unittest.mock.MagicMock()
        dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        servod._unique_devices = {"dev": dev}
        dev.template = servo_dev_templates.get_template_class_by_name("servo_v4")
        servod.get_board = unittest.mock.MagicMock(return_value="atlas")
        servod.get = unittest.mock.MagicMock(return_value="type-c")
        servod.set = unittest.mock.MagicMock()
        servod.get_main_device = unittest.mock.MagicMock(return_value=dev)
        mock_diagnose_ccd.return_value = [diagnose.SBU_VOLTAGE_FLOAT]
        mock_is_recovery_active.return_value = False

        with self.assertRaises(SystemExit) as cm:
            servod.validate_dut_controller()

        self.assertEqual(cm.exception.code, -1)
        servod.set.assert_has_calls(
            [
                unittest.mock.call("dut_sbu_voltage_float_fault", "on"),
                unittest.mock.call("dut_controller_missing_fault", "on"),
            ]
        )
        servod._logger.error.assert_has_calls(
            [
                unittest.mock.call(
                    "No Servo Micro, C2D2, or CCD detected for %s", "board atlas"
                ),
                unittest.mock.call(
                    (
                        "Try flipping the USB type C cable if you were using servo v4"
                        " type C."
                    )
                ),
                unittest.mock.call(
                    "If flipping the cable allows CCD, please file a bug "
                    "against the DUT platform with reproducing details."
                ),
            ]
        )
        servod._logger.fatal.assert_called_once_with(
            "No device interface (Servo Micro, C2D2, or CCD) connected."
        )

    @unittest.mock.patch(
        "servo.core.servod.ServodStarter.__init__",
        unittest.mock.MagicMock(return_value=None),
    )
    def test_hwinit(self):
        """Test _hwinit()."""
        servod = servo_server.Servod()
        dev1 = unittest.mock.MagicMock()
        dev2 = unittest.mock.MagicMock()
        dev1.get_child_devices = unittest.mock.MagicMock(return_value=[])
        dev2.get_child_devices = unittest.mock.MagicMock(return_value=[dev1])
        dev1.get_hwinit_controls = unittest.mock.MagicMock(
            return_value=[("ctr1", "testing"), ("ctr2", "testing")]
        )
        dev2.get_hwinit_controls = unittest.mock.MagicMock(return_value=[])
        dev1.hwinit = unittest.mock.MagicMock()
        dev2.hwinit = unittest.mock.MagicMock()
        servod.get_devices = unittest.mock.MagicMock(return_value=[dev1, dev2])

        servod.hwinit(verbose=True)

        dev1.hwinit.assert_called_once_with(
            verbose=True,
            skip_controls=set(),
            step_init=False,
        )
        dev2.hwinit.assert_called_once_with(
            verbose=True,
            skip_controls={"ctr1", "ctr2"},
            step_init=False,
        )

    @unittest.mock.patch("servo.common.utils.servo_logging.logging.getLogger")
    def test_get_intercepted_logging(self, mock_get_logger):
        """Test that intercepted controls in get() are logged."""
        # Setup mock logger for "Controls"
        mock_controls_logger = unittest.mock.MagicMock()

        def get_logger_side_effect(name):
            if name == "Controls":
                return mock_controls_logger
            return unittest.mock.MagicMock()

        mock_get_logger.side_effect = get_logger_side_effect

        servod = servo_server.Servod()
        # Mock servod_pid to be something stable for testing
        with unittest.mock.patch("os.getpid", return_value=12345):
            servod.get("servod_pid")

        # Mock get_config_files to return something stable
        with unittest.mock.patch.object(
            servod, "get_config_files", return_value={"main": ["config.xml"]}
        ):
            servod.get("config_files")

        # Verify logger.debug was called (start and success)
        self.assertTrue(mock_controls_logger.debug.called)

        # logger.debug is called with (format_string, *args)
        # We check if 'servod_pid' and 'config_files' were passed as args.
        all_debug_args = []
        for call in mock_controls_logger.debug.call_args_list:
            all_debug_args.extend(call[0])

        self.assertIn("servod_pid", all_debug_args)
        self.assertIn(12345, all_debug_args)
        self.assertIn("config_files", all_debug_args)
        # Check that the JSON response for config_files was logged
        self.assertTrue(any("config.xml" in str(arg) for arg in all_debug_args))

    def test_active_prefix_routes_to_active_dut_controller(self):
        """Test 'active.' prefix routes dynamically without rebinding main."""
        servod = servo_server.Servod()
        current_active = ["servo_micro"]

        root_dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        root_dev.template = servo_dev_templates.get_template_class_by_name("servo_v4p1")
        root_dev.is_control.side_effect = lambda ctrl: ctrl == "active_dut_controller"
        root_dev.is_connected.return_value = True
        root_dev.get_all_controls.return_value = {"active_dut_controller"}
        root_dev.get.side_effect = lambda ctrl: (
            current_active[-1] if ctrl == "active_dut_controller" else None
        )
        root_dev.set.side_effect = lambda _ctrl, val: (
            current_active.append("ccd_gsc_nt" if val == "ccd" else val) or True
        )
        root_dev._serial = "root_serial"

        sm_ptys = {
            "ec_uart_pty": "/dev/pts/1",
            "cpu_uart_pty": "/dev/pts/2",
            "gsc_uart_pty": "/dev/pts/3",
        }
        sm_dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        sm_dev.template = servo_dev_templates.get_template_class_by_name("servo_micro")
        sm_dev.is_control.side_effect = lambda ctrl: ctrl in sm_ptys
        sm_dev.is_connected.return_value = True
        sm_dev.get_prefixes.return_value = ["main", "", "servo_micro"]
        sm_dev.get_all_controls.return_value = set(sm_ptys.keys())
        sm_dev.get.side_effect = lambda ctrl: sm_ptys[ctrl]
        sm_dev._serial = "sm_serial"

        ccd_ptys = {
            "ec_uart_pty": "/dev/pts/11",
            "cpu_uart_pty": "/dev/pts/12",
            "gsc_uart_pty": "/dev/pts/13",
            "fpmcu_uart_pty": "/dev/pts/14",
        }
        ccd_dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        ccd_dev.template = servo_dev_templates.get_template_class_by_name("ccd_gsc_nt")
        ccd_dev.is_control.side_effect = lambda ctrl: ctrl in ccd_ptys
        ccd_dev.is_connected.return_value = True
        ccd_dev.get_prefixes.return_value = ["ccd_gsc_nt", "ccd_gsc"]
        ccd_dev.get_all_controls.return_value = set(ccd_ptys.keys())
        ccd_dev.get.side_effect = lambda ctrl: ccd_ptys[ctrl]
        ccd_dev._serial = "ccd_serial"

        servod._devices = {
            "root": root_dev,
            "main": sm_dev,
            "": sm_dev,
            "servo_micro": sm_dev,
            "ccd_gsc": ccd_dev,
            "ccd_gsc_nt": ccd_dev,
        }
        servod.update_known_ctrls()

        # update_known_ctrls must NOT duplicate 'active.*' entries across controls.
        self.assertFalse(any(c.startswith("active.") for c in servod._controls))

        # Initially servo_micro is active.
        self.assertEqual(servod.get("ec_uart_pty"), "/dev/pts/1")
        self.assertEqual(servod.get("active.ec_uart_pty"), "/dev/pts/1")
        self.assertEqual(servod.get("active.cpu_uart_pty"), "/dev/pts/2")
        self.assertEqual(servod.get("active.gsc_uart_pty"), "/dev/pts/3")
        self.assertTrue(servod.has_control("active.ec_uart_pty"))
        self.assertFalse(servod.has_control("active.fpmcu_uart_pty"))

        # Switch active_dut_controller to CCD: active.* follows CCD, while
        # unprefixed and main.* controls remain statically bound to servo_micro.
        servod.set("active_dut_controller", "ccd")
        self.assertEqual(servod.get_main_device(), sm_dev)
        self.assertEqual(servod.get("ec_uart_pty"), "/dev/pts/1")
        self.assertEqual(servod.get("main.ec_uart_pty"), "/dev/pts/1")
        self.assertEqual(servod.get("active.ec_uart_pty"), "/dev/pts/11")
        self.assertEqual(servod.get("active.cpu_uart_pty"), "/dev/pts/12")
        self.assertEqual(servod.get("active.gsc_uart_pty"), "/dev/pts/13")
        self.assertEqual(servod.get("active.fpmcu_uart_pty"), "/dev/pts/14")
        self.assertTrue(servod.has_control("active.fpmcu_uart_pty"))

        # Switch back to servo_micro.
        servod.set("active_dut_controller", "servo_micro")
        self.assertEqual(servod.get("active.ec_uart_pty"), "/dev/pts/1")
        self.assertEqual(servod.get("ec_uart_pty"), "/dev/pts/1")
        with self.assertRaises(servo_server.ServodError) as ctx:
            servod.get("active.fpmcu_uart_pty")
        self.assertIn("ccd_gsc.fpmcu_uart_pty", str(ctx.exception))

        # When active_dut_controller is 'neither', warn and fall back to main.
        servod._logger.warning = unittest.mock.MagicMock()
        servod.set("active_dut_controller", "neither")
        self.assertEqual(servod.get("active.ec_uart_pty"), "/dev/pts/1")
        servod._logger.warning.assert_called_once_with(
            "active_dut_controller is %r; falling back to main device.",
            "neither",
        )

    def test_active_prefix_falls_back_to_main_on_standalone_setup(self):
        """Test 'active.' resolves to main when active_dut_controller is absent."""
        servod = servo_server.Servod()
        c2d2_dev = unittest.mock.MagicMock(spec=servo_dev.ServoDevice)
        c2d2_dev.template = servo_dev_templates.get_template_class_by_name("c2d2")
        c2d2_dev.is_control.side_effect = lambda ctrl: ctrl == "ec_uart_pty"
        c2d2_dev.is_connected.return_value = True
        c2d2_dev.get.return_value = "/dev/pts/4"

        servod._devices = {
            "main": c2d2_dev,
            "": c2d2_dev,
            "c2d2": c2d2_dev,
        }
        self.assertEqual(servod.get("active.ec_uart_pty"), "/dev/pts/4")
        self.assertTrue(servod.has_control("active.ec_uart_pty"))
        self.assertFalse(servod.has_control("active.nonexistent"))

    def test_given_ccd_before_c2d2_when_hwinit_then_skips_keepalive(self):
        servod = servo_server.Servod()
        root_hub_device = _make_mock_servo_device(
            "servo_v4p1",
            [("dut_eth_pwr_en", "on"), ("ccd_keepalive_en", "off")],
        )
        c2d2_device = _make_mock_servo_device(
            "c2d2",
            [
                ("ec_uart_en", "on"),
                ("gsc_ec3po_interp_connect", "on"),
                ("ccd_keepalive_en", "off"),
            ],
            root_hub_device=root_hub_device,
        )
        ccd_device = _make_mock_servo_device(
            "ccd_gsc",
            [("gsc_ec3po_interp_connect", "on"), ("ccd_keepalive_en", "on")],
            root_hub_device=root_hub_device,
        )
        root_hub_device.get_child_devices.return_value = [
            c2d2_device,
            ccd_device,
        ]
        self.enterContext(
            unittest.mock.patch.object(
                servod,
                "get_devices",
                autospec=True,
                return_value=[ccd_device, c2d2_device, root_hub_device],
            )
        )

        servod.hwinit(verbose=True)

        ccd_device.hwinit.assert_called_once_with(
            verbose=True, skip_controls=set(), step_init=False
        )
        c2d2_device.hwinit.assert_called_once_with(
            verbose=True,
            skip_controls={"ccd_keepalive_en"},
            step_init=False,
        )
        root_hub_device.hwinit.assert_called_once_with(
            verbose=True,
            skip_controls={
                "ec_uart_en",
                "gsc_ec3po_interp_connect",
                "ccd_keepalive_en",
            },
            step_init=False,
        )

    def test_given_c2d2_before_ccd_when_hwinit_then_skips_keepalive(self):
        servod = servo_server.Servod()
        root_hub_device = _make_mock_servo_device(
            "servo_v4p1",
            [("dut_eth_pwr_en", "on"), ("ccd_keepalive_en", "off")],
        )
        c2d2_device = _make_mock_servo_device(
            "c2d2",
            [("ec_uart_en", "on"), ("ccd_keepalive_en", "off")],
            root_hub_device=root_hub_device,
        )
        ccd_device = _make_mock_servo_device(
            "ccd_gsc",
            [("ccd_keepalive_en", "on")],
            root_hub_device=root_hub_device,
        )
        root_hub_device.get_child_devices.return_value = [
            c2d2_device,
            ccd_device,
        ]
        self.enterContext(
            unittest.mock.patch.object(
                servod,
                "get_devices",
                autospec=True,
                return_value=[root_hub_device, c2d2_device, ccd_device],
            )
        )

        servod.hwinit(verbose=True)

        ccd_device.hwinit.assert_called_once_with(
            verbose=True, skip_controls=set(), step_init=False
        )
        c2d2_device.hwinit.assert_called_once_with(
            verbose=True,
            skip_controls={"ccd_keepalive_en"},
            step_init=False,
        )
        root_hub_device.hwinit.assert_called_once_with(
            verbose=True,
            skip_controls={"ec_uart_en", "ccd_keepalive_en"},
            step_init=False,
        )

    def test_given_dual_v4p1_and_ccd_when_hwinit_then_hubs_defer_dut(self):
        ccd_controls = [
            ("fw_wp_state", "force_off"),
            ("ccd_keepalive_en", "on"),
        ]
        hub_controls = [
            ("dut_eth_pwr_en", "on"),
            ("sbu_uart_sel", "ccd"),
            ("fw_wp_state", "force_off"),
            ("ccd_keepalive_en", "off"),
        ]
        servod = servo_server.Servod()
        root_hub_device = _make_mock_servo_device("servo_v4p1", hub_controls)
        secondary_hub_device = _make_mock_servo_device(
            "servo_v4p1", hub_controls, root_hub_device=root_hub_device
        )
        ccd_device = _make_mock_servo_device(
            "ccd_gsc_nt", ccd_controls, root_hub_device=root_hub_device
        )
        root_hub_device.get_child_devices.return_value = [
            ccd_device,
            secondary_hub_device,
        ]
        self.enterContext(
            unittest.mock.patch.object(
                servod,
                "get_devices",
                autospec=True,
                return_value=[ccd_device, secondary_hub_device, root_hub_device],
            )
        )

        servod.hwinit(verbose=True)

        ccd_device.hwinit.assert_called_once_with(
            verbose=True, skip_controls=set(), step_init=False
        )
        # Both hub servos skip DUT-controller controls without skipping their
        # own hub controls (dut_eth_pwr_en, sbu_uart_sel).
        expected_hub_skips = {"fw_wp_state", "ccd_keepalive_en"}
        root_hub_device.hwinit.assert_called_once_with(
            verbose=True, skip_controls=expected_hub_skips, step_init=False
        )
        secondary_hub_device.hwinit.assert_called_once_with(
            verbose=True, skip_controls=expected_hub_skips, step_init=False
        )

    def test_given_c2d2_only_when_hwinit_then_keeps_ccd_keepalive(self):
        c2d2_controls = [
            ("ec_uart_en", "on"),
            ("ccd_keepalive_en", "off"),
        ]
        servod = servo_server.Servod()
        root_hub_device = _make_mock_servo_device(
            "servo_v4p1", [("dut_eth_pwr_en", "on")]
        )
        c2d2_device = _make_mock_servo_device(
            "c2d2", c2d2_controls, root_hub_device=root_hub_device
        )
        root_hub_device.get_child_devices.return_value = [c2d2_device]
        self.enterContext(
            unittest.mock.patch.object(
                servod,
                "get_devices",
                autospec=True,
                return_value=[c2d2_device, root_hub_device],
            )
        )

        servod.hwinit(verbose=True)

        c2d2_device.hwinit.assert_called_once_with(
            verbose=True, skip_controls=set(), step_init=False
        )
        root_hub_device.hwinit.assert_called_once_with(
            verbose=True,
            skip_controls={"ec_uart_en", "ccd_keepalive_en"},
            step_init=False,
        )

    def test_given_direct_c2d2_ccd_when_hwinit_then_skips_keepalive(self):
        servod = servo_server.Servod()
        c2d2_device = _make_mock_servo_device(
            "c2d2", [("ec_uart_en", "on"), ("ccd_keepalive_en", "off")]
        )
        ccd_device = _make_mock_servo_device("ccd_cr50", [("ccd_keepalive_en", "on")])
        self.enterContext(
            unittest.mock.patch.object(
                servod,
                "get_devices",
                autospec=True,
                return_value=[ccd_device, c2d2_device],
            )
        )

        servod.hwinit(verbose=True)

        ccd_device.hwinit.assert_called_once_with(
            verbose=True, skip_controls=set(), step_init=False
        )
        c2d2_device.hwinit.assert_called_once_with(
            verbose=True, skip_controls={"ccd_keepalive_en"}, step_init=False
        )


if __name__ == "__main__":
    unittest.main()
