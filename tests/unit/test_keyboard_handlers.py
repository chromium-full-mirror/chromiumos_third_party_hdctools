# Copyright 2026 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

import ast
import logging
import re
from unittest import mock

import pytest

from servo.common.utils import keyboard_handlers


def test_noop_handler():
    handler = keyboard_handlers.NoopHandler(("localhost", 9999))
    handler.open()
    handler.close()


@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_base_handler_send_key(unused_mock_channel, mock_service_class):
    mock_service = mock.Mock()
    mock_service_class.return_value = mock_service
    handler = keyboard_handlers._BaseHandler(("localhost", 9999))

    with mock.patch("servo.common.utils.json_utils.wrap_value"):
        handler._servod_set("test_ctrl", "val")
        mock_service.SetServo.assert_called()


@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_matrix_handler_press_key(unused_mock_channel, mock_service_class):
    mock_service = mock.Mock()
    mock_service_class.return_value = mock_service
    handler = keyboard_handlers.MatrixKeyboardHandler(("localhost", 9999))

    with mock.patch("servo.common.utils.json_utils.wrap_value"):
        handler.power_key()
        handler.ctrl_d()


@mock.patch("servo.common.utils.keyboard_handlers.time.sleep")
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_chrome_ec_handler(unused_mock_channel, mock_service_class, _mock_sleep):
    mock_service = mock.Mock()
    mock_service_class.return_value = mock_service

    # Mock GetBaseBoard response
    mock_service.GetBaseBoard.return_value.response = "test_board"

    handler = keyboard_handlers.ChromeECHandler(("localhost", 9999))

    with mock.patch("servo.common.utils.json_utils.wrap_value"):
        # Test basic flow
        handler.power_key()
        handler.power_long_press()
        handler.power_short_press()
        handler.power_normal_press()

        # Test basic keys
        handler.ctrl_d()
        handler.ctrl_f()
        handler.ctrl_r()
        handler.ctrl_u()
        handler.ctrl_s()
        handler.ctrl_enter()
        handler.enter_key()
        handler.refresh_key()
        handler.ctrl_refresh_key()
        handler.sysrq_x()
        handler.sysrq_r()
        handler.alt_f5()
        handler.alt_f6()
        handler.arrow_down()
        handler.arrow_up()
        handler.ctrl_key()

        # Test set logic with arbitrary
        handler.arb_key_config("a")
        handler.arb_keys_config('["a", "b"]')
        handler.arb_key()

        with pytest.raises(keyboard_handlers.InvalidJsonConfigError):
            handler.arb_keys_config('{"a": "b"}')


@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_base_handler_not_implemented(unused_mock_channel, mock_service_class):
    mock_service = mock.Mock()
    mock_service_class.return_value = mock_service
    handler = keyboard_handlers._BaseHandler(("localhost", 9999))

    # Base handler methods should raise NotImplementedError
    methods = [
        "ctrl_d",
        "ctrl_f",
        "ctrl_r",
        "ctrl_u",
        "ctrl_s",
        "ctrl_enter",
        "ctrl_key",
        "alt_f5",
        "alt_f6",
        "arrow_up",
        "arrow_down",
        "enter_key",
        "refresh_key",
        "ctrl_refresh_key",
        "imaginary_key",
        "sysrq_x",
        "sysrq_r",
        "arb_key",
    ]
    for method_name in methods:
        method = getattr(handler, method_name)
        try:
            method()
        except NotImplementedError:
            pass
        else:
            pytest.fail(f"Method {method_name} did not raise NotImplementedError")

    # Test power_key fallback path
    def mock_get_servo(control_name=None, **_kwargs):
        if control_name == "pwr_button":
            raise keyboard_handlers.HwDriverError("test")
        mock_response = mock.Mock()
        mock_response.response = "not_ccd"
        return mock_response

    mock_service.GetServo.side_effect = mock_get_servo
    handler.power_key()
    handler.power_key_hold(1.0)


