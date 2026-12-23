# Copyright 2016 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

"""Accesses I2C buses through stm32 usb endpoint."""

import errno
import logging

import usb

from servo.common.interface import common as c
from servo.common.interface import i2c_base
from servo.common.interface import stm32usb


_MAX_WRITE_SIZE = (1 << 12) - 1
_MAX_READ_SIZE = (1 << 15) - 1
_PROBE_CMD = b"\x0f\x00\x00\x01"
_PROBE_READ_BYTES = 64
_PROBE_MIN_RESPONSE_LEN = 5
_PROBE_DRAIN_TIMEOUT_MS = 10
_PROBE_MAX_STALE_PACKETS = 8
# USB_I2C_PORT_INVALID (0x05) and USB_I2C_DISABLED (0x06) from ec usb_i2c.h.
_PROBE_VALID_STATUS_LSB = frozenset({0x05, 0x06})
# USB_I2C_TIMEOUT (0x0001) from ec usb_i2c.h.
_USB_I2C_TIMEOUT_STATUS = 0x0001
# STM32F0 servos that share an I2C bus with the DUT EC (e.g. puff/duffy) may
# latch STM32 I2C ISR.BUSY when EC resets trigger DUT I2C activity/aborts. The
# first transfer after the EC reset times out with USB_I2C_TIMEOUT_STATUS
# (0x0001). The stale BUSY bit is cleared during xfer_exit when 0x0001 is returned.
# An immediate retry should work since the BUSY bit is cleared. Retry the command
# once to work around the latched BUSY state.
_TIMEOUT_MAX_RETRIES = 1


class Si2cError(c.InterfaceError):
    """Class for exceptions of Si2c."""

    def __init__(self, msg, value=0):
        """Si2cError constructor.

        Args:
          msg: string, message describing error in detail
          value: integer, value of error when non-zero status returned.  Default=0
        """
        super().__init__(msg, value)
        self.msg = msg
        self.value = value


