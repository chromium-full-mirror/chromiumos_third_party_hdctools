# Copyright 2024 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

"""Build the Servod python code into an distribution package."""

import importlib.util
import os

from setuptools import setup
from setuptools.command import build_py


class ServoBuildPy(build_py.build_py):
    """Custom build_py class for servod to do setup"""

    def build_ina_maps(self):
        """Generate .xml servod configuration files from the servo/data/*.py"""
        data_dir = self.get_package_dir("servo.data")
        module_name = "generate_ina_controls"
        spec = importlib.util.spec_from_file_location(
            module_name, os.path.join(data_dir, f"{module_name}.py")
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.GenerateINAControls(data_dir)

    def build_protos(self):
        """Build all protos in common/proto using servo/grpc.py if needed."""
        servo_dir = os.path.dirname(os.path.realpath(__file__))
        proto_dir = os.path.join(servo_dir, "common", "proto")
        if not os.path.exists(proto_dir):
            return

        plugin_path = os.path.join(servo_dir, "protoc-gen-custom_grpc")
        plugin_mtime = (
            os.path.getmtime(plugin_path) if os.path.exists(plugin_path) else 0
        )

        needs_build = False
        for fname in os.listdir(proto_dir):
            if not fname.endswith(".proto"):
                continue
            stem = fname[: -len(".proto")]
            src_mtime = max(
                os.path.getmtime(os.path.join(proto_dir, fname)),
                plugin_mtime,
            )
            for suffix in ("_pb2.py", "_grpc.py", "_grpc_aio.py"):
                dst = os.path.join(proto_dir, f"{stem}{suffix}")
                if not os.path.exists(dst) or os.path.getmtime(dst) < src_mtime:
                    needs_build = True
                    break
            if needs_build:
                break

        if not needs_build:
            return

        spec = importlib.util.spec_from_file_location(
            "servo_grpc_gen", os.path.join(servo_dir, "grpc.py")
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.build()

    def run(self):
        """Build INA maps and protos."""
        self.build_protos()
        self.build_ina_maps()
        build_py.build_py.run(self)


setup(
    name="servo",
    version="0.1",
    package_dir={"": "../build", "servo": "."},
    py_modules=["servo.core.servod", "servo.core.dut_control"],
    packages=[
        "servo",
        "servo.core",
        "servo.core.grpc_server",
        "servo.data",
        "servo.data.config",
        "servo.data.grpc_server",
        "servo.data.impl",
        "servo.drv",
        "servo.common.interface",
        "servo.tools",
        "servo.utils",
        "servo.utils.linux",
        "servo.core.grpc_server.impl",
        "servo.scripts",
        "servo.common",
        "servo.common.config",
        "servo.common.proto",
        "servo.common.utils",
    ],
    package_data={
        "servo": [
            "data/*.xml",
            "data/*.scenario",
            "data/*.board",
            "common/proto/*.proto",
            "common/proto/*.textproto",
        ],
    },
    cmdclass={"build_py": ServoBuildPy},
    url="http://www.chromium.org",
    maintainer="chromium os",
    maintainer_email="chromium-os-dev@chromium.org",
    license="Chromium",
    description="Server to communicate and control servo debug board.",
    long_description="Server to communicate and control servo debug board.",
    entry_points={
        "console_scripts": [
            "servod = servo.core.servod:main",
            "servod-fission = servo.core.servod:main",
            "dut-control = servo.core.dut_control:main",
            "dut-power = measurement_tools.dut_power:main",
            "servodutil = servo.core.servodtool:servodutil",
            "servodtool = servo.core.servodtool:main",
            "servoflex_test_v2 = servo.scripts.servoflex_test_v2:main",
        ],
    },
)