@mock.patch("servo.common.utils.keyboard_handlers.time.sleep")
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_usb_handler_edge_cases(unused_mock_channel, mock_service_class, _mock_sleep):
    mock_service = mock.Mock()
    mock_service_class.return_value = mock_service

    with mock.patch("serial.Serial") as mock_serial, mock.patch(
        "os.open", create=True
    ), mock.patch("os.fdopen", create=True), mock.patch(
        "termios.tcgetattr", return_value=[[], [], [], [], [], [], []], create=True
    ), mock.patch(
        "termios.tcsetattr", create=True
    ), mock.patch(
        "servo.common.utils.json_utils.wrap_value"
    ):

        handler = keyboard_handlers.USBkm232Handler(("localhost", 9999), "/dev/ttyUSB0")

        # Test repeated open/close
        handler.open()
        handler.open()
        handler.close()
        handler.close()

        # Test error paths
        handler.open()

        # Test atmega check failure
        mock_serial.return_value.read.return_value = b"\x00"  # wrong response
        handler._test_atmega()  # logs error but doesn't raise

        # Test rsp timeout
        mock_serial.return_value.read.return_value = b""
        with pytest.raises(Exception, match="Failed to get correct response"):
            handler._rsp(b"a")

        handler.close()


# Parameterize to hit all the custom KEY_MATRIX definitions
@pytest.mark.parametrize(
    "handler_class",
    [
        keyboard_handlers.ChromeECFrostflowHandler,
        keyboard_handlers.ChromeECOsirisHandler,
        keyboard_handlers.ChromeECBansheeHandler,
        keyboard_handlers.ChromeECPujjoloHandler,
        keyboard_handlers.ChromeECDelbinHandler,
        keyboard_handlers.ChromeECChinchouHandler,
        keyboard_handlers.ChromeECGreenbayupocHandler,
        keyboard_handlers.ChromeMatrix30Handler,
    ],
)
@mock.patch("servo.common.utils.keyboard_handlers.time.sleep")
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_chrome_ec_specific_handlers(
    unused_mock_channel, mock_service_class, _mock_sleep, handler_class
):
    mock_service = mock.Mock()
    mock_service_class.return_value = mock_service

    # Fix TypeError on GetBaseBoard().response
    mock_service.GetBaseBoard.return_value.response = "test_board"
    # For DelbinHandler which calls `_servod_get("ec_uart_cmd")` during `__init__`
    mock_service.GetServo.return_value.response = "65543"

    handler = handler_class(("localhost", 9999))

    with mock.patch("servo.common.utils.json_utils.wrap_value"):
        # Test basic methods to evaluate the matrix logic
        handler.ctrl_d()
        handler.ctrl_f()
        handler.ctrl_r()
        handler.ctrl_u()
        handler.ctrl_s()
        handler.ctrl_enter()
        handler.enter_key()
        handler.refresh_key()
        handler.ctrl_refresh_key()
        handler.sysrq_x()
        handler.sysrq_r()
        handler.alt_f5()
        handler.alt_f6()
        handler.arrow_down()
        handler.arrow_up()
        handler.ctrl_key()


@mock.patch("servo.common.utils.keyboard_handlers.time.sleep")
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_usb_handler(unused_mock_channel, mock_service_class, _mock_sleep):
    mock_service = mock.Mock()
    mock_service_class.return_value = mock_service

    with mock.patch("serial.Serial") as mock_serial, mock.patch(
        "os.open", create=True
    ), mock.patch("os.fdopen", create=True), mock.patch(
        "termios.tcgetattr", return_value=[[], [], [], [], [], [], []], create=True
    ), mock.patch(
        "termios.tcsetattr", create=True
    ), mock.patch(
        "servo.common.utils.json_utils.wrap_value"
    ):

        mock_serial.return_value.read.return_value = b"\xff"

        handler = keyboard_handlers.USBkm232Handler(("localhost", 9999), "/dev/ttyUSB0")
        handler.open()
        handler.power_key()
        handler.ctrl_d()
        handler.ctrl_f()
        handler.ctrl_r()
        handler.ctrl_u()
        handler.ctrl_s()
        handler.sysrq_x()
        handler.sysrq_r()
        handler.arrow_down()
        handler.arrow_up()
        handler.crtl_enter()
        handler.enter_key()
        handler.refresh_key()
        handler.ctrl_refresh_key()
        handler.alt_f5()
        handler.alt_f6()
        handler.space_key()
        handler.tab()
        handler.ctrl_key()
        handler.writestr("test")

        handler._arb_keys = ["a"]
        handler.arb_key()

        handler.close()


