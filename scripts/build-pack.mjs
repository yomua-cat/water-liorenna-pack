import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { copyFile, mkdir, readFile, readdir, rm, rmdir, stat, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const args = parseArgs(process.argv.slice(2));
const instance = path.resolve(args.instance ?? process.env.WATER_LIORENNA_INSTANCE ?? "");
const maintenanceVersion = "1.4.6";
const maintenanceJar = path.resolve(
  args["maintenance-jar"] ??
    path.join(root, "..", "water-liorenna-maintenance", `build/libs/water-liorenna-maintenance-${maintenanceVersion}.jar`),
);
const version = args.version ?? "1.3.4";
const minecraftVersion = "1.21.11";
const fabricLoaderVersion = "0.20.1";
const pagesBase = "https://yomua-cat.github.io/water-liorenna-pack";
const releaseBase = `https://github.com/yomua-cat/water-liorenna-pack/releases/download/v${version}`;
const pinnedModrinthFiles = [
  {
    localPrefix: "punchy-moves-",
    projectId: "mzgtK8pY",
    versionId: "1EU9Lww1",
    gameVersion: minecraftVersion,
    loader: "fabric",
    filename: "punchy-moves-1.1-fabric-1.21.11.jar",
  },
];
const generatedConfigList = path.join(root, ".generated-config-files.txt");
const overridesRoot = path.join(root, "overrides");
const managedStatePath = path.join(overridesRoot, "water-liorenna-update", "state.tsv");
const excludedModPrefixes = [
  ["water-liorenna-maintenance-", `Replaced in the pack by the locally built ${maintenanceVersion} release.`],
];
const excludedResourcePackPrefixes = [
  ["Mod Menu Helper", "No Modrinth source was found for this exact file."],
  ["TrueDiamondArmor", "No verifiable source or redistribution license was found."],
];
const excludedConfig = [
  /^config\/\.DS_Store$/,
  /\.DS_Store$/,
  /\.bak$/,
  /\.before-[^/]+$/,
  /(^|\/)README\.md$/i,
  /^config\/spark\//,
  /^config\/inventoryprofilesnext\//,
  /^config\/keybind(?:\.json|-servers\/)/,
  /^config\/lss-client-config\.yaml$/,
  /^config\/NoChatReports\/NCR-ServerPreferences\.json$/,
  /^config\/ji-afk-cinematic-incidents\.json$/,
  /^config\/ji-afk-cinematic\//,
  /^config\/plasmovoice\/client\.toml$/,
  /^config\/plasmovoice\/server\//,
  /^config\/lss-server-config\.yaml$/,
  /^config\/patpat\/patpat-client-stats\.json5$/,
  /^config\/showmyworld\/(?:last_played\.json|servers\/)/,
  /^config\/totemdoll\/(?:styles\/|generated-pack\/)/,
  /^config\/patpat\/(?:player-list[^/]*|proximity_packet_servers_whitelist\.txt)$/,
  /^config\/plasmovoice\/meta_cache\.json$/,
  /^config\/rpc-data\.json$/,
];

if (!args.instance && !process.env.WATER_LIORENNA_INSTANCE) {
  throw new Error("Pass --instance <profile-path> or set WATER_LIORENNA_INSTANCE.");
}
if (!/^\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?$/.test(version)) {
  throw new Error(`Invalid pack version: ${version}`);
}

await ensureInstance(instance);
const maintenanceInfo = await inspectMaintenanceJar(maintenanceJar);
if (maintenanceInfo.version !== maintenanceVersion) {
  throw new Error(`Expected Water Liorenna Maintenance ${maintenanceVersion}, found ${maintenanceInfo.version}`);
}

const configFiles = await syncConfigFiles(instance);
await syncKeyDefaults(instance);
const modFiles = await listFiles(path.join(instance, "mods"), (file) => file.endsWith(".jar"));
await verifyMaintenanceDependencies(maintenanceInfo, modFiles);
const packagedModFiles = await listFiles(path.join(overridesRoot, "mods"), (file) => file.endsWith(".jar"));
const packagedModPaths = new Set(
  packagedModFiles.map((file) => `mods/${path.relative(path.join(overridesRoot, "mods"), file).split(path.sep).join("/")}`),
);
const resourcePackFiles = await listFiles(path.join(instance, "resourcepacks"), (file) => file.toLowerCase().endsWith(".zip"));
const customMaintenancePath = `mods/${path.basename(maintenanceJar)}`;
const candidates = [
  ...modFiles.map((file) => ({ file, path: `mods/${path.basename(file)}`, kind: "mod" })),
  ...resourcePackFiles.map((file) => ({ file, path: `resourcepacks/${path.basename(file)}`, kind: "resourcepack" })),
];

const candidatesToMatch = candidates.filter((candidate) => {
  if (packagedModPaths.has(candidate.path)) {
    return false;
  }
  const name = path.basename(candidate.file);
  if (candidate.kind === "mod" && pinnedModrinthFiles.some((file) =>
    name.toLowerCase().startsWith(file.localPrefix.toLowerCase())
  )) {
    return false;
  }
  const exclusions = candidate.kind === "mod" ? excludedModPrefixes : excludedResourcePackPrefixes;
  return !exclusions.some(([prefix]) => name.toLowerCase().startsWith(prefix.toLowerCase()));
});
const localHashes = new Map();
for (const candidate of candidatesToMatch) {
  localHashes.set(candidate.path, await hashFile(candidate.file, "sha512"));
}
const sourceMap = await lookupModrinthVersions([...localHashes.values()]);
const previousManifest = await readManifestSources(path.join(root, "manifest.tsv"));
const managedFiles = [];
const unmatched = [];

for (const candidate of candidatesToMatch) {
  const sha512 = localHashes.get(candidate.path);
  const versionInfo = sourceMap.get(sha512);
  const matchedFile = versionInfo?.files?.find((file) => file.hashes?.sha512?.toLowerCase() === sha512);
  if (!versionInfo || !matchedFile) {
    const previous = previousManifest.get(candidate.path);
    if (previous?.sha512 === sha512 && isAllowedDownloadUrl(previous.url)) {
      managedFiles.push({
        path: candidate.path,
        kind: candidate.kind,
        sha512,
        sha1: await hashFile(candidate.file, "sha1"),
        size: (await stat(candidate.file)).size,
        url: previous.url,
      });
      continue;
    }
    unmatched.push(candidate.path);
    continue;
  }
  managedFiles.push({
    path: candidate.path,
    kind: candidate.kind,
    sha512,
    sha1: await hashFile(candidate.file, "sha1"),
    size: (await stat(candidate.file)).size,
    url: matchedFile.url,
    versionId: versionInfo.id,
  });
}

for (const pinned of pinnedModrinthFiles) {
  const file = await lookupPinnedModrinthFile(pinned);
  if (managedFiles.some((entry) => entry.path === file.path)) {
    throw new Error(`Pinned Modrinth file conflicts with another managed path: ${file.path}`);
  }
  managedFiles.push(file);
}

if (unmatched.length > 0) {
  throw new Error(
    `Files have no exact Modrinth hash match. Review and classify them before publishing:\n${unmatched.join("\n")}`,
  );
}

const maintenanceSize = (await stat(maintenanceJar)).size;
const maintenanceFile = {
  path: customMaintenancePath,
  kind: "mod",
  sha512: await hashFile(maintenanceJar, "sha512"),
  sha1: await hashFile(maintenanceJar, "sha1"),
  size: maintenanceSize,
  url: `${releaseBase}/${encodeURIComponent(path.basename(maintenanceJar))}`,
};
managedFiles.push(maintenanceFile);

for (const file of packagedModFiles) {
  const relativePath = `mods/${path.relative(path.join(overridesRoot, "mods"), file).split(path.sep).join("/")}`;
  const sha512 = await hashFile(file, "sha512");
  managedFiles.push({
    path: relativePath,
    kind: "mod",
    sha512,
    sha1: await hashFile(file, "sha1"),
    size: (await stat(file)).size,
    url: `${pagesBase}/overrides/${encodePath(relativePath)}`,
    embedded: true,
  });
}

for (const relativePath of configFiles) {
  const source = path.join(instance, ...relativePath.split("/"));
  const destination = path.join(overridesRoot, ...relativePath.split("/"));
  const sha512 = await hashFile(source, "sha512");
  managedFiles.push({
    path: relativePath,
    kind: "config",
    sha512,
    sha1: await hashFile(source, "sha1"),
    size: (await stat(source)).size,
    url: `${pagesBase}/overrides/${encodePath(relativePath)}`,
  });
}

managedFiles.sort((a, b) => a.path.localeCompare(b.path));
await writeManifest(managedFiles, version);
await writeModrinthIndex(managedFiles, version);
await writeInitialState(managedFiles, version);
await writeBootstrapState(instance, managedFiles, customMaintenancePath);
await signUpdateMetadata();
await writePackageManifest(maintenanceJar, customMaintenancePath);
console.log(`Built ${managedFiles.length} managed entries: ${countKind(managedFiles, "mod")} mods, ${countKind(managedFiles, "resourcepack")} resource packs, ${countKind(managedFiles, "config")} config files.`);
console.log(`Modrinth files matched by SHA-512: ${managedFiles.filter((file) => file.versionId).length}`);

async function ensureInstance(instancePath) {
  const modsPath = path.join(instancePath, "mods");
  const configPath = path.join(instancePath, "config");
  if (!path.isAbsolute(instancePath) || !await exists(modsPath) || !await exists(configPath)) {
    throw new Error(`Instance path does not contain mods/ and config/: ${instancePath}`);
  }
}

async function inspectMaintenanceJar(jarPath) {
  if (!await exists(jarPath)) {
    throw new Error(`Maintenance JAR not found: ${jarPath}`);
  }
  const output = spawnSync("unzip", ["-p", jarPath, "fabric.mod.json"], { encoding: "utf8" });
  if (output.status !== 0) {
    throw new Error(`Could not read fabric.mod.json from ${jarPath}`);
  }
  const metadata = JSON.parse(output.stdout);
  if (metadata.id !== "water_liorenna_maintenance") {
    throw new Error(`Unexpected Maintenance mod ID: ${metadata.id}`);
  }
  const modDependencies = Object.keys(metadata.depends ?? {}).filter(
    (id) => !["minecraft", "fabricloader", "java"].includes(id),
  );
  if (modDependencies.some((id) => id !== "fabric-api")) {
    throw new Error(`Maintenance has unsupported mod dependencies: ${modDependencies.join(", ")}`);
  }
  return { version: metadata.version, fabricApiVersion: metadata.depends?.["fabric-api"] ?? null };
}

async function verifyMaintenanceDependencies(maintenanceInfo, modFiles) {
  if (!maintenanceInfo.fabricApiVersion) {
    return;
  }
  for (const file of modFiles) {
    const output = spawnSync("unzip", ["-p", file, "fabric.mod.json"], { encoding: "utf8" });
    if (output.status !== 0) {
      continue;
    }
    try {
      const metadata = JSON.parse(output.stdout);
      if (metadata.id === "fabric-api" && metadata.version === maintenanceInfo.fabricApiVersion) {
        return;
      }
    } catch {
      // Other mod metadata is irrelevant to this dependency check.
    }
  }
  throw new Error(`Maintenance requires Fabric API ${maintenanceInfo.fabricApiVersion}, but the instance does not contain that exact version.`);
}

// Like servers.dat, these are first-import defaults, never managed updates.
async function syncKeyDefaults(instancePath) {
  const lines = (await readFile(path.join(instancePath, "options.txt"), "utf8")).split(/\r?\n/);
  const versionLine = lines.find((line) => /^version:\d+$/.test(line));
  const bindings = lines.filter((line) => line.startsWith("key_"));
  if (!versionLine || !bindings.length || bindings.some((line) =>
    !/^key_[^:\s]+:(?:key\.(?:keyboard|mouse)\.[\w.]+|scancode\.\d+)$/.test(line)
  )) {
    throw new Error("Invalid or missing key bindings in the template options.txt");
  }
  await writeFile(path.join(overridesRoot, "options.txt"), [versionLine, ...bindings, ""].join("\n"));

  const serverDir = "config/keybind-servers";
  await mkdir(path.join(overridesRoot, serverDir), { recursive: true });
  for (const file of [
    "config/keybind.json",
    `${serverDir}/shenzhen.39network.cc.json`,
    `${serverDir}/shenzhen.39network.cc_25565.json`,
  ]) {
    await copyFile(path.join(instancePath, file), path.join(overridesRoot, file));
  }
}

async function syncConfigFiles(instancePath) {
  const files = await listFiles(path.join(instancePath, "config"), () => true);
  const selected = files
    .map((file) => `config/${path.relative(path.join(instancePath, "config"), file).split(path.sep).join("/")}`)
    .filter((relativePath) => !excludedConfig.some((pattern) => pattern.test(relativePath)))
    .sort();
  const totemdollStyles = path.join(instancePath, "config", "totemdoll", "styles");
  if (await exists(totemdollStyles)) {
    for (const file of await listFiles(totemdollStyles, () => true)) {
      selected.push(`config/${path.relative(path.join(instancePath, "config"), file).split(path.sep).join("/")}`);
    }
  }
  selected.sort();

  const previous = await readTextLines(generatedConfigList);
  const nextSet = new Set(selected);
  for (const oldPath of previous) {
    if (!nextSet.has(oldPath)) {
      await rm(path.join(overridesRoot, ...oldPath.split("/")), { force: true });
    }
  }
  for (const relativePath of selected) {
    const source = path.join(instancePath, ...relativePath.split("/"));
    const destination = path.join(overridesRoot, ...relativePath.split("/"));
    await mkdir(path.dirname(destination), { recursive: true });
    await copyFile(source, destination);
  }
  await removeEmptyDirectories(path.join(overridesRoot, "config"));
  await mkdir(path.dirname(generatedConfigList), { recursive: true });
  await writeFile(generatedConfigList, `${selected.join("\n")}\n`, "utf8");
  return selected;
}

async function removeEmptyDirectories(directory) {
  if (!await exists(directory)) {
    return;
  }
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    if (entry.isDirectory()) {
      await removeEmptyDirectories(path.join(directory, entry.name));
    }
  }
  if ((await readdir(directory)).length === 0) {
    await rmdir(directory);
  }
}

