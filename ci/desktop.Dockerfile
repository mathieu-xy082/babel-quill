ARG DISTRO=ubuntu

FROM ubuntu:24.04 AS ubuntu
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ca-certificates curl python3.12-venv openjdk-21-jre-headless \
        fonts-dejavu-core libdbus-1-3 libegl1 libfontconfig1 libgl1 \
        libglib2.0-0t64 libx11-6 libxkbcommon0 \
    && rm -rf /var/lib/apt/lists/*

FROM fedora:45 AS fedora
RUN dnf install -y --setopt=install_weak_deps=False \
        ca-certificates curl-minimal python3.12 java-25-openjdk-headless \
        dbus-libs dejavu-sans-fonts fontconfig glib2 libglvnd-egl libglvnd-glx \
        libX11 libxkbcommon mesa-libEGL mesa-libGL \
    && dnf clean all

FROM ${DISTRO} AS desktop-ci
ENV PATH="/opt/pdm/bin:${PATH}" PDM_CHECK_UPDATE=0 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python3.12 -m venv /opt/pdm \
    && /opt/pdm/bin/python -m pip install --no-cache-dir 'pdm[locked]==2.29.4'

WORKDIR /workspace
COPY pyproject.toml pdm.lock README.md ./
COPY src/ src/
RUN pdm use -f /usr/bin/python3.12 \
    && pdm lock --check \
    && pdm sync -G dev -G gui
RUN pdm run python -m babel_quill.installation epubcheck

COPY tests/ tests/
COPY ci/desktop_tests.py ci/desktop_tests.py
CMD ["pdm", "run", "python", "ci/desktop_tests.py"]

FROM desktop-ci AS distribution
ARG DISTRO
RUN case "$DISTRO" in \
        ubuntu) apt-get update \
            && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
                binutils libpython3.12 libx11-xcb1 libxcb-cursor0 libxcb-icccm4 libxcb-image0 \
                libxcb-keysyms1 libxcb-render-util0 libxkbcommon-x11-0 \
            && rm -rf /var/lib/apt/lists/* ;; \
        fedora) dnf --refresh install -y --setopt=install_weak_deps=False \
                binutils libX11-xcb libxkbcommon-x11 xcb-util-cursor xcb-util-image \
                xcb-util-keysyms xcb-util-renderutil xcb-util-wm \
            && dnf clean all ;; \
    esac
COPY ci/desktop.spec ci/desktop_worker.py ci/archive_desktop.py ci/
RUN pdm sync -G dev -G gui -G packaging \
    && pdm run pyinstaller --noconfirm --distpath dist/native --workpath dist/build ci/desktop.spec
CMD ["pdm", "run", "python", "ci/desktop_tests.py", "--package", "dist/native"]

FROM desktop-ci AS desktop-tests
