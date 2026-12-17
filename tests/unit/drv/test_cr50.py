# Copyright 2026 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

"""Unit tests for servo.drv.cr50."""

from collections.abc import Sequence
import functools
import os
import pty
import types
import unittest
from unittest import mock

from pexpect import fdpexpect

from servo.drv import cr50
from servo.drv import pty_driver


# Short timeout for real-PTY mismatch tests so the expected timeout fires
# quickly without slowing down unit test execution.
_TEST_PTY_TIMEOUT_SECONDS = 0.05


def _make_cr50_driver() -> cr50.cr50:
    """Builds a cr50 driver configured with an ec3po control PTY interface.

    Returns:
      An initialized cr50 driver backed by a mocked control PTY interface.
    """
    interface = mock.MagicMock()
    interface._source = "Cr50"
    interface.get_control_pty.return_value = "/dev/pts/999"
    return cr50.cr50(None, None, interface, {"cmd": "get"})


class _ChunkedFdSpawn(fdpexpect.fdspawn):
    """fdspawn subclass that feeds queued PTY chunks on successive reads."""

    def __init__(
        self,
        primary_fd: int,
        secondary_fd: int,
        pending_chunks: list[bytes],
    ) -> None:
        """Initializes the spawn wrapper around a test PTY pair.

        Args:
          primary_fd: Primary PTY file descriptor read by pexpect.
          secondary_fd: Secondary PTY file descriptor written by the test.
          pending_chunks: Queue of remaining byte chunks to deliver one per
            read_nonblocking call after the initial write.
        """
        super().__init__(primary_fd, use_poll=True)
        self._secondary_fd = secondary_fd
        self._pending_chunks = pending_chunks
        self._first_read_done = False

    def read_nonblocking(self, size: int = 1, timeout: float | None = -1) -> bytes:
        """Reads from the PTY, injecting the next staged chunk before read 2+.

        Args:
          size: Maximum number of bytes to read.
          timeout: Read timeout in seconds.

        Returns:
          Bytes read from the primary PTY descriptor.
        """
        if self._first_read_done and self._pending_chunks:
            os.write(self._secondary_fd, self._pending_chunks.pop(0))
        self._first_read_done = True
        return super().read_nonblocking(size=size, timeout=timeout)


class _ScriptedPtySender:
    """Feeds scripted per-command responses into a test PTY for _send."""

    def __init__(
        self,
        secondary_fd: int,
        ccdstate_responses: Sequence[Sequence[bytes]],
        pending_chunks: list[bytes],
    ) -> None:
        """Initializes the sender with staged ccdstate responses.

        Args:
          secondary_fd: Secondary PTY descriptor to write responses to.
          ccdstate_responses: Sequence of chunk sequences, one per ccdstate
            invocation.
          pending_chunks: Shared chunk queue consumed by _ChunkedFdSpawn.
        """
        self._secondary_fd = secondary_fd
        self._ccdstate_responses = list(ccdstate_responses)
        self._pending_chunks = pending_chunks

    def __call__(
        self,
        commands: str | Sequence[str],
        rate: float = 0.01,
        flush: bool = True,
    ) -> None:
        """Writes simulated Cr50 console output for a PtyDriver._send call.

        Args:
          commands: Command string or sequence sent by PtyDriver.
          rate: Unused inter-command delay parameter from PtyDriver._send.
          flush: Unused flush flag from PtyDriver._send.
        """
        del rate, flush
        self._pending_chunks.clear()
        if commands == "\n\n":
            os.write(self._secondary_fd, b"\r\n> ")
            return
        chunks = self._ccdstate_responses.pop(0)
        os.write(self._secondary_fd, chunks[0])
        self._pending_chunks.extend(chunks[1:])


def _make_chunked_fdspawn(
    fd: int,
    secondary_fd: int,
    pending_chunks: list[bytes],
    use_poll: bool = True,
) -> _ChunkedFdSpawn:
    """Constructs a _ChunkedFdSpawn for a test PTY pair.

    Args:
      fd: Primary PTY descriptor passed by PtyDriver.
      secondary_fd: Secondary PTY descriptor written by the test.
      pending_chunks: Shared queue of remaining byte chunks.
      use_poll: Unused flag passed by PtyDriver._open.

    Returns:
      Configured _ChunkedFdSpawn bound to the test PTY pair.
    """
    del use_poll
    return _ChunkedFdSpawn(fd, secondary_fd, pending_chunks)