async function lookupModrinthVersions(hashes) {
  const unique = [...new Set(hashes)];
  const result = new Map();
  for (let offset = 0; offset < unique.length; offset += 80) {
    const chunk = unique.slice(offset, offset + 80);
    const response = await fetch("https://api.modrinth.com/v2/version_files", {
      method: "POST",
      headers: {
        "content-type": "application/json",
        "user-agent": "WaterLiorennaPack/1.0 (github.com/yomua-cat/water-liorenna-pack)",
      },
      body: JSON.stringify({ hashes: chunk, algorithm: "sha512" }),
    });
    if (!response.ok) {
      throw new Error(`Modrinth hash lookup failed: ${response.status} ${response.statusText}`);
    }
    const responseMap = await response.json();
    for (const [hash, value] of Object.entries(responseMap)) {
      result.set(hash.toLowerCase(), value);
    }
  }
  return result;
}

async function lookupPinnedModrinthFile(pinned) {
  const response = await fetch(`https://api.modrinth.com/v2/version/${pinned.versionId}`, {
    headers: {
      "user-agent": "WaterLiorennaPack/1.0 (github.com/yomua-cat/water-liorenna-pack)",
    },
  });
  if (!response.ok) {
    throw new Error(`Pinned Modrinth version lookup failed: ${response.status} ${response.statusText}`);
  }
  const versionInfo = await response.json();
  if (versionInfo.project_id !== pinned.projectId ||
      !versionInfo.game_versions?.includes(pinned.gameVersion) ||
      !versionInfo.loaders?.includes(pinned.loader)) {
    throw new Error(`Pinned Modrinth version does not match the expected project or platform: ${pinned.versionId}`);
  }
  const matchedFile = versionInfo.files?.find((file) =>
    file.filename === pinned.filename && file.hashes?.sha512 && file.hashes?.sha1
  );
  if (!matchedFile || !isAllowedDownloadUrl(matchedFile.url)) {
    throw new Error(`Pinned Modrinth file is missing or has an unsupported URL: ${pinned.filename}`);
  }
  return {
    path: `mods/${pinned.filename}`,
    kind: "mod",
    sha512: matchedFile.hashes.sha512.toLowerCase(),
    sha1: matchedFile.hashes.sha1.toLowerCase(),
    size: matchedFile.size,
    url: matchedFile.url,
    versionId: versionInfo.id,
  };
}

