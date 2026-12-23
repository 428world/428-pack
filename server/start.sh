#!/bin/sh
# Installs the latest release of a pack, with the Minecraft and Fabric loader versions it names,
# then starts that Fabric server in the current folder.
# MCDReforged runs this at every server start. The README explains how to set it up.
#
# Settings, as environment variables:
#   PACK_URL          URL of the server's pack.toml. Required.
#   JAVA_OPTIONS      Java options for the server, such as its memory. Default: -Xms4G -Xmx4G
#   ALLOW_MINECRAFT   Minecraft version that this server may be upgraded to, such as "26.5". Set it only
#                     after a backup of the world. Without it, a newer version is not installed.
#   SKIP_PACK_UPDATE  Set to 1 to start with the mods that are already installed, and the versions
#                     they were made for. Refused if there is no installed pack or no record of its
#                     versions, if the installed server has another Minecraft version, or while a
#                     failed install has changed only some of the mods.
set -eu

tools=.packwiz
github=https://github.com/packwiz
# Keep the URL and the SHA-256 in install_server the same as in scripts/tools.py.
fabric_installer=https://maven.fabricmc.net/net/fabricmc/fabric-installer/1.1.2/fabric-installer-1.1.2.jar
# The mods as they were before an install that has not succeeded yet.
mods_before=$tools/mods-before
# The pack's mods before an install, until those that left the pack are gone.
pack_mods_before=$tools/pack-mods-before
# The mods just before packwiz-installer ran, until it succeeds or its added mods are remembered.
mods_before_run=$tools/mods-before-run
# Mods that the script took out of the mods folder. It never deletes one, because it can be the operator's.
removed_mods=$tools/removed-mods
# The pack.toml whose versions were checked.
checked_pack=$tools/pack.toml
# Each server that the script installed, in a folder named after its versions.
servers=$tools/servers
# A server that is not complete: the script is still installing it, or deleting it.
incomplete_server=$servers/incomplete
# The versions of the server to start, such as "26.4 0.20.1".
current_server=$servers/current
# The versions that the installed mods were made for. It is in the mods folder, so that a backup
# of the mods contains it.
mods_versions=mods/pack-versions.txt
# Where packwiz-installer records the mods that it installed.
installed_mods=packwiz.json
# The same, until the first install succeeds. So a packwiz.json without a record of the versions is
# never from an interrupted first install. It is from a backup, and its world can be older than the pack.
first_installed_mods=$tools/first-packwiz.json

# The reasons why the installed mods cannot start.
unfinished="the last install did not finish"
no_mods="the mods are missing"
no_record="the versions of the mods are unknown"
other_minecraft="the mods need another Minecraft version"

say() {
    echo "[start.sh] $*"
}

stop() {
    explain "$@"
    exit 1
}

# For a problem that stays until somebody changes a setting, the files, the Docker image or the pack.
# Exiting would make Docker restart the container again and again.
explain_and_wait() {
    explain "$@"
    wait_for_operator
}

# Ends the script when the console sends "stop". It never continues by itself, so nothing starts while the
# operator works on the server. MCDReforged sends "stop" for !!MCDR server stop, and when the container stops.
wait_for_operator() {
    say "Waiting, because another start would end the same way. This script does not start the server by itself."
    say "When you are done, enter !!MCDR reload config, !!MCDR server stop and !!MCDR server start, in this order."
    say "If you change the container instead, for example its image, starting it is enough."
    while read -r line; do
        [ "$line" != stop ] || {
            say "Stopped waiting"
            exit 0
        }
    done
    # The console is closed, so nobody can end the wait.
    exit 1
}

# What to do to let an install repair the mods.
install_advice() {
    if [ "${SKIP_PACK_UPDATE:-}" = 1 ]; then
        echo "remove SKIP_PACK_UPDATE and start again, so that an install can finish"
    else
        echo "let an install finish"
    fi
}

