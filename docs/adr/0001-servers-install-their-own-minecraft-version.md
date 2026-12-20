# Servers install their own Minecraft version, but a Minecraft upgrade waits for approval

SMP and CMP install the Minecraft and Fabric loader versions that the released pack names, so that the mods and the server cannot stop matching. A loader change installs by itself. A Minecraft upgrade converts the world and cannot be undone without a backup, and any restart can trigger an install, even one after a crash. So the start script upgrades Minecraft only after an operator approves that exact version on that server. Until then the server keeps running the release it has.

## Considered Options

- **Only detect a mismatch and refuse to start**: the first proposal in [#11](https://github.com/428world/428-pack/issues/11). Every version change would still need manual work, and a crash after a release would become an outage.
- **Upgrade Minecraft without approval**: a crash at night could convert a world before anyone made a backup.
- **Let the script back up the world**: it would need to know where the worlds are and manage disk space. The approval means that the operator has a backup.
- **Read the version from the world itself**: more code in the script. It compares the released pack with the installed server instead.

## Consequences

- After a release with a new Minecraft version, a server can stay on the old release until it is approved. SMP and CMP can be on different versions in the meantime.
- A release never moves a server to an older Minecraft version. To go back, an operator restores a backup and deletes the installed server. The script then installs the versions that the restored mods were made for.
- The script does not notice a world from another version. If an operator restores only an older world on an upgraded server, the next start converts it again.