async function readManifestSources(manifestPath) {
  const result = new Map();
  if (!await exists(manifestPath)) {
    return result;
  }
  const lines = (await readFile(manifestPath, "utf8")).split(/\r?\n/);
  if (lines[0] !== "water-liorenna-manifest\t1") {
    return result;
  }
  for (const line of lines.slice(1)) {
    const fields = line.split("\t");
    if (fields.length === 5 && fields[0] === "file") {
      result.set(fields[1], { sha512: fields[3], url: fields[4] });
    }
  }
  return result;
}

function isAllowedDownloadUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:"
      && !url.username
      && !url.password
      && !url.hash
      && (url.hostname === "cdn.modrinth.com"
        || url.hostname === "github.com"
        || url.hostname === "yomua-cat.github.io");
  } catch {
    return false;
  }
}

async function writeManifest(files, packVersion) {
  const lines = [
    "water-liorenna-manifest\t1",
    `version\t${packVersion}`,
    `minecraft\t${minecraftVersion}`,
    `fabric-loader\t${fabricLoaderVersion}`,
    `file-count\t${files.length}`,
  ];
  for (const file of files) {
    lines.push(["file", file.path, file.kind, file.sha512, file.url].join("\t"));
  }
  await writeFile(path.join(root, "manifest.tsv"), `${lines.join("\n")}\n`, "utf8");
}

