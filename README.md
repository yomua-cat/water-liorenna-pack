# Water Liorenna

Water Liorenna is a public Fabric client pack for Minecraft 1.21.11.

Download the latest `.mrpack` from
[GitHub Releases](https://github.com/yomua-cat/water-liorenna-pack/releases/latest)
and import it into Modrinth App or another launcher that supports the Modrinth
pack format. Third-party mod files are pinned to exact versions and downloaded
from Modrinth's file CDN. Pack versions, configuration files, and update
metadata are published from this GitHub repository.

## Updates

Starting with pack version 1.0.1, Water Liorenna Maintenance checks for updates
in the background when Minecraft starts. If a newer pack version is available,
it waits for Minecraft to close before updating managed files. No updater
window appears. The background updater log is stored at
`water-liorenna-update/background.log`.

Existing installations can use `water-liorenna-updater.jar` from the GitHub
Releases page once to install the updated maintenance mod. After that, the
maintenance mod checks for future pack updates automatically. The standalone
updater remains available for manual updates.

The updater only changes files listed in `manifest.tsv`. It compares each
managed file with its last official hash. Unchanged files follow the pack;
modified files remain local. Files installed by the player that are not in the
managed state are left alone. If updater state is missing, the updater uses
`bootstrap.tsv` to recognize the original Water Liorenna instance and applies
its updates during that run. If it cannot identify the instance, it only adds
missing files and records a baseline for later updates.

## Pack Contents

The pack is based on the current Water Liorenna reference instance.
Third-party mod and resource-pack files are pinned by project version and
SHA-512. The self-authored Voxy macOS ARM64 compatibility patch 1.4.1 is
bundled with the pack and managed by the updater. Water Liorenna Maintenance
1.4.0 is supplied as a GitHub Release asset. TownyXaero Client 0.1.0 is
included as a pack-managed file hosted by GitHub Pages.

Version 1.1.0 updates the Voxy compatibility patch for macOS Golden Gate and
refreshes the managed files from the reference instance.

New instances start with the bundled multiplayer server list. Background
updates leave each player's existing server list alone.

See [distribution notes](DISTRIBUTION.md) for files omitted from the public
baseline and [update format](docs/update-format.md) for the manifest rules.
