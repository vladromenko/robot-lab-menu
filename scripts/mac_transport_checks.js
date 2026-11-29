/* Appended to the packaged helper for an isolated, non-actuating Mac transport check. */
var transportOperations = [];
var tunnelStarts = 0;

function transportSetup(argv) {
    configure(argv);
    HB.state = privateDirectory(argv[1]);
    HB.temporary = privateDirectory(argv[2]);
    HB.test_socket = HB.temporary + "/ssh.sock";
    HB.background = true;
    var original = string($.NSHomeDirectory()) + "/Library/Application Support/Homebrain/locator.json";
    HB.settings = HomebrainCore.locator(jsonFile(original));
    HB.settings.local_port = 19891;
    writeText(HB.state + "/locator.json", JSON.stringify(HB.settings));
    var actualRemote = remote;
    remote = function (operation) {
        if (operation !== "descriptor") throw new Error("Transport check must not issue authentication, start or control operations.");
        transportOperations.push(operation);
        return actualRemote(operation);
    };
    var actualProcess = checkedProcess;
    checkedProcess = function (program, argv, input, timeout) {
        if (program === "/usr/bin/ssh" && argv.indexOf("-N") !== -1) tunnelStarts += 1;
        return actualProcess(program, argv, input, timeout);
    };
    var previous = remote("descriptor");
    previous.source_commit = "4dd3fbc8c301d7f72cbd24d3eed955111afb2333";
    previous.service.health_expected.source_commit = previous.source_commit;
    writeText(HB.state + "/deployment.json", JSON.stringify(previous));
}

function checkCurrentBuild() {
    var health = serviceHealthResponse();
    if (health.frontend) {
        var first = verifyOperatorBuild(health);
        var originalHash = servedFileHash;
        var fetched = [];
        try {
            servedFileHash = function (path) { fetched.push(path); return originalHash(path); };
            var reopened = verifyOperatorBuild(health);
            if (fetched.some(function (path) { return /\.wasm$/.test(path); })) throw new Error("Reopening downloaded an already verified WASM asset.");
            if (fetched.indexOf("/lab") === -1) throw new Error("Reopening did not check the actual landing page.");
            return {verification: "passed", identity: first, repeated_check: reopened, repeated_fetched_paths: fetched};
        } finally {
            servedFileHash = originalHash;
        }
    }
    var rejection = "";
    try {
        verifyOperatorBuild(health);
    } catch (error) {
        rejection = String(error.message || error);
    }
    if (!rejection) throw new Error("Backend health alone incorrectly qualified the application build.");
    return {verification: "blocked", reason: rejection, backend_source_commit: health.source_commit,
        missing: ["health.frontend", "published operator frontend manifest"], browser_opened: false};
}

function checkTransport() {
    restoreViewingConnection();
    var revision = HB.deployment.source_commit;
    if (revision === "4dd3fbc8c301d7f72cbd24d3eed955111afb2333") throw new Error("The published deployment has not advanced from the seeded old cache.");
    restoreViewingConnection();
    if (tunnelStarts !== 1) throw new Error("Duplicate connection did not reuse one master.");
    checkedProcess("/usr/bin/ssh", ["-S", HB.test_socket, "-O", "exit", HB.settings.ssh_destination], "", 3);
    pump(0.3);
    if (serviceHealth()) throw new Error("The isolated transport did not actually disconnect.");
    restoreViewingConnection();
    if (!serviceHealth() || tunnelStarts !== 2) throw new Error("The isolated transport did not restore exactly one replacement master.");
    return {platform: "macOS", source_commit: revision, seeded_old_cache_refreshed: true,
        duplicate_master_reused: true, actual_owned_tunnel_disconnect_restore: true,
        remote_operations: transportOperations, authentication_or_actuation_operations: 0,
        actual_wifi_off: false, actual_sleep_wake: false, user_tunnel_touched: false,
        application_build: checkCurrentBuild()};
}

function run(argv) {
    try {
        transportSetup(argv);
        return JSON.stringify(checkTransport());
    } finally {
        if (HB.test_socket && HB.settings) {
            process("/usr/bin/ssh", ["-S", HB.test_socket, "-O", "exit", HB.settings.ssh_destination], "", 3);
        }
    }
}