@mock.patch("servo.common.utils.keyboard_handlers.time.sleep")
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_servo_usb_handler(unused_mock_channel, mock_service_class, _mock_sleep):
    mock_service = mock.Mock()
    mock_service_class.return_value = mock_service

    with mock.patch("serial.Serial") as mock_serial, mock.patch(
        "os.open", create=True
    ), mock.patch("os.fdopen", create=True), mock.patch(
        "termios.tcgetattr", return_value=[[], [], [], [], [], [], []], create=True
    ), mock.patch(
        "termios.tcsetattr", create=True
    ), mock.patch(
        "servo.common.utils.json_utils.wrap_value"
    ):

        mock_serial.return_value.read.return_value = b"\xff"
        mock_service.GetServo.return_value.response = "/dev/ttyUSB0"

        handler = keyboard_handlers.ServoUSBkm232Handler(
            ("localhost", 9999), legacy=True
        )
        handler.open()
        handler.power_key()
        handler.ctrl_d()
        handler.sysrq_x()
        handler.arrow_down()
        handler.arrow_up()
        handler.close()


def _make_chrome_ec_handler(mock_service_class, base_board=""):
    mock_service = mock.Mock()
    mock_service.GetBaseBoard.return_value.response = base_board
    mock_service_class.return_value = mock_service
    return keyboard_handlers.ChromeECHandler(("localhost", 9999))


def _expected_regexp(command):
    return repr(
        [
            re.escape(command),
            keyboard_handlers.ChromeECHandler._EC_UART_PROMPT_REGEXP,
        ]
    )


def test_chrome_ec_prompt_regexp():
    regex_list = ast.literal_eval(_expected_regexp("kbpress 0 2 1"))
    assert isinstance(regex_list, list)
    assert len(regex_list) == 2

    cmd_pattern = re.compile(regex_list[0])
    assert cmd_pattern.search("> kbpress 0 2 1\r\n")
    assert not cmd_pattern.search("\r\n> ")

    pattern = re.compile(regex_list[1])

    # Legacy EC, interleaved log before prompt, Zephyr EC, older Zephyr EC,
    # and tokenized Zephyr EC (where ec3po strips "~").
    for sample in (
        "> ",
        "\r\n> ",
        "[> 249.533169 HC 0x08]\r\n",
        "ec:~> ",
        "ec:> ",
        "ec:~$ ",
        "ec:$ ",
        "uart:~$ ",
        "uart:$ ",
        "uart:~> ",
    ):
        assert pattern.search(sample), f"expected prompt match for {sample!r}"

    # Power-state transition arrows, Zephyr log severity tags, and comparison
    # operators must not match as a shell prompt.
    for sample in (
        "[0.252902 power state 5 = G3->S5]\r\n",
        "(S3->S0)\r\n",
        "[00:00:01.234,000] <inf> kb: init\r\n",
        "[00:10:01.100,000] <dbg> ap_pwrseq: Power state: S0 --> S0S0ix\r\n",
        "[00:00:02.000,000] <wrn> usb: retry\r\n",
        "[00:00:03.000,000] <err> ec: timeout\r\n",
        "a => b",
        "a >= b",
        "a >> b",
        ">> ",
        "a > b",
    ):
        assert not pattern.search(sample), f"unexpected prompt match for {sample!r}"


