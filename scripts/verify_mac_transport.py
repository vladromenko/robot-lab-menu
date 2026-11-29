"""Exercise only an isolated Mac viewing tunnel against the actual deployment."""

import argparse
import json
import re
import shlex
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

from verify_mac_installer import ROOT, ssh_arguments


def run_check(args) -> dict:
    ssh = ssh_arguments(args)
    command = 'umask 077; /usr/bin/mktemp -d "$HOME/Downloads/Homebrain-transport-check.XXXXXX"'
    remote = subprocess.check_output(ssh + [command], text=True).strip()
    if not re.fullmatch(r"/Users/[^/\n]+/Downloads/Homebrain-transport-check\.[A-Za-z0-9]+", remote):
        raise ValueError("The Mac did not return an isolated transport test directory.")
    socket = subprocess.check_output(ssh + ['umask 077; /usr/bin/mktemp -d /tmp/hb-transport.XXXXXX'], text=True).strip()
    if not re.fullmatch(r"/tmp/hb-transport\.[A-Za-z0-9]+", socket):
        raise ValueError("The Mac did not return an isolated socket directory.")
    with tempfile.TemporaryDirectory(prefix="launcher-transport-script-", dir=ROOT.parents[1]) as temporary:
        with ZipFile(args.package) as archive:
            combined = archive.read("Homebrain/Homebrain.app/Contents/Resources/headless.js")
        script = Path(temporary) / "checks.js"
        script.write_bytes(combined + b"\n" + (ROOT / "scripts/mac_transport_checks.js").read_bytes())
        scp = ["scp", *ssh[1:-1]]
        for source, name in [(args.package, "package.zip"), (script, "checks.js")]:
            subprocess.run(scp + [str(source), args.ssh + ":" + remote + "/" + name], capture_output=True, check=True)
        unpack = "/usr/bin/ditto -x -k " + shlex.quote(remote + "/package.zip") + " " + shlex.quote(remote)
        subprocess.run(ssh + [unpack], capture_output=True, check=True)
        paths = [remote + "/checks.js", remote + "/Homebrain/Homebrain.app/Contents/Resources", remote + "/state", socket]
        command = "/usr/bin/osascript -l JavaScript " + " ".join(shlex.quote(path) for path in paths)
        result = subprocess.run(ssh + [command], capture_output=True, text=True, timeout=100, check=False)
        if result.returncode:
            raise RuntimeError("Mac transport/build check failed. " + result.stderr[-1000:])
    return json.loads(result.stdout)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ssh", required=True)
    parser.add_argument("--identity", type=Path)
    parser.add_argument("--host-key-alias")
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = run_check(args)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