async function signUpdateMetadata() {
  const privateKey = path.join(root, "manifest-signing-private.pk8");
  if (!(await exists(privateKey))) {
    throw new Error("Missing local Ed25519 manifest signing key.");
  }
  const java = process.env.JAVA_HOME
    ? path.join(process.env.JAVA_HOME, "bin", "java")
    : "java";
  const source = path.join(root, "scripts", "SignMetadata.java");
  const result = spawnSync(java, [source, "sign", privateKey,
    path.join(root, "manifest.tsv"), path.join(root, "bootstrap.tsv")], {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  });
  if (result.status !== 0) {
    throw new Error(`Could not sign update metadata: ${(result.stderr || result.stdout).trim()}`);
  }
}

async function writeModrinthIndex(files, packVersion) {
  const index = {
    formatVersion: 1,
    game: "minecraft",
    versionId: packVersion,
    name: "Water Liorenna",
    summary: "Water Liorenna client pack for Minecraft 1.21.11.",
    files: files
      .filter((file) =>
        (file.kind === "mod" || file.kind === "resourcepack") && !file.embedded,
      )
      .map((file) => ({
        path: file.path,
        hashes: { sha1: file.sha1, sha512: file.sha512 },
        env: { client: "required", server: "unsupported" },
        downloads: [file.url],
        fileSize: file.size,
      })),
    dependencies: {
      minecraft: minecraftVersion,
      "fabric-loader": fabricLoaderVersion,
    },
  };
  await writeFile(path.join(root, "modrinth.index.json"), `${JSON.stringify(index, null, 2)}\n`, "utf8");
}

