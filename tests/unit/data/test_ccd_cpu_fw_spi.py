# Copyright 2026 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

"""Tests for ccd_cpu_fw_spi GSC keepalive enablement across overlays."""

from collections.abc import Sequence
from pathlib import Path
import xml.etree.ElementTree as ET

import comparators
import pytest

from servo.common.config import system_config


_CCD_CPU_FW_SPI_CONTROL = "ccd_cpu_fw_spi"
_GSC_CCD_KEEPALIVE_CONTROL = "gsc_ccd_keepalive_en"
_GSC_CCD_KEEPALIVE_ON_STEP = "gsc_ccd_keepalive_en:on"
_GSC_CONSOLE_DISCONNECT_STEP = "gsc_ec3po_interp_connect:off"
_SERVO_DATA_DIR = Path(__file__).resolve().parents[3] / "servo" / "data"


def _extract_ccd_cpu_fw_spi_enable_steps(
    xml_path: Path,
) -> Sequence[str] | None:
    """Extracts the enable macro steps for ccd_cpu_fw_spi from an XML file.

    Args:
        xml_path: Path to a servod XML overlay file.

    Returns:
        Sequence of control:value steps in macro_map["1"], or None if the file
        does not define a ccd_cpu_fw_spi control.
    """
    root = ET.parse(xml_path).getroot()
    for control in root.findall("./control"):
        name_element = control.find("name")
        if name_element is None or name_element.text != _CCD_CPU_FW_SPI_CONTROL:
            continue
        for macro_map in control.findall(".//item[@key='macro_map']"):
            enable_item = macro_map.find("./item[@key='1']")
            if enable_item is not None:
                return tuple(
                    step.text.strip()
                    for step in enable_item.findall("./item")
                    if step.text
                )
    return None


def _load_ccd_config(
    base_xml: str,
    overlay_xml: str | None,
) -> system_config.SystemConfig:
    """Builds a SystemConfig from a base CCD XML and optional board overlay.

    Args:
        base_xml: Base CCD XML filename (for example, 'ccd_ti50.xml').
        overlay_xml: Optional board overlay XML filename.

    Returns:
        Loaded SystemConfig instance.
    """
    servo_config = system_config.SystemConfig()
    servo_config.add_cfg_file(None, base_xml)
    if overlay_xml is not None:
        servo_config.add_cfg_file(None, overlay_xml)
    return servo_config


class TestCcdCpuFwSpiOverlays:
    """Verifies ccd_cpu_fw_spi macros enable GSC CCD keepalive."""

    def test_given_all_xmls_when_defining_ccd_spi_then_enables_gsc_keepalive(
        self,
    ) -> None:
        checked_overlays: list[str] = []
        for xml_path in sorted(_SERVO_DATA_DIR.glob("*.xml")):
            enable_steps = _extract_ccd_cpu_fw_spi_enable_steps(xml_path)
            if enable_steps is None:
                continue
            checked_overlays.append(xml_path.name)
            assert _GSC_CCD_KEEPALIVE_ON_STEP in enable_steps, (
                f"{xml_path.name} ccd_cpu_fw_spi must enable "
                f"{_GSC_CCD_KEEPALIVE_ON_STEP}"
            )
            if _GSC_CONSOLE_DISCONNECT_STEP in enable_steps:
                keepalive_index = enable_steps.index(_GSC_CCD_KEEPALIVE_ON_STEP)
                disconnect_index = enable_steps.index(_GSC_CONSOLE_DISCONNECT_STEP)
                assert keepalive_index < disconnect_index, (
                    f"{xml_path.name} must set {_GSC_CCD_KEEPALIVE_ON_STEP} "
                    f"before {_GSC_CONSOLE_DISCONNECT_STEP}"
                )

        assert checked_overlays

    @pytest.mark.parametrize(
        ("base_xml", "overlay_xml"),
        [
            ("ccd_cr50.xml", None),
            ("ccd_ti50.xml", None),
            ("ccd_ti50.xml", "servo_nissa_overlay.xml"),
            ("ccd_ti50.xml", "servo_nissa_kaladin_overlay.xml"),
            ("ccd_cr50.xml", "servo_dedede_overlay.xml"),
            ("ccd_ti50.xml", "servo_fatcat_overlay.xml"),
            ("ccd_ti50.xml", "servo_ocelot_overlay.xml"),
        ],
    )
    def test_given_ccd_overlay_when_loaded_then_gsc_keepalive_ready(
        self,
        base_xml: str,
        overlay_xml: str | None,
    ) -> None:
        servo_config = _load_ccd_config(base_xml, overlay_xml)

        assert comparators.is_control(servo_config, _GSC_CCD_KEEPALIVE_CONTROL)
        assert comparators.ctrl_drv(servo_config, _GSC_CCD_KEEPALIVE_CONTROL, "cr50")
        assert comparators.ctrl_subtype(
            servo_config, _GSC_CCD_KEEPALIVE_CONTROL, "ccd_keepalive_en"
        )
        assert comparators.ctrl_init(servo_config, _GSC_CCD_KEEPALIVE_CONTROL, None)

        _, set_params = servo_config.lookup_control_params(_CCD_CPU_FW_SPI_CONTROL)
        enable_steps = set_params["CONTENT"]["macro_map"]["1"]
        assert _GSC_CCD_KEEPALIVE_ON_STEP in enable_steps