@pytest.mark.parametrize("base_board", ["", "test_board"])
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_chrome_ec_handler_send_command_verifies_prompt(
    unused_mock_channel, mock_service_class, base_board
):
    handler = _make_chrome_ec_handler(mock_service_class, base_board=base_board)
    prefix = f"{base_board}_" if base_board else ""
    regexp_ctrl = f"{prefix}ec_uart_regexp"
    cmd_ctrl = f"{prefix}ec_uart_cmd"
    multicmd_ctrl = f"{prefix}ec_uart_multicmd"
    events = []

    with mock.patch.object(
        handler,
        "_servod_set",
        side_effect=lambda ctrl, val: events.append(("set", ctrl, val)),
    ), mock.patch(
        "servo.common.utils.keyboard_handlers.time.sleep",
        side_effect=lambda secs: events.append(("sleep", secs)),
    ):
        handler.ctrl_d(0.1)

    assert events == [
        ("set", multicmd_ctrl, "chan save;chan 1"),
        ("set", regexp_ctrl, _expected_regexp("kbpress 0 2 1")),
        ("set", cmd_ctrl, "kbpress 0 2 1"),
        ("set", regexp_ctrl, "None"),
        ("set", regexp_ctrl, _expected_regexp("kbpress 2 4 1")),
        ("set", cmd_ctrl, "kbpress 2 4 1"),
        ("set", regexp_ctrl, "None"),
        ("set", multicmd_ctrl, "chan restore"),
        ("sleep", 0.1),
        ("set", multicmd_ctrl, "chan save;chan 1"),
        ("set", regexp_ctrl, _expected_regexp("kbpress 0 2 0")),
        ("set", cmd_ctrl, "kbpress 0 2 0"),
        ("set", regexp_ctrl, "None"),
        ("set", regexp_ctrl, _expected_regexp("kbpress 2 4 0")),
        ("set", cmd_ctrl, "kbpress 2 4 0"),
        ("set", regexp_ctrl, "None"),
        ("set", multicmd_ctrl, "chan restore"),
    ]


@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_chrome_ec_handler_send_command_reset_error_does_not_mask(
    unused_mock_channel, mock_service_class, caplog
):
    handler = _make_chrome_ec_handler(mock_service_class)
    calls = []

    def fake_servod_set(control, value):
        calls.append((control, value))
        if control == "ec_uart_cmd":
            raise keyboard_handlers.HwDriverError("cmd failed")
        if control == "ec_uart_regexp" and value == "None":
            raise keyboard_handlers.HwDriverError("reset failed")

    with caplog.at_level(logging.WARNING), mock.patch.object(
        handler, "_servod_set", side_effect=fake_servod_set
    ):
        with pytest.raises(keyboard_handlers.HwDriverError, match="cmd failed"):
            handler._send_command("kbpress 0 2 1")

    assert calls == [
        ("ec_uart_regexp", _expected_regexp("kbpress 0 2 1")),
        ("ec_uart_cmd", "kbpress 0 2 1"),
        ("ec_uart_regexp", "None"),
    ]
    assert "Failed to reset ec_uart_regexp to None" in caplog.text


@pytest.mark.parametrize(
    ("failing_cmd", "err_msg", "expected_cmds"),
    [
        (
            "kbpress 0 2 1",
            "prompt lost after press",
            ["kbpress 0 2 1", "kbpress 0 2 0"],
        ),
        (
            "kbpress 2 4 1",
            "CCD USB disconnected",
            ["kbpress 0 2 1", "kbpress 2 4 1", "kbpress 0 2 0", "kbpress 2 4 0"],
        ),
    ],
)
@mock.patch("servo.common.utils.keyboard_handlers.time.sleep")
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_chrome_ec_handler_press_failure_clears_keys(
    unused_mock_channel,
    mock_service_class,
    _mock_sleep,
    failing_cmd,
    err_msg,
    expected_cmds,
):
    handler = _make_chrome_ec_handler(mock_service_class)
    calls = []

    def fake_servod_set(control, value):
        calls.append((control, value))
        if control == "ec_uart_cmd" and value == failing_cmd:
            raise keyboard_handlers.HwDriverError(err_msg)

    with mock.patch.object(handler, "_servod_set", side_effect=fake_servod_set):
        with pytest.raises(keyboard_handlers.HwDriverError, match=err_msg):
            handler.ctrl_d(0.1)

    sent_cmds = [val for ctrl, val in calls if ctrl == "ec_uart_cmd"]
    assert sent_cmds == expected_cmds
    multicmds = [val for ctrl, val in calls if ctrl == "ec_uart_multicmd"]
    assert multicmds == ["chan save;chan 1", "chan 1", "chan restore"]
    last_cmd = expected_cmds[-1]
    assert calls[-4:] == [
        ("ec_uart_regexp", _expected_regexp(last_cmd)),
        ("ec_uart_cmd", last_cmd),
        ("ec_uart_regexp", "None"),
        ("ec_uart_multicmd", "chan restore"),
    ]
    # Verify ec_uart_regexp was also restored to "None" right after the failing cmd.
    fail_idx = calls.index(("ec_uart_cmd", failing_cmd))
    assert calls[fail_idx + 1] == ("ec_uart_regexp", "None")