# Says why the server does not start, and what to do about the installed mods. Also forgets a failed
# install that changed no mods.
explain() {
    say "Server not started: $*"
    problem=$(installed_mods_problem)
    [ "$problem" = "$unfinished" ] || forget_failed_install
    case $problem in
    "$unfinished")
        say "An install changed only some of the mods, so the mods folder is incomplete or a mix of two releases."
        say "To fix this, $(install_advice)."
        say "Or restore mods and packwiz.json from a backup, delete $mods_before and start with SKIP_PACK_UPDATE=1."
        say "See the README."
        ;;
    "$no_mods")
        say "There is no installed pack to start with. To fix this, $(install_advice)."
        ;;
    "$no_record")
        say "$mods_versions does not say which versions the installed mods were made for."
        say "To fix this, $(install_advice)."
        say "Or restore mods and packwiz.json from a backup that has this file, and start with SKIP_PACK_UPDATE=1."
        ;;
    "$other_minecraft")
        say "The installed mods were made for $(describe "$(recorded_versions)")."
        say "The installed server is $(describe "$(installed_server)")."
        say "To go back to the version of the mods, remove ALLOW_MINECRAFT, delete $servers, restore the"
        say "world from the same backup as the mods, and start with SKIP_PACK_UPDATE=1. See the README."
        say "To use the version of the server or a newer one, $(install_advice). That converts an older world."
        ;;
    *)
        [ "${SKIP_PACK_UPDATE:-}" = 1 ] ||
            say "To start with the mods that are already installed, set SKIP_PACK_UPDATE=1."
        ;;
    esac
}

# -L: a mod can be a symlink, and so can the mods folder.
list_mods() {
    [ ! -d mods ] || find -L mods -type f -name '*.jar' -exec sha256sum {} + | sort
}

half_installed() {
    [ -f "$mods_before" ] && [ "$(list_mods)" != "$(cat "$mods_before")" ]
}

# For mods that are as they were before the install. Without this, the next install would take a mod
# that the operator adds from now on for one that the failed install added.
forget_failed_install() {
    rm -f "$mods_before_run" "$mods_before"
}

installed_mods_file() {
    if [ -e "$installed_mods" ]; then echo "$installed_mods"; else echo "$first_installed_mods"; fi
}

