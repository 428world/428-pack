#!/bin/sh
# Installs the latest release of a pack, then starts the Fabric server in the current folder.
# MCDReforged runs this at every server start. The README explains how to set it up.
#
# Settings, as environment variables:
#   PACK_URL          URL of the server's pack.toml. Required.
#   JAVA_OPTIONS      Java options for the server, such as its memory. Default: -Xms4G -Xmx4G
#   SERVER_JAR        JAR that starts the Fabric server. Default: fabric-server-launch.jar
#   SKIP_PACK_UPDATE  Set to 1 to start with the mods that are already installed.
#                     Refused until a first install has succeeded, and while a failed
#                     install has changed only some of them.
set -eu

tools=.packwiz
github=https://github.com/packwiz
# The mods as they were before an install that has not succeeded yet.
mods_before=$tools/mods-before

say() {
    echo "[start.sh] $*"
}

stop() {
    say "Server not started: $*"
    if half_installed; then
        say "An install changed only some of the mods, so the mods folder is incomplete or a mix of two releases."
        say "Let an install finish, or restore mods and packwiz.json from a backup. See the README."
    elif ! installed_before; then
        rm -f "$mods_before"
        say "The pack has never been installed here, so the server needs a successful install first."
    else
        rm -f "$mods_before"
        say "To start with the mods that are already installed, set SKIP_PACK_UPDATE=1."
    fi
    exit 1
}

# -L: a mod can be a symlink, and so can the mods folder.
list_mods() {
    [ ! -d mods ] || find -L mods -type f -name '*.jar' -exec sha256sum {} + | sort
}

half_installed() {
    [ -f "$mods_before" ] && [ "$(list_mods)" != "$(cat "$mods_before")" ]
}

# packwiz-installer writes this file only when an install succeeds.
installed_before() {
    [ -f packwiz.json ]
}

has_sha256() {
    [ -f "$1" ] && [ "$(sha256sum <"$1" | cut -d ' ' -f 1)" = "$2" ]
}

# Makes sure that a tool is the pinned build, and downloads it if it is missing or different.
fetch() {
    name=${1##*/}
    has_sha256 "$tools/$name" "$2" && return
    say "Downloading $name"
    mkdir -p "$tools"
    curl -fsSL --retry 3 --connect-timeout 10 --max-time 300 -o "$tools/$name" "$1" ||
        stop "could not download $name from $1"
    has_sha256 "$tools/$name" "$2" || stop "$name from $1 has the wrong SHA-256"
}

install_pack() {
    [ -n "${PACK_URL:-}" ] || stop "PACK_URL is not set"
    # Keep these the same as in scripts/tools.py.
    fetch "$github/packwiz-installer/releases/download/v0.5.14/packwiz-installer.jar" \
        c9f646908d340d84773948a9a7d98bc1dae250d35e1016dc6e2b8459760b5598
    fetch "$github/packwiz-installer-bootstrap/releases/download/v0.0.3/packwiz-installer-bootstrap.jar" \
        a8fbb24dc604278e97f4688e82d3d91a318b98efc08d5dbfcbcbcab6443d116c
    say "Installing the pack from $PACK_URL"
    # A record that is already there is from an earlier failure, when the mods were last complete.
    [ -f "$mods_before" ] || list_mods >"$mods_before"
    # The installer must not read the console commands meant for the server.
    java -jar "$tools/packwiz-installer-bootstrap.jar" \
        --bootstrap-no-update --bootstrap-main-jar "$tools/packwiz-installer.jar" \
        --no-gui --side server "$PACK_URL" </dev/null ||
        stop "could not install the pack. The reason is in the lines above."
    rm -f "$mods_before"
}

if [ "${SKIP_PACK_UPDATE:-}" = 1 ]; then
    ! half_installed || stop "SKIP_PACK_UPDATE is 1, but the last install did not finish"
    installed_before || stop "SKIP_PACK_UPDATE is 1, but there is no earlier install to start with"
    rm -f "$mods_before"
    say "SKIP_PACK_UPDATE is 1, so the mods are not updated"
else
    install_pack
fi

# exec: the server replaces this script, so it gets the console and any signals directly.
# shellcheck disable=SC2086 # JAVA_OPTIONS holds several options.
exec java ${JAVA_OPTIONS:--Xms4G -Xmx4G} -jar "${SERVER_JAR:-fabric-server-launch.jar}" nogui
