/* Verify the served operator files, separately from backend reachability. */
function frontendError() {
    throw new Error("The current Homebrain operator interface is missing or does not match the deployed service. Keep using the recovery menu until the matching application build is published.");
}

function sha256Text(value) {
    return checkedProcess("/usr/bin/shasum", ["-a", "256"], value, 5).trim().split(/\s+/)[0];
}

function servedFileHash(path) {
    var file = HB.temporary + "/build-" + string($.NSUUID.UUID.UUIDString);
    writeText(file, "");
    try {
        checkedProcess("/usr/bin/curl", ["--noproxy", "*", "--silent", "--show-error", "--fail",
            "--max-time", "20", "--max-filesize", "134217728", "--output", file,
            HomebrainCore.localOrigin(HB.settings) + path], "", 22);
        return checkedProcess("/usr/bin/shasum", ["-a", "256", file], "", 5).trim().split(/\s+/)[0];
    } finally {
        remove(file);
    }
}

function frontendManifest() {
    var output = checkedProcess("/usr/bin/curl", ["--noproxy", "*", "--silent", "--show-error", "--fail",
        "--max-time", "5", HomebrainCore.localOrigin(HB.settings) + "/lab-assets/build.json"], "", 7);
    return JSON.parse(output);
}

function validateFrontendManifest(health, manifest) {
    var declared = health.frontend || {};
    if (declared.app_id !== "homebrain-lab-operator" || declared.matches_backend !== true ||
            declared.assets_verified !== true || declared.state !== "ready" || health.source_dirty === true) frontendError();
    if (manifest.app_id !== declared.app_id || manifest.source_commit !== HB.deployment.source_commit ||
            declared.source_commit !== manifest.source_commit || !/^[a-f0-9]{64}$/.test(manifest.frontend_hash || "")) frontendError();
    var assets = manifest.assets;
    if (!assets || typeof assets !== "object" || Array.isArray(assets)) frontendError();
    var names = Object.keys(assets);
    if (!names.length || names.length > 128 || !assets["index.html"]) frontendError();
    names.forEach(function (name) {
        if (!/^[A-Za-z0-9_./-]+$/.test(name) || name[0] === "/" || name.indexOf("..") !== -1 ||
                !/^[a-f0-9]{64}$/.test(assets[name])) frontendError();
    });
    if (sha256Text(JSON.stringify(assets)) !== manifest.frontend_hash || declared.frontend_hash !== manifest.frontend_hash) frontendError();
    return assets;
}

function verifiedBuildCache(manifest) {
    var file = HB.state + "/application-build.json";
    if (!exists(file)) return null;
    try {
        var previous = jsonFile(file);
        return previous.full_asset_verification === true && previous.app_id === manifest.app_id &&
            previous.source_commit === manifest.source_commit && previous.frontend_hash === manifest.frontend_hash &&
            JSON.stringify(previous.assets) === JSON.stringify(manifest.assets) ? previous : null;
    } catch (error) {
        return null;
    }
}

function verifyOperatorBuild(health) {
    if (!health.frontend) frontendError();
    var manifest = frontendManifest();
    var assets = validateFrontendManifest(health, manifest);
    var previous = verifiedBuildCache(manifest);
    var cached = [];
    var deadline = Date.now() + 30000;
    Object.keys(assets).forEach(function (name) {
        if (Date.now() > deadline) throw new Error("The operator build check took too long. Check the connection and reopen Homebrain.");
        if (previous && /\.wasm$/.test(name)) cached.push(name);
        else {
            var path = name === "index.html" ? HB.deployment.service.workspace_path : "/lab-assets/" + name;
            if (servedFileHash(path) !== assets[name]) frontendError();
        }
    });
    var result = {app_id: manifest.app_id, source_commit: manifest.source_commit,
        frontend_hash: manifest.frontend_hash, assets: assets, full_asset_verification: true, cached_assets: cached,
        fully_verified_at: previous ? previous.fully_verified_at : new Date().toISOString(), verified_at: new Date().toISOString()};
    writeText(HB.state + "/application-build.json", JSON.stringify(result, null, 2));
    return result;
}