async function writeInitialState(files, packVersion) {
  await mkdir(path.dirname(managedStatePath), { recursive: true });
  const lines = [
    "water-liorenna-state\t1",
    `version\t${packVersion}`,
    ...files.map((file) => ["file", file.path, file.kind, file.sha512].join("\t")),
  ];
  await writeFile(managedStatePath, `${lines.join("\n")}\n`, "utf8");
}

async function writeBootstrapState(instancePath, files, newMaintenancePath) {
  if (!files.some((file) => file.path === newMaintenancePath)) {
    throw new Error("Maintenance JAR was not added to the managed manifest.");
  }
  const bootstrapPath = path.join(root, "bootstrap.tsv");
  if (await exists(bootstrapPath)) {
    return;
  }

  const sourceState = [];
  for (const file of files) {
    const source = path.join(instancePath, ...file.path.split("/"));
    if (await exists(source)) {
      sourceState.push({
        path: file.path,
        kind: file.kind,
        sha512: await hashFile(source, "sha512"),
      });
    }
  }
  const oldMaintenance = path.join(instancePath, "mods", "water-liorenna-maintenance-1.2.0.jar");
  if (await exists(oldMaintenance)) {
    sourceState.push({
      path: "mods/water-liorenna-maintenance-1.2.0.jar",
      kind: "mod",
      sha512: await hashFile(oldMaintenance, "sha512"),
    });
  }
  sourceState.sort((a, b) => a.path.localeCompare(b.path));
  const lines = [
    "water-liorenna-state\t1",
    "version\tlegacy-instance",
    ...sourceState.map((file) => ["file", file.path, file.kind, file.sha512].join("\t")),
  ];
  await writeFile(bootstrapPath, `${lines.join("\n")}\n`, "utf8");
}

