# Copyright 2026 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

"""Tests for fizz-family EC SPI cold_reset hold overlay controls."""

from collections.abc import Callable

import comparators
import pytest

from servo.common.config import system_config


_HOLD_COLD_RESET_CONTROL = "ec_spi_hold_cold_reset"
_VREF_CONTROL = "ec_spi_vref"
_ConfigFactory = Callable[
    [str | None, str | None],
    system_config.SystemConfig,
]


class TestServoFizzOverlay:
    """Verifies fizz-family overlays declare cold_reset hold at 3.3V default."""

    @pytest.mark.parametrize(
        "overlay",
        [
            "servo_fizz_overlay.xml",
            "servo_kalista_overlay.xml",
            "servo_endeavour_overlay.xml",
            "servo_excelsior_overlay.xml",
        ],
    )
    def test_given_fizz_family_when_loaded_then_holds_cold_reset(
        self,
        overlay: str,
        sys_config_gen: _ConfigFactory,
    ) -> None:
        servo_config = sys_config_gen(overlay, "servo_micro")
        has_no_vref_override = not comparators.is_control(
            servo_config, _VREF_CONTROL
        ) or comparators.ctrl_param_get(
            servo_config,
            _VREF_CONTROL,
            "value",
            "",
        )
        assert has_no_vref_override
        assert comparators.is_control(servo_config, _HOLD_COLD_RESET_CONTROL)
        assert comparators.ctrl_drv_get(
            servo_config,
            _HOLD_COLD_RESET_CONTROL,
            "echo",
        )
        assert comparators.ctrl_drv_set(
            servo_config,
            _HOLD_COLD_RESET_CONTROL,
            "undefined",
        )
        assert comparators.ctrl_interface_get(
            servo_config,
            _HOLD_COLD_RESET_CONTROL,
            "servo",
        )
        assert comparators.ctrl_param_get(
            servo_config,
            _HOLD_COLD_RESET_CONTROL,
            "value",
            "yes",
        )
        assert comparators.ctrl_param_get(
            servo_config,
            _HOLD_COLD_RESET_CONTROL,
            "clobber_ok",
            "full",
        )