@mock.patch("servo.common.utils.keyboard_handlers.time.sleep")
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_chrome_ec_handler_limit_channel_failure_skips_clear_and_restore(
    unused_mock_channel, mock_service_class, mock_sleep
):
    handler = _make_chrome_ec_handler(mock_service_class)
    calls = []

    def fake_servod_set(control, value):
        calls.append((control, value))
        raise keyboard_handlers.HwDriverError("CCD disconnected before send")

    with mock.patch.object(handler, "_servod_set", side_effect=fake_servod_set):
        with pytest.raises(
            keyboard_handlers.HwDriverError, match="CCD disconnected before send"
        ):
            handler.ctrl_d(0.1)

    assert calls == [("ec_uart_multicmd", "chan save;chan 1")]
    mock_sleep.assert_not_called()


@mock.patch("servo.common.utils.keyboard_handlers.time.sleep")
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_chrome_ec_handler_release_limit_channel_failure_clears_keys(
    unused_mock_channel, mock_service_class, mock_sleep
):
    handler = _make_chrome_ec_handler(mock_service_class)
    limit_calls = 0
    calls = []

    def fake_servod_set(control, value):
        nonlocal limit_calls
        calls.append((control, value))
        if control == "ec_uart_multicmd" and value == "chan save;chan 1":
            limit_calls += 1
            if limit_calls in (2, 3):
                raise keyboard_handlers.HwDriverError("release chan limit failed")

    with mock.patch.object(handler, "_servod_set", side_effect=fake_servod_set):
        with pytest.raises(
            keyboard_handlers.HwDriverError, match="release chan limit failed"
        ):
            handler.ctrl_d(0.1)

    sent_cmds = [val for ctrl, val in calls if ctrl == "ec_uart_cmd"]
    assert sent_cmds == [
        "kbpress 0 2 1",
        "kbpress 2 4 1",
        "kbpress 0 2 0",
        "kbpress 2 4 0",
    ]
    multicmds = [val for ctrl, val in calls if ctrl == "ec_uart_multicmd"]
    assert multicmds == [
        "chan save;chan 1",
        "chan restore",
        "chan save;chan 1",
        "chan save;chan 1",
        "chan save;chan 1",
        "chan restore",
    ]
    assert mock_sleep.call_args_list == [
        mock.call(0.1),
        mock.call(keyboard_handlers.ChromeECHandler._CLEAR_KEYS_RETRY_DELAY_S),
    ]


@mock.patch("servo.common.utils.keyboard_handlers.time.sleep")
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_chrome_ec_handler_press_restore_failure_preserves_saved_channels(
    unused_mock_channel, mock_service_class, _mock_sleep, caplog
):
    handler = _make_chrome_ec_handler(mock_service_class)
    restore_calls = 0
    multicmds = []

    def fake_servod_set(control, value):
        nonlocal restore_calls
        if control == "ec_uart_multicmd":
            multicmds.append(value)
            if value == "chan restore":
                restore_calls += 1
                if restore_calls == 1:
                    raise keyboard_handlers.HwDriverError("transient restore error")

    with caplog.at_level(logging.WARNING), mock.patch.object(
        handler, "_servod_set", side_effect=fake_servod_set
    ):
        handler.ctrl_d(0.1)

    assert multicmds == [
        "chan save;chan 1",
        "chan restore",
        "chan 1",
        "chan restore",
    ]
    assert "Failed to restore EC console channels" in caplog.text


