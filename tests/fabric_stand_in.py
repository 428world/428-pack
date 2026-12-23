"""Stands in for the Fabric installer and for the server it installs, so that the tests download no Minecraft.

It does what Fabric installer 1.1.2 and Fabric loader 0.20.1 were seen to do:

- The installer needs an existing folder. If it cannot download Minecraft, it exits with 1 and leaves
  the libraries and fabric-server-launch.jar behind, but no server.jar.
- The server runs the Minecraft JAR that the system property fabric.gameJarPath names. Without the
  property, it runs server.jar in the current folder. It exits with 1 if Java is too old for that JAR.

If OFFLINE_FILE exists, downloads fail. Each download adds a line to DOWNLOADS_FILE. The Minecraft JAR
says that it needs the Java version in NEEDED_JAVA, or 25. The installed one is in INSTALLED_JAVA, or 25.
"""

import json
import os
import sys
import zipfile
from pathlib import Path


def write_server(folder: Path, minecraft: str, loader: str) -> None:
    write_launcher(folder, loader)
    version = {"id": minecraft, "java_version": int(os.environ.get("NEEDED_JAVA", "25"))}
    with zipfile.ZipFile(folder / "server.jar", "w") as jar:
        jar.writestr("version.json", json.dumps(version))


def write_launcher(folder: Path, loader: str) -> None:
    (folder / "libraries").mkdir(exist_ok=True)
    with zipfile.ZipFile(folder / "fabric-server-launch.jar", "w") as jar:
        jar.writestr("loader", loader)


def install(arguments: list[str]) -> int:
    options = dict(zip(arguments[::2], arguments[1::2]))
    folder = Path(options["-dir"])
    if not folder.is_dir():
        print(f"Server directory not found at {folder} or not a directory")
        return 1
    with open(os.environ["DOWNLOADS_FILE"], "a") as downloads:
        downloads.write(f"{options['-mcversion']} {options['-loader']}\n")
    if Path(os.environ["OFFLINE_FILE"]).exists():
        write_launcher(folder, options["-loader"])
        print("Failed to install Server")
        return 1
    write_server(folder, options["-mcversion"], options["-loader"])
    print("Done, start server by running fabric-server-launch.jar")
    return 0


def serve(java_options: list[str], launcher: str, arguments: list[str]) -> int:
    properties = dict(option[2:].split("=", 1) for option in java_options if "=" in option)
    with zipfile.ZipFile(launcher) as jar:
        loader = jar.read("loader").decode()
    with zipfile.ZipFile(properties.get("fabric.gameJarPath", "server.jar")) as jar:
        version = json.loads(jar.read("version.json"))
    if int(os.environ.get("INSTALLED_JAVA", "25").removeprefix("1.")) < version["java_version"]:
        print("java.lang.UnsupportedClassVersionError", flush=True)
        return 1
    minecraft = version["id"]
    print(f"server started: Minecraft {minecraft}, loader {loader}", flush=True)
    print(f"java options: {' '.join(java_options)}", flush=True)
    print(f"server arguments: {' '.join(arguments)}", flush=True)
    for line in sys.stdin:
        print(f"console: {line}", end="", flush=True)
        if line == "stop\n":
            return 0
    return 3


if __name__ == "__main__":
    position = sys.argv.index("-jar")
    jar, rest = sys.argv[position + 1], sys.argv[position + 2 :]
    if Path(jar).name.startswith("fabric-installer"):
        assert rest[0] == "server" and rest[-1] == "-downloadMinecraft", rest
        sys.exit(install(rest[1:-1]))
    sys.exit(serve(sys.argv[1:position], jar, rest))
