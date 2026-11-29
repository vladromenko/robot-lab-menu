/* Fail rather than nest or overwrite a concurrently created destination. */
function run(argv) {
    ObjC.import("Foundation");
    if (argv.length !== 2 || argv.some(function (path) { return path[0] !== "/"; })) {
        throw new Error("The installer move requires two absolute paths.");
    }
    var moved = $.NSFileManager.defaultManager.moveItemAtPathToPathError($(argv[0]), $(argv[1]), null);
    if (!moved) throw new Error("The installation folder could not be moved. Check its permissions and whether the destination already exists.");
}