@mock.patch("servo.common.utils.keyboard_handlers.time.sleep")
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_chrome_ec_handler_restore_channel_error_does_not_mask(
    unused_mock_channel, mock_service_class, _mock_sleep, caplog
):
    handler = _make_chrome_ec_handler(mock_service_class)

    def fake_servod_set(control, value):
        if control == "ec_uart_cmd" and value == "kbpress 2 4 1":
            raise keyboard_handlers.HwDriverError("press failed")
        if control == "ec_uart_multicmd" and value == "chan restore":
            raise keyboard_handlers.HwDriverError("restore failed")

    with caplog.at_level(logging.WARNING), mock.patch.object(
        handler, "_servod_set", side_effect=fake_servod_set
    ):
        with pytest.raises(keyboard_handlers.HwDriverError, match="press failed"):
            handler.ctrl_d(0.1)

    assert "Failed to restore EC console channels" in caplog.text


@mock.patch("servo.common.utils.keyboard_handlers.time.sleep")
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_chrome_ec_handler_second_regexp_failure_clears_keys(
    unused_mock_channel, mock_service_class, mock_sleep
):
    handler = _make_chrome_ec_handler(mock_service_class)
    calls = []

    def fake_servod_set(control, value):
        calls.append((control, value))
        if control == "ec_uart_regexp" and value == _expected_regexp("kbpress 2 4 1"):
            raise keyboard_handlers.HwDriverError("CCD disconnected on second key")

    with mock.patch.object(handler, "_servod_set", side_effect=fake_servod_set):
        with pytest.raises(
            keyboard_handlers.HwDriverError, match="CCD disconnected on second key"
        ):
            handler.ctrl_d(0.1)

    sent_cmds = [val for ctrl, val in calls if ctrl == "ec_uart_cmd"]
    assert sent_cmds == ["kbpress 0 2 1", "kbpress 0 2 0", "kbpress 2 4 0"]
    assert calls[-4:] == [
        ("ec_uart_regexp", _expected_regexp("kbpress 2 4 0")),
        ("ec_uart_cmd", "kbpress 2 4 0"),
        ("ec_uart_regexp", "None"),
        ("ec_uart_multicmd", "chan restore"),
    ]
    mock_sleep.assert_not_called()


@mock.patch("servo.common.utils.keyboard_handlers.time.sleep")
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_chrome_ec_handler_release_failure_retries_clear_keys(
    unused_mock_channel, mock_service_class, mock_sleep
):
    handler = _make_chrome_ec_handler(mock_service_class)
    calls = []
    release_02_calls = 0
    release_24_calls = 0

    def fake_servod_set(control, value):
        nonlocal release_02_calls, release_24_calls
        calls.append((control, value))
        if control == "ec_uart_cmd":
            if value == "kbpress 0 2 0":
                release_02_calls += 1
                if release_02_calls == 1:
                    raise keyboard_handlers.HwDriverError("release timed out")
            if value == "kbpress 2 4 0":
                release_24_calls += 1
                if release_24_calls == 1:
                    raise keyboard_handlers.HwDriverError("still reconnecting")

    with mock.patch.object(handler, "_servod_set", side_effect=fake_servod_set):
        with pytest.raises(keyboard_handlers.HwDriverError, match="release timed out"):
            handler.ctrl_d(0.1)

    sent_cmds = [val for ctrl, val in calls if ctrl == "ec_uart_cmd"]
    assert sent_cmds == [
        "kbpress 0 2 1",
        "kbpress 2 4 1",
        "kbpress 0 2 0",
        "kbpress 0 2 0",
        "kbpress 2 4 0",
        "kbpress 2 4 0",
    ]
    assert calls[-2:] == [
        ("ec_uart_regexp", "None"),
        ("ec_uart_multicmd", "chan restore"),
    ]
    assert mock_sleep.call_args_list == [
        mock.call(0.1),
        mock.call(keyboard_handlers.ChromeECHandler._CLEAR_KEYS_RETRY_DELAY_S),
    ]


