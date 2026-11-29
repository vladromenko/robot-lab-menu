"""Check native Mac reopen event delivery with an isolated inert applet worker."""

import argparse
import json
import re
import shlex
import subprocess
import tempfile
from pathlib import Path

from verify_mac_installer import ROOT, ssh_arguments


def check(args) -> dict:
    ssh = ssh_arguments(args)
    command = 'umask 077; /usr/bin/mktemp -d "$HOME/Downloads/Homebrain-duplicate-check.XXXXXX"'
    remote = subprocess.check_output(ssh + [command], text=True).strip()
    if not re.fullmatch(r"/Users/[^/\n]+/Downloads/Homebrain-duplicate-check\.[A-Za-z0-9]+", remote):
        raise ValueError("Unexpected Mac test directory.")
    counter = subprocess.check_output(ssh + ['umask 077; /usr/bin/mktemp -d /tmp/hb-duplicate.XXXXXX'], text=True).strip()
    if not re.fullmatch(r"/tmp/hb-duplicate\.[A-Za-z0-9]+", counter):
        raise ValueError("Unexpected Mac counter directory.")
    worker = '''function run(argv) {
    if (argv.indexOf("--reconnect") !== -1) return;
    ObjC.import("Foundation");
    var file = $(ROOT + "/count");
    var old = $.NSString.stringWithContentsOfFileEncodingError(file, $.NSUTF8StringEncoding, null);
    var count = old && !old.isNil() ? Number(ObjC.unwrap(old)) : 0;
    $(String(count + 1)).writeToFileAtomicallyEncodingError(file, true, $.NSUTF8StringEncoding, null);
    delay(2);
}'''.replace("ROOT", json.dumps(counter))
    with tempfile.TemporaryDirectory(prefix="launcher-duplicate-", dir=ROOT.parents[1]) as temporary:
        script = Path(temporary) / "headless.js"
        script.write_text(worker)
        scp = ["scp", *ssh[1:-1]]
        for source, name in [(script, "headless.js"), (ROOT / "native/launcher.applescript", "launcher.applescript"),
                             (ROOT / "scripts/mac_duplicate_checks.sh", "checks.sh")]:
            subprocess.run(scp + [str(source), args.ssh + ":" + remote + "/" + name], capture_output=True, check=True)
        command = "/bin/bash " + " ".join(shlex.quote(value) for value in [remote + "/checks.sh", remote, counter])
        result = subprocess.run(ssh + [command], capture_output=True, text=True, timeout=30, check=False)
        if result.returncode:
            raise RuntimeError("Isolated Mac duplicate check failed: " + result.stderr[-1200:] + result.stdout[-500:])
    return json.loads(result.stdout)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ssh", required=True)
    parser.add_argument("--identity", type=Path)
    parser.add_argument("--host-key-alias")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = check(args)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
