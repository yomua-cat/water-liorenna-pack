# Distribution Notes

Third-party files are referenced by exact Modrinth project and version. The
pack stores each source URL and SHA-512 in `modrinth.index.json` and
`manifest.tsv`. Pack-owned JARs in `overrides/mods/` use the same managed
file records and are hosted with the repository's GitHub Pages site.

These current-instance files are omitted from the public baseline:

| File | Reason |
| --- | --- |
| `resourcepacks/Mod Menu Helper.zip` | The included BSD-3-Clause license permits redistribution, but no Modrinth source was found for this exact file. |
| `resourcepacks/TrueDiamondArmor.zip` | No verifiable source or redistribution license was found. |
| `resourcepacks/ji-afk-cinematic-local/` | This folder has no bundled music assets and its README says to share only music the user may redistribute. |

Punchy! Moves and its required Fluid & Foolish resource pack are referenced by
their exact Modrinth versions in `modrinth.index.json`. Their files are
downloaded from Modrinth and are not copied into this repository or its release
assets.

New imports include `servers.dat`, the template's `version:` and `key_` lines
from `options.txt`, `config/keybind.json` and the Water Liorenna key profiles
for `shenzhen.39network.cc` with and without the default port. These files
stay outside the update manifest so background updates preserve player settings.
For packs 1.2.1 and 1.3.0, Maintenance applies the template's matching keys,
the two server key profiles and Punchy/Punchy Moves key bindings once across both versions.
Backups and completion markers live in `water-liorenna-update/keybinds-1.2.1/`.
Punchy Moves configuration is bundled as managed config; its JAR is downloaded
from Modrinth through the pack index.

Water Liorenna Resource Recovery 0.2.2 is a managed, pack-only JAR in
`overrides/mods/`. Its preset records template order and accepted file hashes.
Mod Menu Helper and TrueDiamondArmor remain optional local files and are not
redistributed. The local cinematic folder is also omitted.
Real Arrow Tip is a client mod fetched from Modrinth and is also installed in the template.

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