# The checksums of the mods that packwiz-installer put there, leaving out any that are gone.
# It writes its file only when an install succeeds.
pack_mods() {
    file=$(installed_mods_file)
    [ -f "$file" ] || return 0
    python3 -I -c '
import json, sys
for file in json.load(open(sys.argv[1], encoding="utf-8")).get("cachedFiles", {}).values():
    if (file.get("cachedLocation") or "").endswith(".jar"):
        print(file["cachedLocation"])' "$file" |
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

download() {
    curl -fsSL --retry 3 --connect-timeout 10 --max-time 300 -o "$1" "$2"
}

# Makes sure that a tool is the pinned build, and downloads it if it is missing or different.
fetch() {
    name=${1##*/}
    has_sha256 "$tools/$name" "$2" && return
    say "Downloading $name"
    mkdir -p "$tools"
    download "$tools/$name" "$1" || stop "could not download $name from $1"
    has_sha256 "$tools/$name" "$2" || stop "$name from $1 has the wrong SHA-256"
}

# Versions are passed around as one string, with Minecraft first, such as "26.4 0.20.1".
describe() {
    echo "Minecraft ${1% *}, Fabric loader ${1#* }"
}

server_folder() {
    echo "$servers/${1% *}-${1#* }"
}

is_complete_server() {
    [ -f "$1/fabric-server-launch.jar" ] && [ -f "$1/server.jar" ]
}

# The versions of the server that the script installed and switched to, or nothing.
installed_server() {
    [ -f "$current_server" ] || return 0
    versions=$(cat "$current_server")
    ! is_complete_server "$(server_folder "$versions")" || echo "$versions"
}

# The versions that the installed mods were made for, or nothing if the record is missing or unreadable.
# The pattern accepts the same versions as pack_versions.
recorded_versions() {
    [ -f "$mods_versions" ] || return 0
    grep -xE '[0-9]+(\.[0-9]+)+ [0-9]+(\.[0-9]+)+([-+][0-9A-Za-z.+-]+)?' "$mods_versions" || true
}

# Why the installed mods cannot start without a mix of releases or a converted world, or nothing if
# they can. Their loader version can differ from the installed one, and the server can be missing,
# because start_installed_mods installs both.
installed_mods_problem() {
    recorded=$(recorded_versions)
    versions=$(installed_server)
    if half_installed; then
        echo "$unfinished"
    elif ! has_installed_pack; then
        echo "$no_mods"
    elif [ -z "$recorded" ]; then
        echo "$no_record"
    elif [ -n "$versions" ] && [ "${versions% *}" != "${recorded% *}" ]; then
        echo "$other_minecraft"
    fi
}

# Replaces a file in one step, so that an interruption cannot leave half of it.
write_file() {
    [ ! -f "$1" ] || [ "$(cat "$1")" != "$2" ] || return 0
    { printf '%s\n' "$2" >"$1.new" && mv -f "$1.new" "$1"; } || stop "could not write $1"
}

# What a server JAR says about itself: the first word of a value in its version.json. Fails if there is none.
jar_value() {
    python3 -I -c '
import json, sys, zipfile
print(str(json.loads(zipfile.ZipFile(sys.argv[1]).read("version.json"))[sys.argv[2]]).split()[0])' "$1" "$2" 2>/dev/null
}

# The Minecraft version of a server JAR, or "unknown".
jar_minecraft() {
    jar_value "$1" id || echo unknown
}

# The versions that pack.toml names. One that is missing or has another form is "unknown".
# The forms are the same as in recorded_versions, or the script could not read its own record.
pack_versions() {
    python3 -I -c '
import re, sys, tomllib
try:
    versions = dict(tomllib.load(open(sys.argv[1], "rb"))["versions"])
except (ValueError, KeyError, TypeError):
    versions = {}
number = r"[0-9]+(\.[0-9]+)+"
forms = {"minecraft": number, "fabric": number + r"([-+][0-9A-Za-z.+-]+)?"}
found = [str(versions.get(name)) for name in forms]
print(*(v if re.fullmatch(form, v) else "unknown" for v, form in zip(found, forms.values())))' "$checked_pack"
}

# The versions that run here now, or nothing on a new server. If the installed server is missing, the
# record of the mods comes before a server.jar, which can be older than the world.
running_versions() {
    versions=$(installed_server)
    if [ -n "$versions" ]; then
        echo "$versions"
    elif [ -e "$mods_versions" ]; then
        versions=$(recorded_versions)
        echo "${versions:-unknown unknown}"
    elif [ -e server.jar ]; then
        # The operator installed this server by hand.
        echo "$(jar_minecraft server.jar) unknown"
    elif [ -e fabric-server-launch.jar ]; then
        echo "unknown unknown"
    elif [ -e "$installed_mods" ]; then
        echo "unknown unknown"
    fi
}

# How the second Minecraft version compares with the first: older, same, newer or unknown.
compare_minecraft() {
    python3 -I -c '
import re, sys
if not all(re.fullmatch(r"[0-9]+(\.[0-9]+)+", version) for version in sys.argv[1:]):
    sys.exit(print("unknown"))
installed, released = ([int(part) for part in version.split(".")] for version in sys.argv[1:])
print("same" if released == installed else "newer" if released > installed else "older")' "$1" "$2"
}

# Replaces this script with the installed server.
start_server() {
    versions=$(installed_server)
    folder=$(server_folder "$versions")
    say "Starting $(describe "$versions")"
    # The two properties make the server use only its own folder, whatever other server files are in
    # the current one: gameJarPath is the Minecraft JAR, and bundlerRepoDir is where it unpacks its
    # libraries. They come last, so that JAVA_OPTIONS cannot change them.
    # exec: the server replaces this script, so it gets the console and any signals directly.
    # shellcheck disable=SC2086 # JAVA_OPTIONS holds several options.
    exec java ${JAVA_OPTIONS:--Xms4G -Xmx4G} \
        "-Dfabric.gameJarPath=$folder/server.jar" "-DbundlerRepoDir=$folder" \
        -jar "$folder/fabric-server-launch.jar" nogui
}

# Without explain, because its advice to set SKIP_PACK_UPDATE would not help.
wait_for_java() {
    say "Server not started: Java is too old for the installed release."
    wait_for_operator
}

# Starts the installed mods with the versions they were made for. Installs that server if it is not
# there. The next install deletes the other servers.
start_installed_mods() {
    forget_failed_install
    recorded=$(recorded_versions)
    install_server "$recorded"
    java_fits "$recorded" || wait_for_java
    write_file "$current_server" "$recorded"
    start_server
}

# For a release that must wait: starts the installed one. If it cannot start, waits for the operator.
start_installed_release() {
    [ -z "$(installed_mods_problem)" ] || explain_and_wait "$1"
    say "Starting the installed release, because $1"
    start_installed_mods
}

# Whether the pack can be installed on the server that runs here now. If not, the pack waits for
# approval, and this says how to approve it. Waits for the operator if an approval would not help.
check_versions() {
    running=$(running_versions)
    case $1 in
    *unknown*) change=unreadable ;;
    *)
        [ -n "$running" ] || return 0
        change=$(compare_minecraft "${running% *}" "${1% *}")
        ;;
    esac
    [ "$change" != same ] || return 0
    if [ -n "$running" ]; then
        say "Installed: $(describe "$running")"
    else
        say "Installed: no server"
    fi
    say "Released pack: $(describe "$1")"
    case $change in
    unreadable) explain_and_wait "a version could not be read, so nothing was changed." \
            "The pack needs a new release with valid versions." ;;
    older) explain_and_wait "the pack has an older Minecraft version, so nothing was changed." \
            "The pack needs a new release with Minecraft ${running% *} or newer." ;;
    esac
    [ "$change" = newer ] ||
        say "The installed Minecraft version is unknown. Do not approve a version older than the world's."
    if [ "${ALLOW_MINECRAFT:-}" = "${1% *}" ]; then
        say "ALLOW_MINECRAFT approves Minecraft ${1% *}, so the script installs it"
        return 0
    fi
    say "A Minecraft upgrade converts the world, and only a backup can undo that. Back up the world first."
    say "Then approve the upgrade with this setting, under environment in config.yml, and start again:"
    say "  ALLOW_MINECRAFT: \"${1% *}\""
    return 1
}

