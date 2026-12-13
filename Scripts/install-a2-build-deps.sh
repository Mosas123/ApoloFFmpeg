#!/usr/bin/env bash
set -euo pipefail

export HOMEBREW_NO_AUTO_UPDATE=1
export HOMEBREW_NO_INSTALL_CLEANUP=1

brew install --force-bottle autoconf automake libtool \
  || brew install autoconf automake libtool

python3 -m venv "$RUNNER_TEMP/meson-venv"
"$RUNNER_TEMP/meson-venv/bin/pip" install --upgrade pip meson

NINJA_VERSION=1.13.2
curl -fsSL --retry 5 --retry-delay 2 \
  -o "$RUNNER_TEMP/ninja.zip" \
  "https://github.com/ninja-build/ninja/releases/download/v${NINJA_VERSION}/ninja-mac.zip"
unzip -q -o "$RUNNER_TEMP/ninja.zip" -d "$RUNNER_TEMP/ninja"
chmod +x "$RUNNER_TEMP/ninja/ninja"

NASM_VERSION=3.02
curl -fsSL --retry 5 --retry-delay 2 \
  -o "$RUNNER_TEMP/nasm.tar.xz" \
  "https://www.nasm.us/pub/nasm/releasebuilds/${NASM_VERSION}/nasm-${NASM_VERSION}.tar.xz"
tar -xJf "$RUNNER_TEMP/nasm.tar.xz" -C "$RUNNER_TEMP"
(
  cd "$RUNNER_TEMP/nasm-${NASM_VERSION}"
  ./configure --prefix="$RUNNER_TEMP/tools"
  make -j"$(sysctl -n hw.ncpu)"
  make install
)

PKGCONF_VERSION=3.0.11
curl -fsSL --retry 5 --retry-delay 2 \
  -o "$RUNNER_TEMP/pkgconf.tar.xz" \
  "https://github.com/pkgconf/pkgconf/releases/download/pkgconf-${PKGCONF_VERSION}/pkgconf-${PKGCONF_VERSION}.tar.xz"
tar -xJf "$RUNNER_TEMP/pkgconf.tar.xz" -C "$RUNNER_TEMP"
(
  cd "$RUNNER_TEMP/pkgconf-${PKGCONF_VERSION}"
  "$RUNNER_TEMP/meson-venv/bin/meson" setup build --prefix="$RUNNER_TEMP/tools"
  "$RUNNER_TEMP/ninja/ninja" -C build install
)
ln -sf "$RUNNER_TEMP/tools/bin/pkgconf" "$RUNNER_TEMP/tools/bin/pkg-config"

export PATH="$RUNNER_TEMP/tools/bin:$RUNNER_TEMP/ninja:$RUNNER_TEMP/meson-venv/bin:$PATH"
printf '%s\n' "$RUNNER_TEMP/tools/bin" "$RUNNER_TEMP/ninja" "$RUNNER_TEMP/meson-venv/bin" >> "$GITHUB_PATH"

command -v autoconf
command -v automake
command -v glibtoolize
command -v pkg-config
command -v nasm
command -v ninja
command -v meson
nasm -v
ninja --version
meson --version
pkg-config --version