@mock.patch("servo.common.utils.keyboard_handlers.time.sleep")
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_chrome_ec_handler_second_release_failure_only_retries_remaining_key(
    unused_mock_channel, mock_service_class, mock_sleep
):
    handler = _make_chrome_ec_handler(mock_service_class)
    release_24_calls = 0
    sent_cmds = []

    def fake_servod_set(control, value):
        nonlocal release_24_calls
        if control == "ec_uart_cmd":
            sent_cmds.append(value)
            if value == "kbpress 2 4 0":
                release_24_calls += 1
                if release_24_calls == 1:
                    raise keyboard_handlers.HwDriverError("second release failed")

    with mock.patch.object(handler, "_servod_set", side_effect=fake_servod_set):
        with pytest.raises(
            keyboard_handlers.HwDriverError, match="second release failed"
        ):
            handler.ctrl_d(0.1)

    assert sent_cmds == [
        "kbpress 0 2 1",
        "kbpress 2 4 1",
        "kbpress 0 2 0",
        "kbpress 2 4 0",
        "kbpress 2 4 0",
    ]
    assert mock_sleep.call_args_list == [mock.call(0.1)]


@mock.patch("servo.common.utils.keyboard_handlers.time.sleep")
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_chrome_ec_handler_clear_keys_exhausted_preserves_original_error(
    unused_mock_channel, mock_service_class, mock_sleep
):
    handler = _make_chrome_ec_handler(mock_service_class)
    sent_cmds = []

    def fake_servod_set(control, value):
        if control == "ec_uart_cmd":
            sent_cmds.append(value)
            if value == "kbpress 0 2 0":
                if len(sent_cmds) == 3:
                    raise keyboard_handlers.HwDriverError("original release error")
                raise keyboard_handlers.HwDriverError("clear failed")

    with mock.patch.object(handler, "_servod_set", side_effect=fake_servod_set):
        with pytest.raises(
            keyboard_handlers.HwDriverError, match="original release error"
        ):
            handler.ctrl_d(0.1)

    assert sent_cmds == [
        "kbpress 0 2 1",
        "kbpress 2 4 1",
        "kbpress 0 2 0",
        *["kbpress 0 2 0"] * keyboard_handlers.ChromeECHandler._CLEAR_KEYS_MAX_ATTEMPTS,
    ]
    assert mock_sleep.call_args_list == [
        mock.call(0.1),
        *[
            mock.call(keyboard_handlers.ChromeECHandler._CLEAR_KEYS_RETRY_DELAY_S)
            for _ in range(
                keyboard_handlers.ChromeECHandler._CLEAR_KEYS_MAX_ATTEMPTS - 1
            )
        ],
    ]


@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_chrome_ec_handler_invalid_key_does_not_clear(
    unused_mock_channel, mock_service_class
):
    handler = _make_chrome_ec_handler(mock_service_class)
    with mock.patch.object(handler, "_servod_set") as mock_set:
        with pytest.raises(KeyError):
            handler._press_and_release_keys(["<ctrl_l>", "<nonexistent>"])
    mock_set.assert_not_called()


@mock.patch("servo.common.utils.keyboard_handlers.time.sleep")
@mock.patch("servo.common.utils.keyboard_handlers.servo_dev_grpc.ServoService")
@mock.patch("servo.common.utils.keyboard_handlers.GrpcClient.create_grpc_channel")
def test_chrome_ec_handler_empty_keys_is_noop(
    unused_mock_channel, mock_service_class, mock_sleep
):
    handler = _make_chrome_ec_handler(mock_service_class)
    with mock.patch.object(handler, "_servod_set") as mock_set:
        handler._press_and_release_keys([])
    mock_set.assert_not_called()
    mock_sleep.assert_not_called()
