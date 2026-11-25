# Copyright 2026 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

from unittest.mock import MagicMock
from unittest.mock import patch

from servo.core import watchdog


class TestDeviceWatchdog:

    def test_init(self):
        mock_servod = MagicMock()
        dev1 = MagicMock()
        dev2 = MagicMock()
        dev1.reinit_ok.return_value = True
        dev1.REINIT_ATTEMPTS = 5
        dev2.reinit_ok.return_value = False
        mock_servod.get_devices.return_value = [dev1, dev2]
        wd = watchdog.DeviceWatchdog(mock_servod, reconnect_timeout=1.0)

        assert wd.done.is_set() is False
        assert wd._rate == 0.2
        assert wd._devices == [dev1, dev2]

    def test_deactivate(self):
        mock_servod = MagicMock()
        wd = watchdog.DeviceWatchdog(mock_servod)
        wd.deactivate()
        assert wd.done.is_set() is True

    @patch("servo.core.watchdog.os.kill")
    @patch("servo.core.watchdog.os.getpid")
    def test_disconnect(self, mock_getpid, mock_kill):
        mock_servod = MagicMock()
        wd = watchdog.DeviceWatchdog(mock_servod)
        mock_getpid.return_value = 1234

        wd.disconnect("test_device")

        mock_kill.assert_called_with(1234, watchdog.signal.SIGTERM)
        assert wd.done.is_set() is True

    @patch("servo.core.watchdog.os.kill")
    @patch("servo.core.watchdog.os.getpid")
    def test_run_success(self, unused_mock_getpid, unused_mock_kill):
        mock_servod = MagicMock()
        mock_dev = MagicMock()
        mock_dev.get_id.return_value = (0x18D1, 0x501A, "12345")
        mock_servod.get_devices.return_value = [mock_dev]

        wd = watchdog.DeviceWatchdog(mock_servod)
        wd._rate = 0.01

        with patch.object(wd.done, "is_set", side_effect=[False, True]):
            wd.run()
        assert mock_dev.is_connected.called

    @patch("servo.core.watchdog.os.kill")
    @patch("servo.core.watchdog.os.getpid")
    def test_run_reconnect(self, unused_mock_getpid, mock_kill):
        mock_servod = MagicMock()
        mock_dev = MagicMock()
        mock_dev.get_id.return_value = (0x18D1, 0x501A, "12345")
        mock_dev.reinit_ok.return_value = True
        mock_dev.REINIT_ATTEMPTS = 5
        mock_dev.usb_devnum.side_effect = [1, 2, 2]
        mock_dev.is_connected.return_value = True
        mock_servod.get_devices.return_value = [mock_dev]

        wd = watchdog.DeviceWatchdog(mock_servod, reconnect_timeout=10.0)
        wd._rate = 0.01

        with patch.object(wd.done, "is_set", side_effect=[False, True]):
            mock_dev.reinitialize.side_effect = Exception("error")
            wd.run()
        mock_dev.reinitialize.assert_called_once()
        mock_dev.disconnect.assert_called_once()
        mock_kill.assert_not_called()

    def test_run_reconnect_success(self):
        mock_servod = MagicMock()
        mock_dev = MagicMock()
        mock_dev.get_id.return_value = (0x18D1, 0x501A, "12345")
        mock_dev.reinit_ok.return_value = True
        mock_dev.REINIT_ATTEMPTS = 5
        mock_dev.usb_devnum.side_effect = [1, 1, 1]
        mock_dev.is_connected.side_effect = [False, True]
        mock_servod.get_devices.return_value = [mock_dev]

        wd = watchdog.DeviceWatchdog(mock_servod, reconnect_timeout=10.0)
        wd._rate = 0.01

        with patch.object(wd.done, "is_set", side_effect=[False, False, True]):
            wd.run()
        mock_dev.disconnect.assert_called_once()
        mock_dev.reinitialize.assert_called_once()

    def test_run_reconnect_while_other_device_missing(self):
        """Reconnecting servo_v4p1 must reinit even while CCD stays missing."""
        mock_servod = MagicMock()
        events = []

        v4p1_dev = MagicMock()
        v4p1_dev.get_id.return_value = (0x18D1, 0x520D, "v4p1")
        v4p1_dev.reinit_ok.return_value = True
        v4p1_dev.REINIT_ATTEMPTS = 5
        v4p1_dev.usb_devnum.side_effect = [10, 11, 11]
        # Poll 1: v4p1 drops; Poll 2: v4p1 returns; Poll 3: v4p1 stays up.
        v4p1_dev.is_connected.side_effect = [False, True, True]
        v4p1_dev.reinitialize.side_effect = lambda: events.append("v4p1_reinit")

        ccd_dev = MagicMock()
        ccd_dev.get_id.return_value = (0x18D1, 0x5066, "ccd")
        ccd_dev.reinit_ok.return_value = True
        ccd_dev.REINIT_ATTEMPTS = 5
        ccd_dev.usb_devnum.side_effect = [20, 20]
        ccd_polls = iter([False, False, True])

        def ccd_is_connected():
            connected = next(ccd_polls)
            if not connected and "v4p1_reinit" in events:
                events.append("ccd_still_missing")
            return connected

        ccd_dev.is_connected.side_effect = ccd_is_connected
        ccd_dev.reinitialize.side_effect = lambda: events.append("ccd_reinit")

        mock_servod.get_devices.return_value = [v4p1_dev, ccd_dev]

        wd = watchdog.DeviceWatchdog(mock_servod, reconnect_timeout=10.0)
        wd._rate = 0.01

        with patch.object(wd.done, "is_set", side_effect=[False, False, False, True]):
            wd.run()
        # v4p1 must reinitialize on poll 2 while CCD is still missing, and
        # CCD must reinitialize independently when it returns on poll 3.
        assert events == ["v4p1_reinit", "ccd_still_missing", "ccd_reinit"]
        v4p1_dev.reinitialize.assert_called_once()
        ccd_dev.reinitialize.assert_called_once()
        mock_servod.reinitialize.assert_not_called()

    @patch("servo.core.watchdog.os.kill")
    @patch("servo.core.watchdog.os.getpid")
    def test_run_reinit_failure_retries_only_failed_device(
        self, unused_mock_getpid, mock_kill
    ):
        """Transient reinit failure retries on the next poll without deadlock."""
        mock_servod = MagicMock()
        v4p1_dev = MagicMock()
        v4p1_dev.get_id.return_value = (0x18D1, 0x520D, "v4p1")
        v4p1_dev.reinit_ok.return_value = True
        v4p1_dev.REINIT_ATTEMPTS = 5
        v4p1_dev.usb_devnum.side_effect = [10, 11, 11, 11]
        v4p1_dev.is_connected.return_value = True
        v4p1_dev.reinitialize.side_effect = [RuntimeError("not ready"), None]

        ccd_dev = MagicMock()
        ccd_dev.get_id.return_value = (0x18D1, 0x5066, "ccd")
        ccd_dev.reinit_ok.return_value = True
        ccd_dev.REINIT_ATTEMPTS = 5
        ccd_dev.usb_devnum.return_value = 20
        ccd_dev.is_connected.return_value = False

        mock_servod.get_devices.return_value = [v4p1_dev, ccd_dev]

        wd = watchdog.DeviceWatchdog(mock_servod, reconnect_timeout=10.0)
        wd._rate = 0.01

        # Poll 1: devnum 10->11 fails reinit; Poll 2: retries and succeeds;
        # Poll 3: steady state (no redundant reinit).
        with patch.object(wd.done, "is_set", side_effect=[False, False, False, True]):
            wd.run()
        assert v4p1_dev.reinitialize.call_count == 2
        v4p1_dev.disconnect.assert_called_once()
        ccd_dev.reinitialize.assert_not_called()
        mock_kill.assert_not_called()

    @patch("servo.core.watchdog.os.kill")
    @patch("servo.core.watchdog.os.getpid")
    def test_run_reconnect_fail(self, unused_mock_getpid, unused_mock_kill):
        mock_servod = MagicMock()
        mock_dev = MagicMock()
        mock_dev.get_id.return_value = (0x18D1, 0x501A, "12345")
        mock_dev.reinit_ok.return_value = False
        mock_dev.REINIT_ATTEMPTS = 5
        mock_dev.usb_devnum.side_effect = [1, 2, 2]
        mock_dev.is_connected.return_value = True
        mock_servod.get_devices.return_value = [mock_dev]

        wd = watchdog.DeviceWatchdog(mock_servod)
        wd._rate = 0.01

        with patch.object(wd.done, "is_set", side_effect=[False, True]):
            wd.run()

    @patch("servo.core.watchdog.os.kill")
    @patch("servo.core.watchdog.os.getpid")
    def test_run_disconnect(self, unused_mock_getpid, unused_mock_kill):
        mock_servod = MagicMock()
        mock_dev = MagicMock()
        mock_dev.get_id.return_value = (0x18D1, 0x501A, "12345")
        mock_dev.reinit_ok.return_value = False
        mock_dev.is_connected.return_value = False
        mock_servod.get_devices.return_value = [mock_dev]

        wd = watchdog.DeviceWatchdog(mock_servod, reconnect_timeout=0.05)
        wd._rate = 0.01

        with patch.object(wd.done, "is_set", side_effect=[False, True]):
            wd.run()

    def test_duplicate_filter(self):
        log_filter = watchdog.DeviceWatchdog.DuplicateFilter()

        record1 = MagicMock()
        record1.msg = "test msg"
        record1.levelno = 20
        record1.args = ()

        assert log_filter.filter(record1) is True
        assert log_filter.filter(record1) is False

        record2 = MagicMock()
        record2.msg = "test msg 2"
        record2.levelno = 20
        record2.args = ()

        assert log_filter.filter(record2) is True
