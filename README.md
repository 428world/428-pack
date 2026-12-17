# 428 Pack

The mod packs for the 428 Minecraft network, defined with [packwiz](https://packwiz.infra.link). All packs use Fabric and the same Minecraft version. See [GLOSSARY.md](GLOSSARY.md) for the terms used here.

| Pack | Folder | Used by |
|---|---|---|
| Client | `packs/client` | Members, on both SMP and CMP |
| SMP | `packs/smp` | The 428 survival server |
| CMP | `packs/cmp` | The 428 creative server |

Each mod is a small text file in its pack's `mods` folder. The file links to the official download, so this repo contains no mod JARs.

## Installing the Client pack

The Client pack has the mods recommended for playing on SMP and CMP. **It is not required.** You can join both servers with an unmodified Minecraft client.

Download the file for your launcher from the [latest release](https://github.com/428world/428-pack/releases/latest):

| Launcher | File | Mod updates |
|---|---|---|
| [Prism Launcher](https://prismlauncher.org) | `428-client-prism.zip` | At each launch |
| [Modrinth app](https://modrinth.com/app) | `428-client-<version>.mrpack` | By hand, for each release |

The pack includes [Axiom](https://modrinth.com/mod/axiom), which has its own license. **Read the [Axiom EULA](https://axiom.moulberry.com/eula) before you install the pack.** Installing Axiom means that you agree to it.

### Prism Launcher

1. Select **Add Instance**, then **Import**.
2. Choose `428-client-prism.zip`. Do not unzip it. Give the instance any name you like.
3. Launch the instance. It downloads the mods before the game starts, so the first launch takes longer.

You only import the instance once. At each launch it installs the latest release, and removes mods that are no longer in the pack. It leaves your settings, keybinds and any mods you added yourself alone.

**When the Minecraft or loader version changes**, a window lists the old and new versions. Select **Update**. The new versions only apply from the next launch, so this launch can stop with an error about mods. If it does, launch the instance again.

Do not select **Continue anyways**. It installs the new mods but keeps the old Minecraft or loader version, so the game may not start. The window appears again at the next launch.

If the update fails, for example because you are offline, select **Continue without updating** to play with the mods you already have.

### Modrinth app

1. Create a new instance and choose to add a modpack from a file.
2. Choose the `.mrpack` file.
3. Launch the instance.

**The Modrinth app does not update the pack.** For each new release, download the new `.mrpack` and import it in the same way. To hear about releases, select **Watch > Custom > Releases** on this repo's GitHub page.

Each import makes a new instance. To keep your settings and keybinds, copy `options.txt` and the `config` folder from the old instance's folder to the new one before you launch it. Copy the `saves` folder too if you have singleplayer worlds. Delete the old instance only when the new one works.

## Maintaining the packs

### Install the tools

You need:

- [Go](https://go.dev/dl/), to install packwiz
- Python 3.11 or later, Java 8 or later, and `curl`, to run the check

packwiz has no tagged releases, so install the same commit that CI uses:

```sh
go install github.com/packwiz/packwiz@170b22d785959dda5876b54b7f16e1b807a57fb6
```

Go puts the command in `$(go env GOPATH)/bin`. Add that folder to your `PATH`, or set `PACKWIZ` to the full path of the command when you run the check.

### Stable builds only

Only add builds that their authors mark as releases. Never add an alpha, beta or release candidate, because it could damage worlds or break members' games.

**packwiz does not follow this rule.** Both `add` and `update` choose the newest build, whatever its type. Check the build on the mod's Modrinth page or GitHub release each time. On Modrinth, choose the exact build by its version ID, which is shown on the version's page.

### Add a mod

Run packwiz commands inside the pack's folder:

```sh
cd packs/smp
packwiz modrinth add --project-id <slug> --version-id <version ID>
```

packwiz offers to add any missing dependencies. It picks their newest builds, so check those too.

Use Modrinth when the mod is there. 428 Carpet comes from its GitHub release:

```sh
packwiz github add 428world/428-carpet
```

Then add the mod's ID to the pack's expected list, such as `expected/smp.toml`. The ID is the `id` in the JAR's `fabric.mod.json`. If you do not know it, run the check: it names the extra mod.

### Update a mod

For a Modrinth mod, run the `add` command again with the new version ID. It replaces the old build.

For 428 Carpet, run `packwiz update 428-carpet`. It only looks at releases made from the branch recorded in the mod's file, so run `packwiz github add` again when 428 Carpet moves to a new branch.

### Client mods to update together

Some client mods only work with certain versions of each other. Update each group in one pull request:

- **Sodium, Sodium Extra, Reese's Sodium Options and Iris.** Sodium Extra and Reese's Sodium Options each require one exact Sodium version. Wait until both have a stable build for the new Sodium, and check which Sodium version the Iris build requires.
- **MaLiLib, Litematica, MiniHUD, Tweakeroo and Item Scroller.** The last four accept only a narrow range of MaLiLib versions. Syncmatica also rejects old MaLiLib and Litematica builds, so check it too.

The check does not compare these version requirements. Read them in the `depends` and `breaks` parts of each JAR's `fabric.mod.json`, or start the game with the pack installed.

### Keep shared mods the same

A mod that is in several packs must be the same build in each. When you update a shared mod, update it in every pack that has it, in the same pull request. The check fails if a build differs, and names the mod and the packs.

All packs must also have the same `version`, and the same Minecraft and loader versions, in their `pack.toml`.

### Remove a mod

```sh
packwiz remove <name>
```

The name is the mod's file name without `.pw.toml`. Remove the mod's ID from the expected list too.

### Check your changes

From the root of the repo, run:

```sh
python3 scripts/check.py
```

This builds the site that servers download from, installs each pack from it with the real packwiz-installer, and compares the installed mods with the expected list. It fails if a mod is missing or extra, a shared mod or a version differs between packs, a download fails, a hash is wrong, or an index is out of date. It does not launch Minecraft.

A mod with the wrong side also counts as extra, because packwiz-installer skips it. The `side` in its file must be `both` or the side the pack is installed for.

If you edit a pack file by hand, run `packwiz refresh` in the pack's folder to update its index.

The same command runs on every pull request. Neither a pull request nor a merge publishes anything.

### Export the Client pack

The check also exports the Client pack in the two forms that members download:

- **An `.mrpack`**, for the Modrinth app. The check fails if it leaves out a mod, or contains a file instead of a link to its download.
- **A Prism Launcher instance**. It contains no mods, only a command that installs them before each launch. The check runs that command against the site it built. It fails if the installed mods are not the expected ones, or if the instance has the wrong pack URL, Minecraft version or loader version.

The check deletes both files. To keep them, for example to try them in a launcher:

```sh
python3 scripts/build_site.py site
python3 scripts/export_client.py site export
```

`site` must be empty or missing. Git ignores `site` and `export`.

The Prism instance uses the released pack's URL, so before the first release it has nothing to install.

### Update packwiz-installer

Members run packwiz-installer and its bootstrap at every launch, so both are pinned by version and SHA-256 in `scripts/tools.py`, and both are in the Prism instance. The instance never downloads a newer one by itself. Members who already have an instance keep its version until they import the instance again.

If you change a version, update `licenses/packwiz.txt` too. It goes in the instance because the licenses require their notices to be included.

### Add a pack

1. Create `packs/<pack>` and run `packwiz init` in it.
2. Add its mods.
3. Add `expected/<pack>.toml` with the side to install (`client` or `server`) and the mod IDs.

The check finds the pack by itself. Keep anything that is not pack content out of `packs`, because packwiz indexes every file it finds there.

## Releasing the packs

Members and servers only get a change when it is released. All packs share one version and are released together by pushing a tag. Merging to `main` publishes nothing.

### Choose the version

A tag has the form `v<version>+<Minecraft version>`, such as `v1.0.0+26.4`.

| Part | Raise it when | Example |
|---|---|---|
| Patch | Mods were only updated | `v1.0.0+26.4` to `v1.0.1+26.4` |
| Minor | A mod was added or removed | `v1.0.1+26.4` to `v1.1.0+26.4` |
| Major | The Minecraft version changed | `v1.1.0+26.4` to `v2.0.0+26.5` |

If several apply, raise the highest part only and set the lower parts to 0.

### Release

1. In a pull request, set the new `version` in every `packs/<pack>/pack.toml`. Merge it.
2. Update your copy of `main`, then check the tag and read the release notes. This publishes nothing:

   ```sh
   git switch main
   git pull --tags
   python3 scripts/release.py v1.1.0+26.4 --released v1.0.0+26.4
   ```

   After `--released`, put the tag of the latest GitHub Release. Leave the option out for the first release.
3. Push the tag:

   ```sh
   git tag v1.1.0+26.4
   git push origin v1.1.0+26.4
   ```

The release workflow checks the tag, runs the full check, publishes the site it checked, and creates the GitHub Release with the two Client pack files. The notes flag any change of Minecraft or loader version.

The workflow stops before it publishes anything if:

- The tag has the wrong form, or disagrees with the version or Minecraft version of any pack.
- The packs use different loader versions.
- The tag is not newer than every earlier release.
- The check fails.

Fix the problem in a pull request, then release it under the next version. If only publishing failed, for example during a GitHub outage, re-run the failed jobs.

To undo a release, release the older mods under a new, higher version. Do not re-run the workflow of an older release.

### Pack URLs

Each pack has one URL, which always serves the latest release:

```
https://428world.github.io/428-pack/<pack>/pack.toml
```

For example, the SMP pack is at `https://428world.github.io/428-pack/smp/pack.toml`. `<pack>` is the pack's folder name, so renaming the folder breaks every install that uses the URL. GitHub can take about 10 minutes to serve a new release everywhere.

### Set up GitHub Pages once

A repo admin does this before the first release:

1. In **Settings > Pages**, set **Source** to **GitHub Actions**.
2. In **Settings > Environments > github-pages**, under **Deployment branches and tags**, add a tag rule for `v*`. By default only `main` can publish the site, so a release would fail.

## Running SMP and CMP

SMP and CMP run in the Docker image `mcdreforged/mcdreforged-temurin:2.16.3-jdk25-extra`. MCDReforged runs [`server/start.sh`](server/start.sh) each time it starts the server. The script installs the latest release of the server's pack, then starts Fabric. It adds missing mods, updates changed ones and deletes mods that the pack no longer has. If nothing changed, it downloads no mods.

> [!WARNING]
> Any server start can change mods, including a restart after a crash or a reboot. Make automatic backups of the world, for example with an MCDReforged backup plugin, and keep copies outside the server's disk.

The commands below run inside the container, in the server folder: `/mcdr/server`, unless you changed `working_directory` in MCDReforged's `config.yml`.

### Switch a server to its pack

Do this once for SMP and once for CMP.

1. Stop the server and **back up the world**.
2. Move every mod JAR out of the mods folder. packwiz-installer never removes a mod that it did not install, so a leftover mod would be there twice.

   ```sh
   mkdir mods-before-pack
   mv mods/*.jar mods-before-pack/
   ```

3. [Install the Fabric server](#install-the-fabric-server).
4. Download the start script, using the tag of the latest release:

   ```sh
   curl -fLO https://raw.githubusercontent.com/428world/428-pack/v1.0.0+26.4/server/start.sh
   ```

   A pack update does not update this script. Download it again if a later release changes it.
5. In MCDReforged's `config.yml`, set the start command and these settings. Use `smp` or `cmp` in the URL:

   ```yaml
   start_command: sh start.sh

   environment:
     PACK_URL: https://428world.github.io/428-pack/smp/pack.toml
     JAVA_OPTIONS: -Xms4G -Xmx8G
   ```

   `JAVA_OPTIONS` sets the server's memory and any other Java options. Without it, the server gets 4 GB. The comments in the script list every setting. You can also set them as environment variables of the container, but `config.yml` wins if a setting is in both.
6. [Supply the Velocity forwarding secret](#supply-the-velocity-forwarding-secret).
7. Start the server. On a new server, Minecraft stops the first time and asks you to accept [its EULA](https://aka.ms/MinecraftEULA). Read it, and accept it yourself in `eula.txt`.

### Install the Fabric server

The pack does not install Minecraft or Fabric. Install exactly the versions under `[versions]` in the pack's `pack.toml`, which are also in the release notes. For Minecraft 26.4 and Fabric loader 0.20.1:

```sh
curl -fLO https://maven.fabricmc.net/net/fabricmc/fabric-installer/1.1.2/fabric-installer-1.1.2.jar
java -jar fabric-installer-1.1.2.jar server -mcversion 26.4 -loader 0.20.1 -downloadMinecraft
```

This creates `fabric-server-launch.jar`, which the start script runs, and `server.jar`. It does not touch the world or the mods.

**When a release changes the Minecraft or loader version, do this by hand before you restart the server.** The release notes flag such a release. Stop the server, back up the world, run the installer with the new versions, then start the server. Until you are ready, set [`SKIP_PACK_UPDATE`](#if-the-server-does-not-start): any restart without it, even after a crash, would install mods made for the new versions.

### Supply the Velocity forwarding secret

FabricProxy-Lite needs the same forwarding secret as the Velocity proxy. Never commit it or put it in a pack. Set one of these as an environment variable of the container:

- `FABRIC_PROXY_SECRET_FILE`: the path, inside the container, of a file that contains only the secret. Mount the file read-only. The file must not end with a line break, because FabricProxy-Lite would treat it as part of the secret. `printf %s '<secret>'` writes none, but `echo` and most editors do.
- `FABRIC_PROXY_SECRET`: the secret itself. Anyone who can inspect the container can read it.

If both are set, the file wins. Either one overrides `secret` in `config/FabricProxy-Lite.toml`.

### If the server does not start

If the pack cannot be installed, the script does not start the server. The MCDReforged console shows the reason, then `[start.sh] Server not started`. MCDReforged then exits, and so does the container, so read the console with `docker logs <container>`. If the container's restart policy is `always` or `unless-stopped`, Docker keeps trying until the pack can be installed.

To start without updating, for example during a GitHub outage, add this to `environment` in `config.yml`, then start the container:

```yaml
  SKIP_PACK_UPDATE: "1"
```

The server starts with the mods that are already in the mods folder. Remove the setting after the outage, or the server never updates again.

If the failed start had already downloaded or deleted some mods, the folder holds a mix of two releases. The console shows each one as `Downloaded` or `Deleted`. In that case, restore `mods` and `packwiz.json` from a backup before you skip the update.

## Mods waiting for a stable build

Add each mod to the packs shown once it has a stable build for the packs' Minecraft version.

| Mod | Client | SMP | CMP | 26.4 build on 2026-12-17 |
|---|---|---|---|---|
| [Peek](https://modrinth.com/mod/peek) | Yes | Yes | Yes | Beta |
| [ScalableLux](https://modrinth.com/mod/scalablelux) | Yes | Yes | Yes | Alpha |
| [C2ME](https://modrinth.com/mod/c2me-fabric) | No | Yes | Yes | Alpha |
| [WorldEdit](https://modrinth.com/mod/worldedit) | No | No | Yes | Beta |
| [Mod Menu](https://modrinth.com/mod/modmenu) | Yes | No | No | Release candidate |
