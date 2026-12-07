# Water Liorenna

Water Liorenna is a public Fabric client pack for Minecraft 1.21.11.

The initial instance package is `dist/Water-Liorenna-1.0.0.mrpack`. Import it
into Modrinth App or another launcher that supports the Modrinth pack format.
The package lists exact third-party file versions and downloads them from
Modrinth's file CDN. Pack versions, configuration files, and update metadata
are published from this GitHub repository.

## Updates

Download `water-liorenna-updater.jar` from the GitHub Releases page. Run it once
and choose the instance folder. It remembers the folder for later manual
updates. Launchers with a pre-launch command can run the same updater before
Minecraft starts; use the launcher's Java executable and instance-directory
variable when configuring that command. BakaXL users can open the updater
directly and press **更新**.

The updater only changes files listed in `manifest.tsv`. It compares each
managed file with its last official hash. Unchanged files follow the pack;
modified files remain local. Files installed by the player that are not in the
managed state are left alone. If updater state is missing, the updater uses
`bootstrap.tsv` to recognize the original Water Liorenna instance and applies
its updates during that run. If it cannot identify the instance, it only adds
missing files and records a baseline for later updates.

## Pack Contents

The pack is based on the Water Liorenna instance used to create version 1.0.0.
Third-party mod and resource-pack files are pinned by project version and
SHA-512. Water Liorenna Maintenance 1.3.0 is supplied as a GitHub Release
asset.

See [distribution notes](DISTRIBUTION.md) for files omitted from the public
baseline and [update format](docs/update-format.md) for the manifest rules.
