#!/bin/sh
# Checks that the server in the current folder has the Minecraft and loader versions that the latest
# release of a pack needs, installs that release, then starts the server.
# MCDReforged runs this at every server start. The README explains how to set it up.
#
# Settings, as environment variables:
#   PACK_URL          URL of the server's pack.toml. Required.
#   JAVA_OPTIONS      Java options for the server, such as its memory. Default: -Xms4G -Xmx4G
#   SKIP_PACK_UPDATE  Set to 1 to start with the mods that are already installed, without checking
#                     the versions.
#                     Refused if there is no installed pack, or while a failed install
#                     has changed only some of the mods.
set -eu

# The JAR that fabric-installer creates.
server_jar=fabric-server-launch.jar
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
    if half_installed; then
        say "An install changed only some of the mods, so the mods folder is incomplete or a mix of two releases."
        say "Let an install finish, or restore mods and packwiz.json from a backup. See the README."
    elif ! has_installed_pack; then
        rm -f "$mods_before"
        say "There is no installed pack to start with, so an install must succeed first."
    else
        rm -f "$mods_before"
        say "To start with the mods that are already installed, set SKIP_PACK_UPDATE=1, if the server still has the versions that they need."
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

# Returns only if the server has the versions that the pack needs. If not, it waits for the operator,
# because Docker would restart the container again and again if it exited.
# Sets pack_toml to the contents of the pack.toml that it checked.
check_versions() {
    # GitHub Pages caches the compressed files separately, and packwiz-installer asks for those.
    # -o: curl can discard a partial download before it retries only if it writes to a file.
    curl -fsSL --compressed -H "Accept-Encoding: gzip" \
        --retry 3 --connect-timeout 10 --max-time 60 -o "$tools/pack.toml" "$PACK_URL" ||
        stop "could not install the pack, because $PACK_URL could not be downloaded"
    pack_toml=$(cat "$tools/pack.toml")
    # The loader version is from the classpath, because the libraries folder can also hold older loaders.
    versions=$(printf '%s\n' "$pack_toml" | python3 -I -c '
import json, re, sys, tomllib, zipfile
def read(jar, file, find_version):
    try:
        return find_version(zipfile.ZipFile(jar).read(file).decode())
    except Exception:
        return "(could not be read)"
needed = tomllib.load(sys.stdin.buffer)["versions"]
print(needed["minecraft"], needed["fabric"])
minecraft = read("server.jar", "version.json", lambda text: json.loads(text)["id"])
# A manifest wraps long lines: the next line continues after a space.
loader = read(sys.argv[1], "META-INF/MANIFEST.MF", lambda text: re.search(
    r"Class-Path:.*/fabric-loader/([^/]+)/", re.sub(r"\r?\n ", "", text))[1])
print(f"Minecraft {minecraft} and Fabric loader {loader}")' "$server_jar") ||
        stop "could not read the Minecraft and loader versions in $PACK_URL"
    { read -r minecraft loader && read -r installed; } <<EOF
$versions
EOF
    needed="Minecraft $minecraft and Fabric loader $loader"
    [ "$installed" != "$needed" ] || return 0
    say "The pack needs: $needed"
    say "Installed:      $installed"
    (stop "the installed versions are not the ones that the pack needs.") || true
    say "If a release was published in the last 10 minutes and the needed versions are older than the installed ones, do not install them."
    say "GitHub may still serve the old release: enter !!MCDR server stop, wait 10 minutes, and enter !!MCDR server start."
    say "To install the needed versions, enter !!MCDR server stop and back up the world."
    say "Then run this in the server folder, and enter !!MCDR server start:"
    # Keep the fabric-installer version the same as in the README.
    say "  java -jar fabric-installer-1.1.2.jar server -mcversion $minecraft -loader $loader -downloadMinecraft"
    say "This start changed no mods. Waiting for !!MCDR server stop."
    # MCDReforged sends "stop". The loop also ends when the console closes.
    while read -r line && [ "$line" != stop ]; do :; done
    exit 0
}

# Runs the packwiz-installer command in the arguments on the pack.toml that check_versions read.
# Another download could return another release, because GitHub Pages caches files for about 10 minutes.
# The installer accepts no other files than those that this pack.toml has the checksums of.
install_checked_pack() {
    python3 -I -c '
import http.server, os, subprocess, sys, threading, urllib.parse
pack_url, pack_toml, *command = sys.argv[1:]
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/pack.toml":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(os.fsencode(pack_toml))
        else:
            self.send_response(302)
            self.send_header("Location", urllib.parse.urljoin(pack_url, "." + self.path))
            self.end_headers()
    def log_message(self, *args):
        pass
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/pack.toml"
sys.exit(subprocess.run([*command, url]).returncode)' "$PACK_URL" "$pack_toml" "$@"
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
    install_checked_pack java -jar "$tools/packwiz-installer-bootstrap.jar" \
        --bootstrap-no-update --bootstrap-main-jar "$tools/packwiz-installer.jar" \
        --no-gui --side server </dev/null ||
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
exec java ${JAVA_OPTIONS:--Xms4G -Xmx4G} -jar "$server_jar" nogui