async function writePackageManifest(maintenanceJarPath, relativePath) {
  const customEntry = {
    path: relativePath,
    sha512: await hashFile(maintenanceJarPath, "sha512"),
    sha1: await hashFile(maintenanceJarPath, "sha1"),
  };
  await writeFile(path.join(root, "release-assets.json"), `${JSON.stringify(customEntry, null, 2)}\n`, "utf8");
}

async function listFiles(directory, predicate) {
  const output = [];
  const entries = await readdir(directory, { withFileTypes: true });
  for (const entry of entries) {
    if (entry.name === ".DS_Store") {
      continue;
    }
    const fullPath = path.join(directory, entry.name);
    if (entry.isDirectory()) {
      output.push(...await listFiles(fullPath, predicate));
    } else if (entry.isFile() && predicate(entry.name)) {
      output.push(fullPath);
    }
  }
  return output;
}

async function hashFile(filePath, algorithm) {
  const bytes = await readFile(filePath);
  return createHash(algorithm).update(bytes).digest("hex");
}

async function readTextLines(filePath) {
  if (!await exists(filePath)) {
    return [];
  }
  return (await readFile(filePath, "utf8")).split(/\r?\n/).filter(Boolean);
}

async function exists(filePath) {
  try {
    await stat(filePath);
    return true;
  } catch {
    return false;
  }
}

function encodePath(relativePath) {
  return relativePath.split("/").map(encodeURIComponent).join("/");
}

function countKind(files, kind) {
  return files.filter((file) => file.kind === kind).length;
}

function parseArgs(argv) {
  const parsed = {};
  for (let index = 0; index < argv.length; index += 1) {
    const key = argv[index];
    if (!key.startsWith("--")) {
      throw new Error(`Unexpected argument: ${key}`);
    }
    parsed[key.slice(2)] = argv[index + 1];
    index += 1;
  }
  return parsed;
}
