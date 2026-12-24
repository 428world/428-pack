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

You only import the instance once. At each launch it installs the latest release, and removes mods that are no longer in the pack. It leaves your settings, keybinds and any mods you added yourself alone, except for [Bobby's settings](#bobbys-settings).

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

You only import the file and add the hook once. At each launch the hook installs the latest release, and removes mods that are no longer in the pack. It leaves your settings, keybinds, worlds and any mods you added yourself alone, except for [Bobby's settings](#bobbys-settings).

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

### Bobby's settings

Bobby saves the chunks you have seen, to show them beyond the server's render distance. SMP and CMP have the same address, so by default Bobby saves both in one place and can show chunks of one server on the other. The pack installs `config/bobby.conf` with `dynamic-multi-world` turned on, which makes Bobby keep them apart in the Overworld.

**In the Nether and the End, Bobby still mixes them.** It tells worlds apart by their blocks, and there both servers have the same terrain. In the distance you can see things that were built on the other server. They go away when you get close, because the server then sends the real chunks.

The file replaces your own Bobby settings when you first get it, and again when a release changes it. Between those releases, your changes to it stay. If a release removes the file from the pack, your copy is deleted too, and Bobby goes back to its default settings.

**If you used Bobby before you got this file, delete its old chunks once.** They can already be a mix of both servers. Close the game and delete the `.bobby` folder, which is next to `options.txt` in the instance. It only contains saved copies of chunks, not worlds, and Bobby fills it again as you play. On macOS and Linux the folder is hidden.

Until you delete it, Bobby can say in chat that the world contains data from an old version of Minecraft and ask you to run `/bobby upgrade`. Do not run it on the old chunks: it can mix both servers again. If you already ran it, delete the `.bobby` folder in the same way.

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

### Add a config file

Only add a config file when a mod's default settings cause a problem on SMP or CMP, because it replaces the settings that members have. Put it in the pack's folder at the path it has in the game's folder, such as `packs/client/config/bobby.conf`. Then:

1. Run `packwiz refresh` in the pack's folder.
2. Add the path to `files` in the pack's expected list, such as `expected/client.toml`.
3. Tell members about it in [Installing the Client pack](#installing-the-client-pack), and in the release notes after the release is published. The notes only list mod changes by themselves.

To remove a config file, delete it, run `packwiz refresh` in the pack's folder and remove its path from `files` in the expected list. Once that is released, packwiz-installer deletes the file from every member's instance, with the changes they made to it, and the mod goes back to its default settings. The same happens if you revert the change that added the file. Tell members in the release notes.

### Check your changes

From the root of the repo, run:

```sh
python3 scripts/check.py
```

This builds the site that packs are downloaded from, installs each pack from it with the real packwiz-installer, and compares the installed mods and config files with the expected list. It also runs the unit tests of the scripts. It fails if a mod is missing, extra or optional, a config file is missing or extra, a shared mod or a version differs between packs, a download fails, a hash is wrong, or an index is out of date. It does not launch Minecraft.

A mod with the wrong side also counts as extra, because packwiz-installer skips it. The `side` in its file must be `both` or the side the pack is installed for.

If you edit a pack file by hand, run `packwiz refresh` in the pack's folder to update its index.

The same command runs on every pull request and before each release is published. Neither a pull request nor a merge publishes anything.

### Export the Client pack

The check also exports the Client pack in the two forms that members download:

- **`428-client-modrinth.mrpack`**, for the Modrinth app. Members add the command themselves, as a hook, because an `.mrpack` cannot contain one.
- **`428-client-prism.zip`**, a Prism Launcher instance. It contains the command.

Neither contains mods or links to them. Both contain packwiz-installer, and the command runs it before each launch to install the mods. The check runs each command against the site it built. It fails if:

- The installed mods and config files are not the expected ones.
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
2. Saves a draft GitHub Release with the notes and the two Client pack files. Only maintainers can see it. The notes flag any change of Minecraft or loader version, and list the mod changes in all packs since the previous release. The notes of the first release list all its mods as added.
3. Publishes the site it checked. SMP, CMP and members get the new mods from now on.
4. Publishes the draft and marks it as the latest release.
5. Announces the release on Discord, with its notes and links to its files.

**Publish release (automatic)** stops before it publishes anything if:

- The tag has the wrong form, or disagrees with the version or Minecraft version of any pack.
- The packs use different loader versions.
- The tag is not newer than every published release and the version on the live site. Drafts do not count.
- The check fails.

Fix the problem in a pull request, then release it under the next version.

If a step from 2 to 4 failed, for example during a GitHub outage, select **Re-run failed jobs** on the workflow run. This works for each of these steps, for up to 30 days. If the draft was deleted, or a version older than the failed one was published since the failure, select **Re-run all jobs** instead. This makes the draft again, with notes that compare it with the right version. If the notes compare with an outdated version, the workflow stops before it publishes the site.

**If a newer version was published since the failure, or is live on the site, do not re-run the failed release.** The workflow would stop. Delete the draft of the failed release. If the newer version lacks changes that you need, release them under a new, higher version.

**If only the announcement failed, the release is published and live.** Select **Re-run failed jobs**, which repeats only the announcement. Unlike the other jobs, it replaces nothing, so you can re-run it even after a newer release, for up to 30 days. A failed announcement deletes the messages it already sent. Before you re-run it, read the end of its log. If it says that a message may be in the channel, or lists messages that it could not delete, look in Discord and delete them by hand. Do the same if the job was stopped halfway.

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

### Set up the Discord announcements once

Whoever has the webhook URL can post to the channel, so never write it in an issue, a pull request or a commit. Somebody who can manage webhooks in Discord and is also a repo admin does this before the first release:

1. In the settings of the Discord channel, under **Integrations > Webhooks**, create a webhook. Choose the name and picture that the announcements should show, then copy its URL.
2. In the repo's **Settings > Environments**, create `discord`. Under **Deployment branches and tags**, allow only tags, with a rule for `v*`. Do not add required reviewers. The `release` environment does not work here, because it only allows `main`.
3. In that environment, add the secret `DISCORD_WEBHOOK_URL` with the URL.

Without the secret, the announcement fails, but the release is still published. To replace the webhook, create a new one, change the secret, then delete the old webhook.

## Running SMP and CMP

SMP and CMP run in the Docker image `mcdreforged/mcdreforged-temurin:2.16.3-jdk25-extra`. MCDReforged runs [`server/start.sh`](server/start.sh) each time it starts the Minecraft server. The script checks that the server has the Minecraft and loader versions that the latest release of the SMP or CMP pack needs, installs that release, then starts Fabric. It adds missing mods, updates changed ones and deletes mods that the pack no longer has. If nothing changed, it downloads no mods.

> [!WARNING]
> Any start of SMP or CMP can change its mods, including a restart after a crash or a reboot. Make automatic backups of the world, the `mods` folder and `packwiz.json`, for example with an MCDReforged backup plugin, and keep copies on another disk. `packwiz.json` records what is installed, so back it up together with `mods`.

The commands below run inside the container, in the server folder: `/mcdr/server`, unless you changed `working_directory` in MCDReforged's `config.yml`.

### Switch SMP or CMP to its pack

Do this once for SMP and once for CMP.

1. Stop SMP or CMP and **back up its world**.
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

   Installing a release does not replace this script. If it changes, download the new one before the next release, using `main` instead of the tag. An older script does not check the versions.
5. In MCDReforged's `config.yml`, set the start command and these settings. Use `smp` or `cmp` in the URL:

   ```yaml
   start_command: sh start.sh

   environment:
     PACK_URL: https://428world.github.io/428-pack/smp/pack.toml
     JAVA_OPTIONS: -Xms4G -Xmx8G
   ```

   `JAVA_OPTIONS` sets the Minecraft server's memory and any other Java options. Without it, the Minecraft server gets 4 GB. The comments in the script list every setting. You can also set them as environment variables of the container, but `config.yml` wins if a setting is in both.
6. [Supply the Velocity forwarding secret](#supply-the-velocity-forwarding-secret).
7. Start SMP or CMP. On a new install, Minecraft stops the first time and asks you to accept [its EULA](https://aka.ms/MinecraftEULA). Read it, and accept it yourself in `eula.txt`.

### Install the Fabric server

The pack does not install Minecraft or Fabric. Install exactly the versions under `[versions]` in the pack's `pack.toml`, which are also in the release notes. For Minecraft 26.4.1 and Fabric loader 0.20.1:

```sh
curl -fLO https://maven.fabricmc.net/net/fabricmc/fabric-installer/1.1.2/fabric-installer-1.1.2.jar
java -jar fabric-installer-1.1.2.jar server -mcversion 26.4.1 -loader 0.20.1 -downloadMinecraft
```

This creates `fabric-server-launch.jar`, which the start script runs, and `server.jar`. It does not touch the world or the mods.

Keep the fabric-installer version here the same as in the message in `server/start.sh`.

**When a release changes the Minecraft or loader version, install the new versions by hand.** The release notes flag such a release. Wait 10 minutes after the release, because until then GitHub can still serve the old one. Then do this for SMP and for CMP:

1. Enter `!!MCDR server restart` in the MCDReforged console. If the installed versions are not exactly the ones that the pack needs, the script changes no mods and does not start Minecraft. It shows both pairs of versions and the installer command, then waits with the container still running.
2. Enter `!!MCDR server stop`.
3. **Back up the world.** Minecraft may not open it in the old version again.
4. In the server folder, run both commands above to download and run the installer, but with the versions shown. To open a shell there, run `docker exec -it -w /mcdr/server <container> sh`.
5. Enter `!!MCDR server start`. The script checks the versions again, installs the mods and starts Minecraft.

After such a release, a crash or a reboot has the same effect as step 1. To keep the old versions until you are ready, set [`SKIP_PACK_UPDATE`](#if-smp-or-cmp-does-not-start) before the release. Before step 1, remove it and enter `!!MCDR reload config`.

Do not install the new versions before the release, because until then the pack needs the old ones.

### Supply the Velocity forwarding secret

FabricProxy-Lite needs the same forwarding secret as the Velocity proxy. Never commit it or put it in a pack. Set one of these as an environment variable of the container:

- `FABRIC_PROXY_SECRET_FILE`: the path, inside the container, of a file that contains only the secret. Mount the file read-only. The file must not end with a line break, because FabricProxy-Lite would treat it as part of the secret. `printf %s '<secret>'` writes none, but `echo` and most editors do.
- `FABRIC_PROXY_SECRET`: the secret itself. Anyone who can inspect the container can read it.

If both are set, `FABRIC_PROXY_SECRET` wins and the file is not read. To switch to the file, remove `FABRIC_PROXY_SECRET` from the container, because even an empty value counts as set. Either one overrides `secret` in `config/FabricProxy-Lite.toml`.

### If SMP or CMP does not start

If the console says `Waiting for !!MCDR server stop`, the server does not have the versions that the pack needs. [Install them](#install-the-fabric-server). But if a release was published in the last 10 minutes and the needed versions are older than the installed ones, do not go back to them: GitHub is still serving the old release. Enter `!!MCDR server stop`, wait, then enter `!!MCDR server start`.

If the pack cannot be installed, the script does not start the Minecraft server. The MCDReforged console shows the reason, then `[start.sh] Server not started`. MCDReforged then exits, and so does the container, so read the console with `docker logs <container>`. If the container's restart policy is `always` or `unless-stopped`, Docker keeps trying until the pack can be installed.

If the reason is `Your index file hash is invalid!` or `Invalid mod file hash`, and a release was published in the last 10 minutes, GitHub is still serving a mix of the old and the new release. Wait, then start again.

To start with the mods that are already installed, for example during a GitHub outage or until you can install new versions, add this to `environment` in `config.yml`:

```yaml
  SKIP_PACK_UPDATE: "1"
```

Then start the container. If it is already running, for example because the script is waiting, enter `!!MCDR reload config`, then `!!MCDR server restart`. Without the reload, MCDReforged keeps using the old settings.

Remove the setting afterwards in the same way, or SMP or CMP never installs a release again.

With this setting, the script does not check the versions, so use it only while the installed versions still match the installed mods. The script refuses this setting if there is no installed pack to start with. If the first install fails, fix the cause and start again.

**If an install stopped part-way, the mods can be a mix of two releases.** The script never starts with such a mix, even with `SKIP_PACK_UPDATE`, and the console says so. Do one of these:

- Remove `SKIP_PACK_UPDATE` and start again, so that the install can finish. It only downloads what is missing.
- Restore both `mods` and `packwiz.json` from a backup made before the failed start, replacing the current ones. Then start with `SKIP_PACK_UPDATE`.

The script compares the mods with a list it made before the failed install, in `.packwiz/mods-before`. If you restored an older backup or changed the mods yourself, they do not match that list. Delete the file only if you are sure that the mods belong together.

**If the script could not delete a mod that left the pack**, the console names the file. Make sure that the script can change the `mods` folder, or delete the file yourself, then start again. Until then, `SKIP_PACK_UPDATE` starts with the mods of the previous release, unless the install changed other mods.