class TestCr50CcdKeepaliveEn(unittest.TestCase):
    """Tests for cr50._Get_ccd_keepalive_en."""

    def _run_ccdstate_over_pty(
        self,
        ccdstate_responses: Sequence[Sequence[bytes]],
        timeout_seconds: float | None = None,
    ) -> int:
        """Runs _Get_ccd_keepalive_en against a real PTY with scripted output.

        Args:
          ccdstate_responses: Sequence of chunk sequences returned for each
            ccdstate command issued.
          timeout_seconds: Optional UART timeout override for mismatch tests.

        Returns:
          Integer keepalive state returned by _Get_ccd_keepalive_en.
        """
        driver = _make_cr50_driver()
        primary_fd, secondary_fd = pty.openpty()
        self.addCleanup(os.close, primary_fd)
        self.addCleanup(os.close, secondary_fd)

        pending_chunks: list[bytes] = []
        sender = _ScriptedPtySender(secondary_fd, ccdstate_responses, pending_chunks)
        fake_fdpexpect = types.SimpleNamespace(
            fdspawn=functools.partial(
                _make_chunked_fdspawn,
                secondary_fd=secondary_fd,
                pending_chunks=pending_chunks,
            )
        )

        self.enterContext(
            mock.patch.object(
                pty_driver.sys_interface,
                "open",
                autospec=True,
                return_value=primary_fd,
            )
        )
        self.enterContext(
            mock.patch.object(pty_driver.sys_interface, "close", autospec=True)
        )
        self.enterContext(mock.patch.object(pty_driver, "fdpexpect", fake_fdpexpect))
        self.enterContext(
            mock.patch.object(driver, "_send", autospec=True, side_effect=sender)
        )
        if timeout_seconds is not None:
            self.enterContext(
                mock.patch.object(
                    cr50.cr50._issue_cmd_get_results,
                    "__defaults__",
                    (None, timeout_seconds),
                )
            )

        return driver._Get_ccd_keepalive_en()

    def test_given_split_echo_when_get_keepalive_then_returns_one(self) -> None:
        responses = [
            (
                b"c[725867.201322 AP off]\r\n"
                b"[725867.202714 CCD state: UARTEC+TX I2C SPI USBEC+TX]\r\n"
                b"cdstate\r\n"
                b"Rdd:       connected\r\n"
                b"KeepAlive: enabled\r\n"
                b"CCD ports blocked: (none)\r\n"
                b"> ",
            )
        ]
        self.assertEqual(self._run_ccdstate_over_pty(responses), 1)

    def test_given_midline_gt_chunks_when_get_keepalive_then_returns_one(
        self,
    ) -> None:
        responses = [
            (
                b"ccdstate\r\n"
                b"Rdd:       connected\r\n"
                b"[725867.202714 state -> sleep]\r\n"
                b"[725867.202800 state => idle]\r\n"
                b"[725867.202900 Overflow attempt, 64 > 32]\r\n"
                b"[725867.203000 <Invalid>]\r\n",
                b"KeepAlive: enabled\r\n> ",
            )
        ]
        self.assertEqual(self._run_ccdstate_over_pty(responses), 1)

    def test_given_ti50_output_when_get_keepalive_then_returns_one(
        self,
    ) -> None:
        responses = [
            (
                b"ccdstate\r\n"
                b"pcr0:          23e14dd9\r\n"
                b"Rdd:           connected\r\n"
                b"KeepAlive:     enabled\r\n"
                b"> ",
            )
        ]
        self.assertEqual(self._run_ccdstate_over_pty(responses), 1)

    def test_given_atboot_keepalive_when_get_keepalive_then_returns_one(
        self,
    ) -> None:
        responses = [
            (
                b"ccdstate\r\n"
                b"Rdd:       connected\r\n"
                b"KeepAlive: enabled (atboot)\r\n"
                b"> ",
            )
        ]
        self.assertEqual(self._run_ccdstate_over_pty(responses), 1)

    def test_given_pty_mismatch_then_valid_when_get_keepalive_then_retries(
        self,
    ) -> None:
        responses = [
            (b"c[725867.201322 AP off]\r\n> ",),
            (
                b"ccdstate\r\n"
                b"Rdd:       connected\r\n"
                b"KeepAlive: enabled\r\n"
                b"> ",
            ),
        ]
        result = self._run_ccdstate_over_pty(
            responses, timeout_seconds=_TEST_PTY_TIMEOUT_SECONDS
        )
        self.assertEqual(result, 1)

    def test_given_keepalive_disabled_when_get_keepalive_then_returns_zero(
        self,
    ) -> None:
        driver = _make_cr50_driver()
        output = "Rdd:       connected\r\nKeepAlive: disabled (atboot)\r\n>"
        self.enterContext(
            mock.patch.object(
                driver,
                "_issue_cmd_get_results",
                autospec=True,
                return_value=[output],
            )
        )
        self.assertEqual(driver._Get_ccd_keepalive_en(), 0)

    def test_given_legacy_rdd_keepalive_when_get_keepalive_then_returns_one(
        self,
    ) -> None:
        driver = _make_cr50_driver()
        self.enterContext(
            mock.patch.object(
                driver,
                "_issue_cmd_get_results",
                autospec=True,
                return_value=["Rdd:       keepalive\r\n>"],
            )
        )
        self.assertEqual(driver._Get_ccd_keepalive_en(), 1)

    def test_given_legacy_rdd_connected_when_get_keepalive_then_returns_zero(
        self,
    ) -> None:
        driver = _make_cr50_driver()
        self.enterContext(
            mock.patch.object(
                driver,
                "_issue_cmd_get_results",
                autospec=True,
                return_value=["Rdd:       connected\r\n>"],
            )
        )
        self.assertEqual(driver._Get_ccd_keepalive_en(), 0)

    def test_given_corrupted_keepalive_when_get_keepalive_then_retries_once(
        self,
    ) -> None:
        driver = _make_cr50_driver()
        mock_issue_command = self.enterContext(
            mock.patch.object(
                driver,
                "_issue_cmd_get_results",
                autospec=True,
                side_effect=[
                    [
                        "Rdd:       connected\r\n"
                        "KeepAlive: en[725867.201322 AP off]\r\n"
                        "abled\r\n>"
                    ],
                    ["Rdd:       connected\r\nKeepAlive: enabled\r\n>"],
                ],
            )
        )
        self.assertEqual(driver._Get_ccd_keepalive_en(), 1)
        self.assertEqual(mock_issue_command.call_count, 2)

    def test_given_split_keepalive_colon_when_get_keepalive_then_retries(
        self,
    ) -> None:
        driver = _make_cr50_driver()
        mock_issue_command = self.enterContext(
            mock.patch.object(
                driver,
                "_issue_cmd_get_results",
                autospec=True,
                side_effect=[
                    [
                        "Rdd:       connected\r\n"
                        "KeepAlive:[725867.201322 AP off]\r\n"
                        " enabled\r\n"
                        "CCD_MODE:  asserted\r\n>"
                    ],
                    ["Rdd:       connected\r\nKeepAlive: enabled\r\n>"],
                ],
            )
        )
        self.assertEqual(driver._Get_ccd_keepalive_en(), 1)
        self.assertEqual(mock_issue_command.call_count, 2)

    def test_given_split_keepalive_label_with_ccd_mode_then_retries(
        self,
    ) -> None:
        driver = _make_cr50_driver()
        mock_issue_command = self.enterContext(
            mock.patch.object(
                driver,
                "_issue_cmd_get_results",
                autospec=True,
                side_effect=[
                    [
                        "Rdd:       connected\r\n"
                        "Keep[725867.201322 AP off]\r\n"
                        "Alive: enabled\r\n"
                        "CCD_MODE:  asserted\r\n>"
                    ],
                    ["Rdd:       connected\r\nKeepAlive: enabled\r\n>"],
                ],
            )
        )
        self.assertEqual(driver._Get_ccd_keepalive_en(), 1)
        self.assertEqual(mock_issue_command.call_count, 2)

    def test_given_persistent_split_keepalive_label_then_raises_cr50_error(
        self,
    ) -> None:
        driver = _make_cr50_driver()
        split_label = (
            "Rdd:       connected\r\n"
            "Keep[725867.201322 AP off]\r\n"
            "Alive: enabled\r\n"
            "CCD_MODE:  asserted\r\n>"
        )
        mock_issue_command = self.enterContext(
            mock.patch.object(
                driver,
                "_issue_cmd_get_results",
                autospec=True,
                return_value=[split_label],
            )
        )
        with self.assertRaisesRegex(cr50.cr50Error, "Unable to get keepalive output"):
            driver._Get_ccd_keepalive_en()
        self.assertEqual(mock_issue_command.call_count, 2)

    def test_given_persistent_corrupted_keepalive_then_raises_cr50_error(
        self,
    ) -> None:
        driver = _make_cr50_driver()
        corrupted = (
            "Rdd:       connected\r\n"
            "KeepAlive: [725867.201322 AP off]\r\n"
            "enabled\r\n>"
        )
        mock_issue_command = self.enterContext(
            mock.patch.object(
                driver,
                "_issue_cmd_get_results",
                autospec=True,
                return_value=[corrupted],
            )
        )
        with self.assertRaisesRegex(cr50.cr50Error, "Unable to get keepalive output"):
            driver._Get_ccd_keepalive_en()
        self.assertEqual(mock_issue_command.call_count, 2)

    def test_given_missing_rdd_field_when_get_keepalive_then_raises_cr50_error(
        self,
    ) -> None:
        driver = _make_cr50_driver()
        mock_issue_command = self.enterContext(
            mock.patch.object(
                driver,
                "_issue_cmd_get_results",
                autospec=True,
                return_value=["KeepAlive: enabled\r\n>"],
            )
        )
        with self.assertRaisesRegex(cr50.cr50Error, "Unable to get rdd output"):
            driver._Get_ccd_keepalive_en()
        self.assertEqual(mock_issue_command.call_count, 1)

    def test_given_persistent_mismatch_when_get_keepalive_then_raises(
        self,
    ) -> None:
        driver = _make_cr50_driver()
        mock_issue_command = self.enterContext(
            mock.patch.object(
                driver,
                "_issue_cmd_get_results",
                autospec=True,
                side_effect=pty_driver.PtyOutputMismatchError(
                    "Cr50: No expected output was received. There was output: >"
                ),
            )
        )
        with self.assertRaises(pty_driver.PtyOutputMismatchError):
            driver._Get_ccd_keepalive_en()
        self.assertEqual(mock_issue_command.call_count, 2)

    def test_given_empty_pty_error_when_get_keepalive_then_does_not_retry(
        self,
    ) -> None:
        driver = _make_cr50_driver()
        mock_issue_command = self.enterContext(
            mock.patch.object(
                driver,
                "_issue_cmd_get_results",
                autospec=True,
                side_effect=pty_driver.PtyError("Cr50: No data was sent from the pty."),
            )
        )
        with self.assertRaisesRegex(
            pty_driver.PtyError, "No data was sent from the pty."
        ):
            driver._Get_ccd_keepalive_en()
        self.assertEqual(mock_issue_command.call_count, 1)

    def test_given_unresponsive_uart_when_get_keepalive_then_does_not_retry(
        self,
    ) -> None:
        driver = _make_cr50_driver()
        mock_issue_command = self.enterContext(
            mock.patch.object(
                driver,
                "_issue_cmd_get_results",
                autospec=True,
                side_effect=cr50.cr50Error("cr50 uart is unresponsive"),
            )
        )
        with self.assertRaisesRegex(cr50.cr50Error, "cr50 uart is unresponsive"):
            driver._Get_ccd_keepalive_en()
        self.assertEqual(mock_issue_command.call_count, 1)