class Si2cBus(i2c_base.BaseI2CBus):
    """I2C bus class to access devices on the bus.

    Usage:
      bus = Si2cBus()
      # read 1 byte from child(0x48) register(0x16)
      bus.wr_rd(0x48, [0x16], 1)
      # write 2 bytes to child(0x48) register(0x20)
      bus.wr_rd(0x48, [0x20, 0x01, 0x02])

    Instance Variables:
      _logger: Si2c tagged log output
      _port: stm32 i2c controller index
      _susb: stm32 usb class
    """

    def __init__(
        self, vendor=0x18D1, product=0x501A, interface=1, port=0, serialname=None
    ):
        i2c_base.BaseI2CBus.__init__(self)

        self._logger = logging.getLogger("Si2c")

        self._port = port
        self._logger.debug("Set port %d", port)

        self._susb = stm32usb.Susb(
            vendor=vendor,
            product=product,
            interface_id=interface,
            serialname=serialname,
            logger=self._logger,
        )
        # Allow external tools like iteflash to access the device when we're not
        # using it.
        self._susb.release()

        self._logger.debug("Set up stm32 i2c")

    @staticmethod
    def build(vid, pid, sid, interface_data, **_kwargs):
        """Factory method to implement the interface."""
        c.build_logger.info("Si2cBus: interface: %s", interface_data)
        port = interface_data.get("port", 0)
        return Si2cBus(
            vendor=vid,
            product=pid,
            interface=interface_data["interface"],
            port=port,
            serialname=sid,
        )

    @staticmethod
    def name():
        """Name to request interface by in interface config maps."""
        return "stm32_i2c"

    def reinitialize(self):
        """Reinitialize the usb endpoint"""
        self._susb.reset_usb()
        self._susb.release()

    def get_device_info(self):
        """The usb device information."""
        return self._susb.get_device_info()

    def is_endpoint_responsive(self) -> bool:
        """Checks whether the STM32 USB I2C bulk endpoint responds to a probe.

        Sends a 4-byte invalid-port request (port=15, addr=0, write_count=0,
        read_count=1) after draining any stale inbound packets. Healthy STM32
        firmware replies immediately with USB_I2C_PORT_INVALID or
        USB_I2C_DISABLED without driving physical DUT I2C pins, whereas a wedged
        bulk OUT endpoint times out.

        Returns:
          True if the endpoint accepts the probe and returns a valid status
          header, or False on timeout or malformed response.
        """
        try:
            if self._susb.needs_rediscovery() is True:
                self._susb.reset_usb()
            for _unused in range(_PROBE_MAX_STALE_PACKETS):
                try:
                    self._susb.read_ep(_PROBE_READ_BYTES, _PROBE_DRAIN_TIMEOUT_MS)
                except usb.core.USBTimeoutError:
                    break
            self._susb.write_ep(_PROBE_CMD, self._susb.TIMEOUT_MS)
            probe_response = self._susb.read_ep(
                _PROBE_READ_BYTES, self._susb.TIMEOUT_MS
            )
            if (
                len(probe_response) < _PROBE_MIN_RESPONSE_LEN
                or probe_response[0] not in _PROBE_VALID_STATUS_LSB
                or probe_response[1] != 0
            ):
                self._logger.warning(
                    "Unexpected USB I2C endpoint probe response: %s",
                    list(probe_response),
                )
                return False
            return True
        except (usb.core.USBError, OSError, c.InterfaceError) as err:
            self._logger.warning("USB I2C endpoint probe failed: %s", err)
            return False
        finally:
            self.release()

    def _write_ep(self, cmd) -> None:
        """Writes cmd to STM32 USB I2C endpoint, rediscovering on stale handle."""
        if self._susb.needs_rediscovery() is True:
            self._susb.reset_usb()
        try:
            self._susb.write_ep(cmd, self._susb.TIMEOUT_MS)
        except stm32usb.SusbError:
            self._susb.reset_usb()
            self._susb.write_ep(cmd, self._susb.TIMEOUT_MS)
        except OSError as e:
            if e.errno not in (errno.ENODEV, errno.EIO):
                raise
            self._logger.warning(
                "USB error (%s) on 0x%04x:%04x; rediscovering endpoints.",
                e,
                self._susb._vendor,
                self._susb._product,
            )
            self._susb.reset_usb(force=True)
            self._susb.write_ep(cmd, self._susb.TIMEOUT_MS)

    def _raw_wr_rd(self, child_address, write_list, read_count=0, auto_release=True):
        """Implements hdctools wr_rd() interface.

        This function writes byte values list to I2C device, then reads
        byte values from the same device.

        Args:
          child_address: 7 bit I2C child address.
          write_list: list of output byte values [0~255].
          read_count: number of byte values to read from device.

        Interface:
          write: [addr, write_count, read_count, data ... ]
          read: [data .. ]

        Returns:
          Bytes read from i2c.

        Raises:
          Si2cError on transaction failure.
        """
        try:
            self._logger.debug(
                "Si2c.wr_rd(port=%d, child_address=0x%x, write_list=%s, read_count=%s)",
                self._port,
                child_address,
                write_list,
                read_count,
            )

            # Clean up args from python style to correct types.
            if not write_list:
                write_list = []
            write_length = len(write_list)
            if write_length > _MAX_WRITE_SIZE:
                raise Si2cError(
                    "requested write size %d exceeds the %d maximum supported by this "
                    "I2C-over-USB protocol" % (write_length, _MAX_WRITE_SIZE)
                )

            read_count = max(0, read_count)
            if read_count > _MAX_READ_SIZE:
                raise Si2cError(
                    "requested read size %d exceeds the %d maximum supported by this "
                    "I2C-over-USB protocol" % (read_count, _MAX_READ_SIZE)
                )

            # Encode the full write count across the multiple fields involved.
            port_field = self._port | ((write_length >> 4) & 0xF0)
            write_field = write_length & 0xFF
            cmd = [port_field, child_address, write_field]

            # Encode the full read count across the multiple fields involved.
            if read_count <= 0x7F:
                cmd.append(read_count)
            else:
                cmd.append((read_count & 0x7F) | 0x80)
                cmd.append((read_count >> 7) & 0xFF)
                cmd.append(0)  # reserved field

            # Send wr_rd command to stm32, rediscovering endpoints if a GSC
            # reboot or sibling Suart reset invalidated the USB handle.
            cmd.extend(write_list)
            for attempt in range(_TIMEOUT_MAX_RETRIES + 1):
                self._write_ep(cmd)

                # Read back response if necessary.
                data = self._susb.read_ep(read_count + 4, self._susb.TIMEOUT_MS)

                if len(data) < (read_count + 4):
                    raise Si2cError("Read status failed.")

                status = (data[1] << 8) | data[0]
                if status == 0:
                    self._logger.debug(
                        "Si2c.wr_rd result 0x%02x%02x, read %s",
                        data[1],
                        data[0],
                        data[4:],
                    )
                    return data[4:]
                if status == _USB_I2C_TIMEOUT_STATUS and attempt < _TIMEOUT_MAX_RETRIES:
                    self._logger.warning(
                        "Si2c.wr_rd(port=%d, child_address=0x%x) returned "
                        "USB_I2C_TIMEOUT (0x%04x); retrying once after "
                        "controller reset.",
                        self._port,
                        child_address,
                        status,
                    )
                    continue
                raise Si2cError("Read status failed: 0x%02x%02x" % (data[1], data[0]))
            raise Si2cError("Read status failed.")
        finally:
            if auto_release:
                self.release()

    def release(self) -> None:
        """Releases the I2C USB device so external tools can claim it."""
        try:
            self._susb.release()
        except (stm32usb.SusbError, OSError) as e:
            self._logger.debug("Skipping USB interface release: %s", e)

    def close(self):
        """Stm32i2c wind down logic.

        Note: because servod runs in a thread, an exception gets thrown at the very
        end unless we explicitly predelete this instance.
        """
        self._logger.info("Turning down STM32i2c interface.")
        del self._susb
        super().close()
