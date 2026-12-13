# Distribution Notes

Third-party files are referenced by exact Modrinth project and version. The
pack stores each source URL and SHA-512 in `modrinth.index.json` and
`manifest.tsv`. Pack-owned JARs in `overrides/mods/` use the same managed
file records and are hosted with the repository's GitHub Pages site.

These current-instance files are omitted from the public baseline:

| File | Reason |
| --- | --- |
| `mods/punchy-moves-1.0.9-fabric-1.21.11.jar` | Its current file does not match a Modrinth version, and its bundled terms do not grant distribution through this GitHub-hosted pack. |
| `resourcepacks/Fluid & Foolish 1.0.1.zip` | The included README prohibits use and redistribution without written permission. |
| `resourcepacks/Mod Menu Helper.zip` | The included BSD-3-Clause license permits redistribution, but no Modrinth source was found for this exact file. |
| `resourcepacks/TrueDiamondArmor.zip` | No verifiable source or redistribution license was found. |
| `resourcepacks/ji-afk-cinematic-local/` | This folder has no bundled music assets and its README says to share only music the user may redistribute. |

New imports include `servers.dat`, the template's `version:` and `key_` lines
from `options.txt`, `config/keybind.json` and the Water Liorenna key profiles
for `shenzhen.39network.cc` with and without the default port. These files
stay outside the update manifest so background updates preserve player settings.
Only for pack 1.2.1, Maintenance 1.4.3 applies the template's matching keys,
the two server key profiles and Punchy/Punchy Moves key bindings once at startup.
Backups and completion markers live in `water-liorenna-update/keybinds-1.2.1/`.
Punchy Moves configuration is bundled as managed config, without its JAR.

TownyXaero Client 0.1.0 is bundled from `overrides/mods/` and managed through
the update manifest.

Voxy macOS ARM64 Compatibility 1.4.1 is bundled from
`overrides/mods/voxy-rocksdb-macos-addon-1.4.1.jar` and managed through the
update manifest.

The source instance also contains local history, backup, server-specific, and
generated files. These stay out of the published baseline, including
non-keyboard preferences from `options.txt`, logs, saves, screenshots, cached server data,
player lists, voice-chat server records, Rich Presence state, local statistics,
generated character styles, and backup files.