# Installs a server next to the one that runs here now, unless it is already there.
install_server() {
    folder=$(server_folder "$1")
    ! is_complete_server "$folder" || return 0
    fetch "$fabric_installer" 61e035bf7bf70153e127440ce34de47c9036f0a2d0c65d1529454bd35ceefe4f
    say "Installing $(describe "$1")"
    rm -rf "$incomplete_server"
    mkdir -p "$incomplete_server"
    java -jar "$tools/${fabric_installer##*/}" server -dir "$incomplete_server" \
        -mcversion "${1% *}" -loader "${1#* }" -downloadMinecraft </dev/null ||
        stop "could not install the server. The reason is in the lines above."
    [ "$(jar_minecraft "$incomplete_server/server.jar")" = "${1% *}" ] ||
        stop "the Fabric installer did not install Minecraft ${1% *}"
    rm -rf "$folder"
    mv "$incomplete_server" "$folder"
}

# The Java version that a server JAR needs, or nothing if it does not state one.
needed_java() {
    jar_value "$1" java_version || true
}

# The installed Java version, such as 25. Java 8 calls itself 1.8.
installed_java() {
    java -XshowSettings:properties -version 2>&1 |
        sed -n 's/^ *java\.specification\.version = \(1\.\)\{0,1\}\([0-9][0-9]*\).*/\2/p'
}

# Whether Java is new enough for a server in its folder. If not, it says what to do.
java_fits() {
    needed=$(needed_java "$(server_folder "$1")/server.jar")
    installed=$(installed_java)
    if [ -n "$needed" ] && [ -n "$installed" ] && [ "$installed" -ge "$needed" ]; then
        return 0
    fi
    say "Minecraft ${1% *} needs Java ${needed:-unknown} or newer, but Java ${installed:-unknown} is installed."
    say "Change the Docker image to one with Java ${needed:-unknown} or newer, then start again."
    return 1
}

# An interruption can leave an old server half deleted, so it must not keep its name.
delete_old_servers() {
    rm -rf "$incomplete_server"
    for folder in "$servers"/*/; do
        [ "${folder%/}" != "$(server_folder "$1")" ] || continue
        { mv "$folder" "$incomplete_server" && rm -rf "$incomplete_server"; } ||
            say "Could not delete the old server in $folder"
    done
}

# Runs a command with the URL of the checked pack.toml added. packwiz-installer reads pack.toml
# itself, so a release that goes live now could otherwise replace the one that was checked.
# The other files come from PACK_URL. If they are from a newer release, their hashes are wrong.
with_checked_pack() {
    python3 -I -c '
import http.server, subprocess, sys, threading, urllib.parse
pack_file, pack_url, *command = sys.argv[1:]
pack = open(pack_file, "rb").read()
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/pack.toml":
            self.send_response(200)
            self.send_header("Content-Length", str(len(pack)))
            self.end_headers()
            self.wfile.write(pack)
        else:
            self.send_response(302)
            self.send_header("Location", urllib.parse.urljoin(pack_url, "." + self.path))
            self.send_header("Content-Length", "0")
            self.end_headers()
    def log_message(self, *args):
        pass
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/pack.toml"
sys.exit(1 if subprocess.run([*command, url]).returncode else 0)' "$checked_pack" "$PACK_URL" "$@"
}

# The mods that left the pack but are still there. The checksum tells them from a mod that the
# operator added under the same name.
leftover_mods() {
    current=$(pack_mods)
    grep -vxF -e "$current" "$pack_mods_before" | while read -r sum file; do
        ! has_sha256 "$file" "$sum" || printf '%s\n' "$file"
    done
}

# If packwiz-installer does not finish, it forgets the mods that it added, and a later release would
# leave them there. So add them to the list of mods to remove if they are not in the pack. If the
# script was killed, the list can also get mods that the operator added or restored since then.
remember_added_mods() {
    [ -f "$mods_before_run" ] || return 0
    list_mods | grep -vxF -f "$mods_before_run" >>"$pack_mods_before" || true
    rm -f "$mods_before_run"
}

# Takes the mods that left the pack out of the mods folder, without replacing one from an earlier time.
remove_leftover_mods() {
    leftover_mods | while IFS= read -r file; do
        target=$removed_mods/${file##*/}
        [ ! -e "$target" ] || target=$removed_mods/$(sha256sum <"$file" | cut -c 1-12)-${file##*/}
        mkdir -p "$removed_mods"
        ! mv -f "$file" "$target" ||
            say "Moved $file to $target, because it is not in the pack. If it is your own mod, move it back."
    done
}

