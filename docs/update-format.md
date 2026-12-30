# Update Metadata

GitHub Pages serves two tab-separated UTF-8 files from the pack repository:
`manifest.tsv` and `bootstrap.tsv`. Each file has a detached Ed25519 signature in
the adjacent `.sig` file, encoded as one Base64 line. Maintenance verifies the
exact downloaded bytes against its pinned public key before parsing either
metadata file. Sign both files after they are generated; do not reformat or
rewrite them after signing.

## Manifest

The first line is `water-liorenna-manifest` followed by schema version `1`.
Metadata lines declare the pack version, Minecraft version, and Fabric Loader
version, followed by `file-count` with the number of managed file records. Each
managed file is one `file` line with these fields:

```text
file <instance-relative-path> <kind> <sha512> <https-download-url>
```

Paths are limited to `mods/`, `resourcepacks/`, and `config/`. Kinds are
`mod`, `resourcepack`, or `config`. The updater accepts Modrinth CDN files,
Water Liorenna GitHub Release assets, and files on the pack's GitHub Pages
site. It rejects a manifest when its record count does not match `file-count`
or when it lacks the Water Liorenna Maintenance mod. It checks the SHA-512
digest before replacing a file.

## State

The instance keeps its previous official file hashes at
`water-liorenna-update/state.tsv`. The first `.mrpack` install includes this
state with the initial official hashes. `bootstrap.tsv` contains hashes from
the source instance for identifying an existing Water Liorenna installation
that predates the updater.

For each managed path with a saved state, the updater replaces or removes a
file only when its current hash matches the last official hash. Locally changed
files remain in place. A previously managed config that the player deleted
stays absent. Files added by a player are outside the managed state and remain
in place. A newly managed path that does not exist locally is installed.

When state is missing or unreadable, the updater compares the instance with
`bootstrap.tsv`. If the hashes identify the original Water Liorenna instance,
it uses hashes only for bootstrap paths that currently exist in the instance,
then applies updates in the same run. Existing changed files remain local;
missing paths are treated as newly managed and installed. This first-run
fallback cannot distinguish a deleted config from one that was never present.
If the updater cannot identify the instance, it only adds missing files and
initializes state without changing existing files.
