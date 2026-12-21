#!/bin/sh
# Installs the latest release of a pack, then starts the Fabric server in the current folder.
# MCDReforged runs this at every server start. The README explains how to set it up.
#
# Settings, as environment variables:
#   PACK_URL          URL of the server's pack.toml. Required.
#   JAVA_OPTIONS      Java options for the server, such as its memory. Default: -Xms4G -Xmx4G
#   SERVER_JAR        JAR that starts the Fabric server. Default: fabric-server-launch.jar
#   SKIP_PACK_UPDATE  Set to 1 to start with the mods that are already installed, whatever
#                     Minecraft and loader versions the latest release needs.
#                     Refused if there is no installed pack, or while a failed install
#                     has changed only some of the mods.
set -eu

tools=.packwiz
github=https://github.com/packwiz
# The mods as they were before an install that has not succeeded yet.
mods_before=$tools/mods-before
# The pack's mods before an install, until those that left the pack are deleted.
pack_mods_before=$tools/pack-mods-before

say() {
    echo "[start.sh] $*"
}

stop() {
    say "Server not started: $*"
    explain_other_start
    exit 1
}

# Says whether the server can start without an install, and how.
explain_other_start() {
    if half_installed; then
        say "An install changed only some of the mods, so the mods folder is incomplete or a mix of two releases."
        say "Let an install finish, or restore mods and packwiz.json from a backup. See the README."
    elif ! has_installed_pack; then
        rm -f "$mods_before"
        say "There is no installed pack to start with, so an install must succeed first."
    else
        rm -f "$mods_before"
        say "To start with the mods that are already installed, set SKIP_PACK_UPDATE=1."
    fi
}

# -L: a mod can be a symlink, and so can the mods folder.
list_mods() {
    [ ! -d mods ] || find -L mods -type f -name '*.jar' -exec sha256sum {} + | sort
}

half_installed() {
    [ -f "$mods_before" ] && [ "$(list_mods)" != "$(cat "$mods_before")" ]
}

# The checksums of the mods that packwiz-installer put there, leaving out any that are gone.
# It writes packwiz.json only when an install succeeds.
pack_mods() {
    [ -f packwiz.json ] || return 0
    python3 -I -c '
import json
for file in json.load(open("packwiz.json", encoding="utf-8")).get("cachedFiles", {}).values():
    if (file.get("cachedLocation") or "").endswith(".jar"):
        print(file["cachedLocation"])' |
        while IFS= read -r file; do
            [ ! -f "$file" ] || sha256sum "$file"
        done
}