install_pack() {
    [ -n "${PACK_URL:-}" ] || stop "PACK_URL is not set"
    # Keep these the same as in scripts/tools.py.
    fetch "$github/packwiz-installer/releases/download/v0.5.14/packwiz-installer.jar" \
        c9f646908d340d84773948a9a7d98bc1dae250d35e1016dc6e2b8459760b5598
    fetch "$github/packwiz-installer-bootstrap/releases/download/v0.0.3/packwiz-installer-bootstrap.jar" \
        a8fbb24dc604278e97f4688e82d3d91a318b98efc08d5dbfcbcbcab6443d116c
    say "Installing the pack from $PACK_URL"
    download "$checked_pack" "$PACK_URL" ||
        stop "could not install the pack, because its pack.toml could not be downloaded"
    pack=$(pack_versions)
    check_versions "$pack" ||
        start_installed_release "Minecraft ${pack% *} is not approved, so nothing was changed"
    install_server "$pack"
    # If Java is too old, the new server stays in its folder, so that later starts do not download it.
    java_fits "$pack" || {
        # The same Minecraft version needs the same Java, so the installed release cannot start either.
        [ "${running% *}" != "${pack% *}" ] || wait_for_java
        start_installed_release "Java is too old for Minecraft ${pack% *}, so no mods were changed"
    }
    # A record that is already there is from an earlier failure, when the mods were last complete.
    [ -f "$mods_before" ] || {
        forget_failed_install
        list_mods >"$mods_before"
    }
    # Does something only if the script was killed while packwiz-installer ran.
    remember_added_mods
    # Add to the list from an earlier failure, which can hold mods that packwiz.json has forgotten.
    pack_mods >>"$pack_mods_before"
    sort -u -o "$pack_mods_before" "$pack_mods_before"
    list_mods >"$mods_before_run.new"
    mv -f "$mods_before_run.new" "$mods_before_run"
    # The installer must not read the console commands meant for the server.
    with_checked_pack java -jar "$tools/packwiz-installer-bootstrap.jar" \
        --bootstrap-no-update --bootstrap-main-jar "$tools/packwiz-installer.jar" \
        --no-gui --side server --meta-file "$(installed_mods_file)" </dev/null || {
        remember_added_mods
        stop "could not install the pack. The reason is in the lines above."
    }
    rm -f "$mods_before_run"
    # The installer only warns when it cannot delete a mod that left the pack, and then forgets it.
    remove_leftover_mods
    remaining=$(leftover_mods)
    [ -z "$remaining" ] || stop "the pack no longer has these mods, but the script could not move them:" "$remaining"
    # Until mods_before is gone, SKIP_PACK_UPDATE refuses changed mods. Until both files below
    # name the new versions, it refuses unchanged ones too.
    mkdir -p mods
    write_file "$mods_versions" "$pack"
    write_file "$current_server" "$pack"
    [ -e "$installed_mods" ] || mv -f "$first_installed_mods" "$installed_mods" ||
        stop "could not write $installed_mods"
    rm -f "$first_installed_mods"
    rm -f "$mods_before" "$pack_mods_before"
    delete_old_servers "$pack"
}

if [ -n "${SERVER_JAR:-}" ]; then
    say "Server not started: the SERVER_JAR setting no longer exists, because the script installs the server itself."
    say "Remove SERVER_JAR from config.yml and from the container's environment variables."
    exit 1
fi

if [ "${SKIP_PACK_UPDATE:-}" = 1 ]; then
    problem=$(installed_mods_problem)
    [ -z "$problem" ] || explain_and_wait "SKIP_PACK_UPDATE is 1, but $problem"
    say "SKIP_PACK_UPDATE is 1, so the pack is not updated"
    start_installed_mods
fi

install_pack
start_server
