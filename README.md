# 428 Pack

The mod packs for the 428 Minecraft network, defined with [packwiz](https://packwiz.infra.link). All packs use Fabric and the same Minecraft version. See [GLOSSARY.md](GLOSSARY.md) for the terms used here.

| Pack | Folder | Used by |
|---|---|---|
| Client | `packs/client` | Members, on both SMP and CMP |
| SMP | `packs/smp` | The 428 survival server |
| CMP | `packs/cmp` | The 428 creative server |

Each mod is a small text file in its pack's `mods` folder. The file links to the official download, so this repo contains no mod JARs.

> [!WARNING]
> **These packs are made for the private 428 Minecraft network. If you install or use them, you do so at your own risk.**
>
> - They come "as is", with no warranty and no promise of support. 428 and the contributors to this repo are not liable for any damage or loss that results from using them. See the [license](LICENSE).
> - The mods are made by third parties, under their own licenses. 428 does not audit their code.
> - Installs set up as described here download the latest release at each launch or server start, without asking first. Make backups of anything you want to keep.

## Installing the Client pack

The Client pack has the mods recommended for playing on SMP and CMP. **It is not required.** A vanilla client, which is an unmodified Minecraft client, can always join both.

Download the file for your launcher from the [latest release](https://github.com/428world/428-pack/releases/latest):

| Launcher | File | Mod updates |
|---|---|---|
| [Prism Launcher](https://prismlauncher.org) | `428-client-prism.zip` | At each launch |
| [Modrinth app](https://modrinth.com/app) | `428-client-modrinth.mrpack` | At each launch, after you [add a hook](#modrinth-app) |

The pack includes [Axiom](https://modrinth.com/mod/axiom), which has its own license. **Read the [Axiom EULA](https://axiom.moulberry.com/eula) before you install the pack.** Installing Axiom means that you agree to it.

### Prism Launcher

1. Select **Add Instance**, then **Import**.
2. Choose `428-client-prism.zip`. Do not unzip it. Give the instance any name you like.
3. Launch the instance. It downloads the mods before the game starts, so the first launch takes longer.

You only import the instance once. At each launch it installs the latest release, and removes mods that are no longer in the pack. It leaves your settings, keybinds and any mods you added yourself alone.

**When the Minecraft or loader version changes**, a window lists the old and new versions. Select **Update**. The new versions only apply from the next launch, so this launch can stop with an error about mods. If it does, launch the instance again.

Do not select **Continue anyways**. It installs the new mods but keeps the old Minecraft or loader version, so the game may not start. The window appears again at the next launch.

If the update fails, for example because you are offline, select **Continue without updating** to play with the mods you already have. If only some mods fail, a window lists them instead. Select **Cancel launch**, then launch again when the connection works. Continuing can start the game with a mix of old and new mods.

### Modrinth app

1. Select **Create new instance**, then **Upload a modpack**.
2. Choose `428-client-modrinth.mrpack`. If the app warns about unknown files, select **Install anyway**.
3. Open the instance. Select the gear icon (**Instance settings**) next to **Play**, then **Launch hooks**.
4. Select **Customize**, then paste this command under **Pre-launch**. Copy all of it, with the quotes. It is the same on Windows, macOS and Linux:

   ```
   "$INST_JAVA" -jar packwiz-installer-bootstrap.jar --bootstrap-no-update https://428world.github.io/428-pack/client/pack.toml
   ```

5. Launch the instance. The hook downloads the mods before the game starts, so the first launch takes longer.

**Without the hook, the game starts with no mods.** The file does not contain them. If your mods are missing, check steps 3 and 4.

You only import the file and add the hook once. At each launch the hook installs the latest release, and removes mods that are no longer in the pack. It leaves your settings, keybinds, worlds and any mods you added yourself alone.

If the update fails, for example because you are offline, a window appears. Select **Continue without updating** to play with the mods you already have. They can be older than the latest release. If only some mods fail, a window lists them instead. Select **Cancel launch**, then launch again when the connection works. Continuing can start the game with a mix of old and new mods.

**When the Minecraft or loader version changes**, the Modrinth app does not tell you, and the game may not start. The [release notes](https://github.com/428world/428-pack/releases) list both versions and say when they change. To change them in your instance:

1. Open **Instance settings > Installation**.
2. Select **Unlink modpack**, then **Unlink** to confirm. This keeps your hook, settings and worlds, and the hook still updates the mods. You only do this once per instance.
3. Select **Edit**, choose the Minecraft and Fabric versions from the release notes, then select **Save**.
4. Launch the instance again.

**If the game does not start, but your instance already has the versions in the release notes**, the notes for the newest release may not be public yet. Open the Client pack's [`pack.toml`](https://428world.github.io/428-pack/client/pack.toml). If your browser downloads it, open it in a text editor, such as Notepad. The versions under `[versions]` are the ones that the latest mods need. Use them in step 3.

#### If you have an instance from an older `.mrpack`

Older files have a version in their name, such as `428-client-1.2.0+26.4.mrpack`. Their instances do not update.

**Do not add the hook to the old instance.** The hook does not remove the mods that came with the old file, so you could get two builds of the same mod. Move to a new instance instead:

1. Import the new file and add the hook, as in steps 1 to 4 of [Modrinth app](#modrinth-app), but do not launch the new instance yet.
2. Copy `options.txt` and the `config` folder from the old instance's folder to the new one, to keep your settings and keybinds. Copy the `saves` folder too if you have singleplayer worlds. To find an instance's folder, right-click the instance and select **Open folder**. Do not copy the `mods` folder. If you added extra mods yourself, add them again in the new instance.
3. Launch the new instance. Delete the old one only when the new one works.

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

This builds the site that packs are downloaded from, installs each pack from it with the real packwiz-installer, and compares the installed mods with the expected list. It also runs the unit tests of the scripts. It fails if a mod is missing, extra or optional, a shared mod or a version differs between packs, a download fails, a hash is wrong, or an index is out of date. It does not launch Minecraft.

A mod with the wrong side also counts as extra, because packwiz-installer skips it. The `side` in its file must be `both` or the side the pack is installed for.

If you edit a pack file by hand, run `packwiz refresh` in the pack's folder to update its index.

The same command runs on every pull request and before each release is published. Neither a pull request nor a merge publishes anything.

### Export the Client pack

The check also exports the Client pack in the two forms that members download:

- **`428-client-modrinth.mrpack`**, for the Modrinth app. Members add the command themselves, as a hook, because an `.mrpack` cannot contain one.
- **`428-client-prism.zip`**, a Prism Launcher instance. It contains the command.

Neither contains mods or links to them. Both contain packwiz-installer, and the command runs it before each launch to install the mods. The check runs each command against the site it built. It fails if:

- The installed mods are not the expected ones.
- A file has the wrong Minecraft or loader version.
- The Prism instance has the wrong pack URL.
- The `.mrpack` links to or contains a mod.
- A file does not have the logo.
- The hook in [Modrinth app](#modrinth-app) is missing, or differs from `MODRINTH_HOOK` in `scripts/checks/export.py`. To change the hook, change both.

The check deletes both files. To keep them, for example to try them in a launcher:

```sh
python3 scripts/build_site.py site
python3 scripts/export_client.py site export
```

`site` must be empty or missing. Git ignores `site` and `export`.

The Prism instance and the hook both use the released pack's URL, so before the first release they have nothing to install. The `.mrpack` itself does not contain the URL.

### Change the logo

Both launchers show `assets/logo.png` as the instance's icon. It is a 512x512 export of `assets/logo.svg`, because the Modrinth app does not accept an SVG. To change the logo, replace both files.

Members who already have an instance keep its icon until they import the file again.

### Update packwiz-installer

Members run packwiz-installer and its bootstrap at every launch, so both are pinned by version and SHA-256, and both are in the two Client pack files. An instance never downloads a newer one by itself. Members who already have an instance keep its version until they import the file again.

To change a version, edit all of these in one pull request:

- `scripts/tools.py`: the URL and SHA-256 that the check and the two Client pack files use.
- `server/start.sh`: the same URL and SHA-256, for SMP and CMP. The check fails if they differ from `scripts/tools.py`. After the release, download the script again in [SMP and CMP](#running-smp-and-cmp), because installing a pack does not replace it.
- `licenses/packwiz.txt`: the license notices. They go in both files because the licenses require it.

### Update the Fabric installer

The start script runs the Fabric installer to install Minecraft and Fabric on SMP and CMP. It is pinned by URL and SHA-256. To change its version, edit both of these in one pull request. The check fails if they differ:

- `scripts/tools.py`: the URL and SHA-256 that the check uses.
- `server/start.sh`: the same URL, in `fabric_installer`, and the same SHA-256, in `install_server`.

Compare the SHA-256 with the one that Fabric publishes, at the installer's URL with `.sha256` added. The tests replace the installer, so also run the new start script once in an empty folder, until the server asks you to accept the EULA. After the release, download the script again in [SMP and CMP](#running-smp-and-cmp).

### Add a pack

1. Create `packs/<pack>` and run `packwiz init` in it.
2. Add its mods.
3. Add `expected/<pack>.toml` with the side to install (`client` or `server`) and the mod IDs.

The check finds the pack by itself. Keep anything that is not pack content out of `packs`, because packwiz indexes every file it finds there.

## Releasing the packs

Members and servers only get a change when it is released. All packs share one version and are released together, under one tag. Merging to `main` publishes nothing.

### Choose the version

A tag has the form `v<version>+<Minecraft version>`, such as `v1.0.0+26.4`.

| Part | Raise it when | Example |
|---|---|---|
| Patch | Mods were only updated | `v1.0.0+26.4` to `v1.0.1+26.4` |
| Minor | A mod was added or removed | `v1.0.1+26.4` to `v1.1.0+26.4` |
| Major | The Minecraft version changed | `v1.1.0+26.4` to `v2.0.0+26.5` |

If several apply, raise the highest part only and set the lower parts to 0.

### Release

Only repo admins can release. Never push a `v*` tag yourself: the **Release** workflow creates it.

1. In **Actions > Bump the version**, select **Run workflow**. Keep the branch on `main` and choose the part to raise. The workflow opens a pull request that sets the new `version` in every `packs/<pack>/pack.toml`, and shows the tag and the release notes. In that pull request, select **Approve workflows to run**, because GitHub does not start the check by itself for a bot. Merge it when the check passes.

   If a pull request with mod changes already set the new version, skip this step.
2. In **Actions > Release**, select **Run workflow**. Keep the branch on `main`. It asks for nothing, and no approval is needed.

The workflow builds the tag from the version and Minecraft version in the packs, checks it, shows the release notes and creates the tag on the commit it checked. If the packs disagree or the tag is not newer than the latest release, it stops and creates nothing.

The new tag starts **Publish release (automatic)**, which does the following, in this order:

1. Checks the tag and runs the full check.
2. Saves a draft GitHub Release with the notes and the two Client pack files. Only maintainers can see it. The notes flag any change of Minecraft or loader version, and list the mod changes in all packs since the previous release. For a new Minecraft version, they show operators the exact `ALLOW_MINECRAFT` setting and tell them to make a backup first. If only the loader version changed, they say that SMP and CMP install it at their next start, without approval. For an older Minecraft version, they say that SMP and CMP do not start with the release, and how to keep the installed one. If neither changed, they ask for no action. The notes of the first release list all its mods as added.
3. Publishes the site it checked. SMP, CMP and members get the new mods from now on.
4. Publishes the draft and marks it as the latest release.

**Publish release (automatic)** stops before it publishes anything if:

- The tag has the wrong form, or disagrees with the version or Minecraft version of any pack.
- The packs use different loader versions.
- The tag is not newer than every published release and the version on the live site. Drafts do not count.
- The check fails.

Fix the problem in a pull request, then release it under the next version.

If a later step failed, for example during a GitHub outage, select **Re-run failed jobs** on the workflow run. This works after a failure at any step, for up to 30 days. If the draft was deleted, or a version older than the failed one was published since the failure, select **Re-run all jobs** instead. This makes the draft again, with notes that compare it with the right version. If the notes compare with an outdated version, the workflow stops before it publishes the site.

**If a newer version was published since the failure, or is live on the site, do not re-run the failed release.** The workflow would stop. Delete the draft of the failed release. If the newer version lacks changes that you need, release them under a new, higher version.

To undo a release, release the older mods under a new, higher version.

If you give up on a failed release, first find out whether it is live. Look at every attempt of the `publish-site` job in its workflow run:

- If an attempt succeeded, the release is live, even if the packs' [URLs](#pack-urls) still show the old version.
- If no attempt succeeded, wait 10 minutes after the last one, then open the SMP pack's URL. The release is live only if `version` is the failed version.

Then:

- **If it is not live**, delete the draft under **Releases**.
- **If it is live**, SMP, CMP and members already get the new mods. Deleting the draft does not undo this. Release the mods you want, such as those of the previous release, under a new, higher version. Delete the draft once that release is published. The new notes compare with the last published release, so they leave out anything that the failed release changed and the new one changed back. If that includes mods, or the Minecraft or loader version, edit the notes to say what changed back.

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

### Set up the version bump once

In **Settings > Actions > General > Workflow permissions**, a repo admin selects **Allow GitHub Actions to create and approve pull requests**. Without it, **Bump the version** cannot open its pull request.

### Set up the release tags once

The **Release** workflow creates tags as a GitHub App, because tags that a workflow creates with its own token do not start **Publish release (automatic)**. An admin of the organization and the repo does this:

1. In the organization's **Settings > Developer settings > GitHub Apps**, create an app. Turn the webhook off, and give it one repository permission: **Contents: Read and write**. Generate a private key, then install the app on this repo only.
2. In the repo's **Settings > Environments**, create `release`. Under **Deployment branches and tags**, allow only the `main` branch. Do not add required reviewers.
3. In that environment, add the variable `RELEASE_APP_ID` with the app's ID, and the secret `RELEASE_APP_PRIVATE_KEY` with the whole key file. Then delete the key file from your computer.
4. In **Settings > Rules > Rulesets > Protect release tags**, add the app to the bypass list.
5. Make a release with the workflow. When it works, remove **Repository admin** from the same bypass list. From then on, GitHub refuses tags pushed from a computer, even by an admin.

The workflow on `main` is what limits releases to admins. Before you give write access to somebody who is not an admin, require an approval for pull requests to `main`, so that they cannot remove that limit alone.

## Running SMP and CMP

SMP and CMP run in the Docker image `mcdreforged/mcdreforged-temurin:2.16.3-jdk25-extra`. MCDReforged runs [`server/start.sh`](server/start.sh) each time it starts the Minecraft server. The script installs the latest release of the SMP or CMP pack, with the Minecraft and Fabric loader versions that the pack names, then starts that server. A newer Minecraft version [needs approval](#approve-a-minecraft-upgrade) first. It adds missing mods, updates changed ones and removes mods that the pack no longer has. If nothing changed, it downloads no mods and no server files.

> [!WARNING]
> Any start of SMP or CMP can change its mods and its Fabric loader, including a restart after a crash or a reboot. Only a Minecraft upgrade waits for [approval](#approve-a-minecraft-upgrade). Make automatic backups of the world, the `mods` folder and `packwiz.json`, for example with an MCDReforged backup plugin, and keep copies on another disk. `packwiz.json` records what is installed, so back it up together with `mods`. `mods/pack-versions.txt` records the Minecraft and loader versions that the mods were made for.

The commands below run inside the container, in the server folder: `/mcdr/server`, unless you changed `working_directory` in MCDReforged's `config.yml`.

### Switch SMP or CMP to its pack

Do this once for SMP and once for CMP.

1. Stop SMP or CMP and **back up its world**. If the server folder has no `server.jar`, for example because yours has another name, check that the world was last played on the pack's Minecraft version. Without that file, the script treats the server as new, so **the first start converts an older world without asking for approval**.
2. Move every mod JAR out of the mods folder. packwiz-installer never removes a mod that it did not install, so a leftover mod would be there twice.

   ```sh
   mkdir mods-before-pack
   mv mods/*.jar mods-before-pack/
   ```

3. Download the start script, using the tag of the latest release:

   ```sh
   curl -fLO https://raw.githubusercontent.com/428world/428-pack/v1.0.0+26.4/server/start.sh
   ```

   Installing a release does not replace this script. Download it again if a later release changes it.

   If `SERVER_JAR` is set from an older setup, remove it. The script does not start while it has a value.
4. In MCDReforged's `config.yml`, set the start command and these settings. Use `smp` or `cmp` in the URL:

   ```yaml
   start_command: sh start.sh

   environment:
     PACK_URL: https://428world.github.io/428-pack/smp/pack.toml
     JAVA_OPTIONS: -Xms4G -Xmx8G
   ```

   `JAVA_OPTIONS` sets the Minecraft server's memory and any other Java options. Without it, the Minecraft server gets 4 GB. The comments in the script list every setting. You can also set them as environment variables of the container, but `config.yml` wins if a setting is in both.
5. [Supply the Velocity forwarding secret](#supply-the-velocity-forwarding-secret).
6. Start SMP or CMP. The script installs Minecraft and Fabric first, so you do not run the Fabric installer. On a new install, Minecraft stops the first time and asks you to accept [its EULA](https://aka.ms/MinecraftEULA). Read it, and accept it yourself in `eula.txt`.

### How Minecraft and Fabric are installed

The script installs each combination of Minecraft and loader version in its own folder, in `.packwiz/servers`. The world, `mods`, `config` and `eula.txt` stay in the server folder.

| The released pack has | What the script does |
|---|---|
| The same versions | Starts the server. It downloads no server files |
| Another loader version, older or newer | Installs it, updates the mods, starts the new server and deletes the old one |
| A newer Minecraft version, [approved](#approve-a-minecraft-upgrade) | Upgrades the server and the mods in one start |
| A newer Minecraft version, not approved | Changes nothing and starts the installed release. The console shows how to approve |
| An approved Minecraft version that needs a newer Java | Changes no mods and starts the installed release. The console shows [what to do](#if-java-is-too-old) |
| An older Minecraft version | Changes nothing and [waits](#if-the-script-waits), even if that version is approved |

If an upgrade is not approved or needs a newer Java, and there is no installed release that can start, the script [waits](#if-the-script-waits).

If the pack has an older Minecraft version, [`SKIP_PACK_UPDATE`](#if-smp-or-cmp-does-not-start) starts the release that is already installed. Versions are compared by their numbers, so 26.10 is newer than 26.9.

### Approve a Minecraft upgrade

A Minecraft upgrade converts the world, and only a backup can undo that. The script makes no backup, so the upgrade stays pending until you approve the exact version. Approve SMP and CMP separately:

1. Stop SMP or CMP and **back up its world, `mods` and `packwiz.json`**.
2. Add the new version to `environment` in `config.yml`:

   ```yaml
     ALLOW_MINECRAFT: "26.5"
   ```

   **Put the version in quotes.** YAML reads an unquoted 26.10 as 26.1, which does not approve 26.10.
3. Start it. This one start upgrades the server and the mods.

You can leave the setting in place afterwards. It only approves that version, so a later upgrade needs a new approval. Remove it if you [go back](#go-back-after-a-minecraft-upgrade).

**Until you approve, the upgrade is pending.** SMP or CMP keeps running the installed release, so the other mod changes of the new release wait too. Every start shows the installed versions, the versions of the released pack and the setting to add. Members and vanilla clients may need to select the older Minecraft version to join.

**If an approved upgrade is interrupted**, keep the setting and start again, so that the upgrade can finish. If it has already changed mods and you remove the setting, the script [waits](#if-the-script-waits).

**If the installed server is missing** from `.packwiz/servers`, the script uses the versions in `mods/pack-versions.txt` instead, so a newer Minecraft version still needs approval.

**If the installed Minecraft version is unknown**, for example because that file and `server.jar` are missing too, the script also needs approval, and [waits](#if-the-script-waits) without it. Never approve a version that is older than the one the world was last played on, because the script cannot check that here.

### Go back after a Minecraft upgrade

You need a backup of the world, `mods` and `packwiz.json` from before the upgrade, all made at the same time.

> [!WARNING]
> **Do not restore only the world.** The script does not read the version of the world. If you restore an older world on an upgraded server, the next start converts it again.

Do these steps in this order:

1. Stop SMP or CMP. Make sure that nothing starts it again before the last step.
2. Remove `ALLOW_MINECRAFT` from `config.yml` and from the container's environment variables. Otherwise a later start upgrades the world again.
3. In the server folder, delete the installed server:

   ```sh
   rm -r .packwiz/servers
   ```

4. Restore the world, `mods` and `packwiz.json` from the backup, replacing the current ones. Then delete what the script remembers of an install that failed after the backup. Otherwise it takes the restored mods for a mix of two releases:

   ```sh
   rm -f .packwiz/mods-before
   ```

   Only do this after you restored both `mods` and `packwiz.json`.
5. Check that `mods/pack-versions.txt` names the old Minecraft version. A backup from before you [moved to the new start script](#move-an-existing-server-to-the-new-start-script) does not have this file. Create it with the Minecraft and loader versions that the backup was made with, for example:

   ```sh
   echo "26.4 0.20.1" > mods/pack-versions.txt
   ```

   These must be the versions that the world was last played on, because the script cannot check that.
6. Set [`SKIP_PACK_UPDATE`](#if-smp-or-cmp-does-not-start) to `"1"` in `config.yml`, then start SMP or CMP. The script installs the Minecraft and loader versions that the restored mods were made for, and starts them.

If you remove `SKIP_PACK_UPDATE` later, the upgrade is pending again, and the restored release keeps running until you approve.

### If Java is too old

A new Minecraft version can need a newer Java, which comes with the Docker image. The script checks this before it changes any mods. If Java is too old, it keeps the new server that it downloaded and starts the installed release. The console shows the Java version that is needed and the installed one. To finish the upgrade:

1. Stop SMP or CMP and back it up again, because it was played on since the last backup.
2. Change the container to a `mcdreforged/mcdreforged-temurin` image with the Java version that is needed, or a newer one. The number after `jdk` in the image's tag is its Java version.
3. Keep `ALLOW_MINECRAFT` and start again. The script does not download the new server again.

If Java is too old for the installed release too, the script [waits](#if-the-script-waits) until you change the image. A new server has no installed release, so the script waits there too. The same is true for a server that you are [moving to the new start script](#move-an-existing-server-to-the-new-start-script).

### Move an existing server to the new start script

Older start scripts ran a Fabric server that you installed by hand. To move SMP or CMP over, do this once on each:

1. Make sure that its Minecraft version is the one in the latest release. **Do this before a release that changes Minecraft**: if the `server.jar` in the server folder has an older Minecraft version than the pack, the new script [waits](#if-the-script-waits) until you [approve the upgrade](#approve-a-minecraft-upgrade), because it has no server of its own to run yet. The loader version can differ.
2. Stop it and back up its world, `mods` and `packwiz.json`. Write down its Minecraft and loader versions. This backup has no `mods/pack-versions.txt`, so you need them to [go back](#go-back-after-a-minecraft-upgrade) to it.
3. Download the new `start.sh`, as in [Switch SMP or CMP to its pack](#switch-smp-or-cmp-to-its-pack).
4. Remove `SERVER_JAR` from `config.yml` and from the container's environment variables, if it is there.
5. Start it. `SKIP_PACK_UPDATE` does not work until this start succeeds, because there is no record of the versions that the mods were made for yet.

The script leaves the old server files in place and no longer uses them. Once the server has started with the new script, you can delete them from the server folder: `server.jar`, `fabric-server-launch.jar`, `fabric-server-launcher.properties`, and the `libraries` and `versions` folders. Do not delete them earlier, because the script reads the Minecraft version from `server.jar`.

### Supply the Velocity forwarding secret

FabricProxy-Lite needs the same forwarding secret as the Velocity proxy. Never commit it or put it in a pack. Set one of these as an environment variable of the container:

- `FABRIC_PROXY_SECRET_FILE`: the path, inside the container, of a file that contains only the secret. Mount the file read-only. The file must not end with a line break, because FabricProxy-Lite would treat it as part of the secret. `printf %s '<secret>'` writes none, but `echo` and most editors do.
- `FABRIC_PROXY_SECRET`: the secret itself. Anyone who can inspect the container can read it.

If both are set, `FABRIC_PROXY_SECRET` wins and the file is not read. To switch to the file, remove `FABRIC_PROXY_SECRET` from the container, because even an empty value counts as set. Either one overrides `secret` in `config/FabricProxy-Lite.toml`.

### If the script waits

Some problems do not go away with another start, because somebody must change a setting, the files, the Docker image or the pack first. The script then shows the reason and `[start.sh] Waiting`, and does not exit, so that Docker does not restart the container again and again. **The container shows as running, but nobody can join.** The script waits if:

- The pack has an older Minecraft version than the server.
- A Minecraft upgrade is not approved, and there is no installed release that can start.
- Java is too old for the released pack, and there is no installed release that can start.
- A version in the pack cannot be read.
- `SKIP_PACK_UPDATE` is set, but the installed mods cannot start. [If SMP or CMP does not start](#if-smp-or-cmp-does-not-start) lists the reasons.

It never starts the server by itself, so you can work on the files while it waits. A restart of the container ends the wait and checks everything again. To continue:

1. Do what the console says.
2. If you changed `config.yml`, enter `!!MCDR reload config` in the MCDReforged console.
3. Enter `!!MCDR server stop`. The console shows `Stopped waiting`, and the container stays up.
4. Enter `!!MCDR server start`. If a plugin such as CrashRestart has already started it, MCDReforged says so, and you can ignore that.

If the solution is to change the container, such as its image or its environment variables, do that instead and start it.

If the pack has the wrong versions, first release a corrected one. Then enter `!!MCDR server stop` and `!!MCDR server start`.

### If SMP or CMP does not start

If the console says `[start.sh] Waiting`, see [If the script waits](#if-the-script-waits).

If the pack or its server cannot be installed, the script does not start the Minecraft server. The MCDReforged console shows the reason, then `[start.sh] Server not started`. MCDReforged then exits, and so does the container, so read the console with `docker logs <container>`. If the container's restart policy is `always` or `unless-stopped`, Docker keeps trying until the pack can be installed.

To start with the mods that are already installed, for example during a GitHub outage, add this to `environment` in `config.yml`, then start the container:

```yaml
  SKIP_PACK_UPDATE: "1"
```

Remove the setting after the outage, or SMP or CMP never installs a release again.

With this setting, the script starts the Minecraft and loader versions in `mods/pack-versions.txt`, which the mods were made for. If that server is missing, or the installed one has another loader version, the script installs it first, which needs a download.

The script refuses this setting and [waits](#if-the-script-waits) in these cases:

- There is no installed pack to start with. Remove `SKIP_PACK_UPDATE` and start again. If the first install fails, fix the cause.
- `mods/pack-versions.txt` is missing or unreadable. Remove `SKIP_PACK_UPDATE` and start again, so that an install can finish, or restore `mods` and `packwiz.json` from a backup that has the file. For an older backup, [create it](#go-back-after-a-minecraft-upgrade).
- Java is too old for the installed release. [Change the Docker image](#if-java-is-too-old).
- The mods were made for another Minecraft version than that of the installed server, for example because you restored only `mods` and `packwiz.json`. The console shows both versions. To use the version of the mods, [go back](#go-back-after-a-minecraft-upgrade). To stay on the version of the server, remove `SKIP_PACK_UPDATE` and start again, but not with an older world, because that converts it.

**If an install stopped part-way, the mods can be a mix of two releases.** The script never starts with such a mix, and the console says so. With `SKIP_PACK_UPDATE` it [waits](#if-the-script-waits), because it installs nothing. Do one of these:

- Remove `SKIP_PACK_UPDATE` and start again, so that the install can finish. It only downloads what is missing.
- Restore both `mods` and `packwiz.json` from a backup made before the failed start, replacing the current ones. Then delete `.packwiz/mods-before` and start with `SKIP_PACK_UPDATE`.

The script compares the mods with a list it made before the failed install, in `.packwiz/mods-before`. If you restored an older backup or changed the mods yourself, they do not match that list. Delete the file only if you are sure that the mods belong together.

**If a mod of your own is missing after an interrupted install**, look in `.packwiz/removed-mods`. If the script was killed during an install, it cannot tell the mods that the install added from those that you added or restored afterwards. The next install moves the ones that are not in the pack to that folder, and the console names each one. Move yours back to `mods`, then restart. You can delete the others.

**If the script could not move a mod that left the pack**, the console names the file. Make sure that the script can change the `mods` folder, or delete the file yourself, then start again. Until then, `SKIP_PACK_UPDATE` starts with the mods of the previous release, unless the install changed other mods.
