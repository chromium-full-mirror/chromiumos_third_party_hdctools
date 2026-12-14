# Copyright 2026 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

"""Tests for the ec_has_pd_stack servod control."""

import os
import unittest
import xml.etree.ElementTree as ET


DATA_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "servo", "data")
)


def _find_control_params(root, name):
    """Return all <params> elements for controls matching name."""
    params = []
    for ctrl in root.findall(".//control"):
        name_el = ctrl.find("name")
        if name_el is not None and name_el.text == name:
            params.extend(ctrl.findall("params"))
    return params


class TestEcHasPdStack(unittest.TestCase):
    """Verify ec_has_pd_stack defaults and port_count=0 overrides."""

    def test_ec_common_default(self):
        """ec_common.xml defaults ec_has_pd_stack to read-only yes."""
        root = ET.parse(os.path.join(DATA_DIR, "ec_common.xml")).getroot()
        params = _find_control_params(root, "ec_has_pd_stack")
        self.assertEqual(len(params), 1)
        self.assertEqual(params[0].get("cmd"), "get")
        self.assertEqual(params[0].get("drv"), "echo")
        self.assertEqual(params[0].get("interface"), "servo")
        self.assertEqual(params[0].get("value"), "yes")

    def test_port_count_zero_overlays_set_no(self):
        """Every overlay with dut_pd_data_role port_count=0 sets ec_has_pd_stack=no."""
        checked = []
        for fname in sorted(os.listdir(DATA_DIR)):
            if not fname.endswith(".xml"):
                continue
            root = ET.parse(os.path.join(DATA_DIR, fname)).getroot()
            pd_params = _find_control_params(root, "dut_pd_data_role")
            if not any(p.get("port_count") == "0" for p in pd_params):
                continue

            checked.append(fname)
            stack_params = _find_control_params(root, "ec_has_pd_stack")
            self.assertTrue(
                any(
                    p.get("cmd") == "get" and p.get("value") == "no"
                    for p in stack_params
                ),
                f"{fname} has port_count=0 without read-only ec_has_pd_stack=no",
            )

        self.assertIn("servo_bluey_overlay.xml", checked)
        self.assertIn("servo_calypso_overlay.xml", checked)


if __name__ == "__main__":
    unittest.main()
