# syntax=docker/dockerfile:1.4
# Copyright 2025 The ChromiumOS Authors
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

ARG BUILDER_BASE_IMG=\
us-docker.pkg.dev/chromeos-hw-tools/servod-private/servod-builder-base:latest
ARG BASE_IMG=\
us-docker.pkg.dev/chromeos-hw-tools/servod-private/servod-base:latest

FROM ${BUILDER_BASE_IMG} as hdctools-builder
# For cloud build and for developers copying the local source is correct, if
# you need to build from checked in code vs you local source comment out the
# copy command and uncomment the clone command.
COPY / hdctools/
#RUN git clone https://chromium.googlesource.com/chromiumos/third_party/hdctools

WORKDIR /hdctools
RUN echo 'HOSTOS_CWARN=' >> 'defs/c-Linux.mk' \
    && HDCTOOLS_DIR=/hdctools make -j"$(nproc)" \
    && make install \
    && mkdir -p /out/usr/lib /wheels \
    && cp -a /usr/lib/libftdii2c*.so /usr/lib/libftdiuart*.so \
        /usr/lib/libftdigpio*.so /out/usr/lib/ \
    && for pkg in servo servo_updater usbkm232 measurement_tools ec3po; do \
        (cd "/hdctools/${pkg}" && python3 setup.py bdist_wheel -d /wheels) \
            || exit 1; \
    done \
    && pip3 install --no-cache-dir --no-deps --root=/out \
        --break-system-packages /wheels/*.whl \
    && rm -rf /wheels

#####################################################################
FROM ${BUILDER_BASE_IMG} as image-downloader-builder
WORKDIR /
RUN git clone --depth 1 --filter=blob:none --sparse \
    https://chromium.googlesource.com/chromiumos/platform/labstation \
    && cd /labstation \
    && git sparse-checkout set image_downloader \
    && cd /labstation/image_downloader \
    && python3 setup.py bdist_wheel \
    && pip3 install --no-cache-dir --no-deps --root=/out \
        --break-system-packages dist/*.whl

######################################################################
FROM ${BASE_IMG}
RUN apt-get update \
    && apt-mark hold fwupd hdctools-docker-fake \
    && apt-get -y dist-upgrade \
    && apt-get remove --purge -y python3-pip python3-mypy pylint \
    && rm -rf /var/lib/apt/lists/*

COPY --link --from=hdctools-builder /out/ /
COPY --link --from=image-downloader-builder /out/ /

# ensure that /usr/local/lib is properly known and set up, especially libusb
RUN ldconfig \
    && ln -s /usr/local/share/servo_updater/* /usr/share/servo_updater/