has_installed_pack() {
    [ -n "$(pack_mods)" ]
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

# The mods that left the pack but are still there. The checksum tells them from a mod that the
# operator added under the same name.
leftover_mods() {
    current=$(pack_mods)
    grep -vxF -e "$current" "$pack_mods_before" | while read -r sum file; do
        ! has_sha256 "$file" "$sum" || printf '%s\n' "$file"
    done
}

# Prints the Minecraft and loader versions that the pack needs.
needed_versions() {
    python3 -I -c '
import sys, tomllib
versions = tomllib.load(open(sys.argv[1], "rb"))["versions"]
print(versions["minecraft"], versions["fabric"])' "$tools/pack.toml"
}

# Prints the Minecraft and loader versions that the server starts with. The loader version is from
# the classpath, because the libraries folder can also hold loaders from before an upgrade.
installed_versions() {
    python3 -I -c '
import json, re, sys, zipfile
minecraft = json.loads(zipfile.ZipFile("server.jar").read("version.json"))["id"]
manifest = zipfile.ZipFile(sys.argv[1]).read("META-INF/MANIFEST.MF").decode()
# A manifest wraps long lines: the next line continues after a space.
classpath = re.sub(r"\r?\n ", "", manifest)
print(minecraft, re.search(r"/fabric-loader/([^/]+)/", classpath)[1])' \
        "${SERVER_JAR:-fabric-server-launch.jar}"
}

# Waits a few seconds, and succeeds if the console sent "stop". It discards all other input, because
# it was not meant for the server that starts later.
console_stops() {
    python3 -I -c '
import os, select, sys, time
end = time.monotonic() + 3
while (left := end - time.monotonic()) > 0:
    if select.select([0], [], [], left)[0]:
        text = os.read(0, 65536)
        if b"stop" in text.split():
            sys.exit(0)
        if not text:  # The console is closed.
            time.sleep(left)
sys.exit(1)'
}

# Waits until the server has the versions in $1. It must match twice in a row, because
# fabric-installer replaces the JARs one after the other.
wait_for_versions() {
    matches=0
    while [ "$matches" -lt 2 ]; do
        if console_stops; then
            say "Stopped waiting"
            exit 0
        fi
        if [ "$(installed_versions 2>/dev/null)" = "$1" ]; then
            matches=$((matches + 1))
        else
            matches=0
        fi
    done
}

# Mods made for other versions could stop the server from starting, or run on the wrong ones.
check_versions() {
    curl -fsSL --retry 3 --connect-timeout 10 --max-time 60 -o "$tools/pack.toml" "$PACK_URL" ||
        stop "could not install the pack: could not download $PACK_URL"
    needed=$(needed_versions) || stop "could not read the Minecraft and loader versions in $PACK_URL"
    installed=$(installed_versions) ||
        stop "could not read the installed Minecraft and loader versions from server.jar and" \
            "${SERVER_JAR:-fabric-server-launch.jar}. Install the Fabric server as the README explains."
    [ "$needed" != "$installed" ] || return 0
    say "The pack needs Minecraft ${needed% *} and Fabric loader ${needed#* }."
    say "Installed: Minecraft ${installed% *} and Fabric loader ${installed#* }."
    say "Back up the world, then run this in the server folder. The README explains how:"
    say "  java -jar fabric-installer-1.1.2.jar server -mcversion ${needed% *} -loader ${needed#* } -downloadMinecraft"
    explain_other_start
    # Exiting would make Docker restart the container again and again.
    say "Server not started, and no mods were changed. Waiting for those versions, then it starts by itself."
    wait_for_versions "$needed"
    # A newer release can be out by now.
    check_versions
}

install_pack() {
    [ -n "${PACK_URL:-}" ] || stop "PACK_URL is not set"
    # Keep these the same as in scripts/tools.py.
    fetch "$github/packwiz-installer/releases/download/v0.5.14/packwiz-installer.jar" \
        c9f646908d340d84773948a9a7d98bc1dae250d35e1016dc6e2b8459760b5598
    fetch "$github/packwiz-installer-bootstrap/releases/download/v0.0.3/packwiz-installer-bootstrap.jar" \
        a8fbb24dc604278e97f4688e82d3d91a318b98efc08d5dbfcbcbcab6443d116c
    check_versions
    say "Installing the pack from $PACK_URL"
    # A record that is already there is from an earlier failure, when the mods were last complete.
    [ -f "$mods_before" ] || list_mods >"$mods_before"
    # Add to the list from an earlier failure, which can hold mods that packwiz.json has forgotten.
    pack_mods >>"$pack_mods_before"
    sort -u -o "$pack_mods_before" "$pack_mods_before"
    # The installer must not read the console commands meant for the server.
    java -jar "$tools/packwiz-installer-bootstrap.jar" \
        --bootstrap-no-update --bootstrap-main-jar "$tools/packwiz-installer.jar" \
        --no-gui --side server "$PACK_URL" </dev/null ||
        stop "could not install the pack. The reason is in the lines above."
    # The installer only warns when it cannot delete a mod that left the pack, and then forgets it.
    leftover_mods | while IFS= read -r file; do
        rm -f "$file" || true
    done
    undeleted=$(leftover_mods)
    [ -z "$undeleted" ] || stop "the pack no longer has these mods, but the script could not delete them:" "$undeleted"
    rm -f "$mods_before" "$pack_mods_before"
}

if [ "${SKIP_PACK_UPDATE:-}" = 1 ]; then
    ! half_installed || stop "SKIP_PACK_UPDATE is 1, but the last install did not finish"
    has_installed_pack || stop "SKIP_PACK_UPDATE is 1, but the mods are missing"
    rm -f "$mods_before"
    say "SKIP_PACK_UPDATE is 1, so the mods are not updated"
else
    install_pack
fi

# exec: the server replaces this script, so it gets the console and any signals directly.
# shellcheck disable=SC2086 # JAVA_OPTIONS holds several options.
exec java ${JAVA_OPTIONS:--Xms4G -Xmx4G} -jar "${SERVER_JAR:-fabric-server-launch.jar}" nogui
