# Servers check their Minecraft and loader versions, but do not install them

A Release can need another Minecraft or Fabric loader version than SMP or CMP has, and any restart would then install its mods on the wrong versions. The start script therefore compares the versions before it changes any mods. If they are not exactly the same, or it cannot read the installed ones, it does not start Minecraft: it shows what to install and waits until an operator stops it, installs the versions by hand and starts the server again. The two servers change version only a few times a year, so a small script is worth more than an automatic upgrade.

## Considered Options

- **Install the versions automatically, with approval for a Minecraft upgrade** (#39): the start script grew from 129 to 542 lines.
- **Wait, then start automatically when the versions match** (#50): also too much code. Most of it was there to resume safely while an operator could still be working on the server.
- **Exit with an error:** Docker restarts the container again and again, and the operator needs it running to install the versions.

## Consequences

- After such a Release, SMP or CMP stays down from its next restart, even after a crash, until an operator acts. `SKIP_PACK_UPDATE` still starts the installed mods, without comparing versions.
- GitHub Pages can serve the old and the new Release side by side for about 10 minutes. The start script therefore gives packwiz-installer the same `pack.toml` that it checked, through a small local web server, instead of letting it download another copy. This is worth the extra code, because the wrong mods could otherwise start on the real world. In those minutes a start can still use the old Release, or fail. If it fails after it changed some mods, the server stays down until an install finishes.
