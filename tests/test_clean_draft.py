"""Live file-rewrite test. Run with an authenticated Codex CLI."""

import argparse
import difflib
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "release-note.md"
PROMPT = (
    "Apply the Deslop skill at .agents/skills/deslop/SKILL.md to "
    "release-note.md. Edit the file in place for publication."
)


def rewrite(source, model):
    with tempfile.TemporaryDirectory() as directory:
        workspace = Path(directory)
        skill = workspace / ".agents" / "skills" / "deslop"
        skill.mkdir(parents=True)
        shutil.copyfile(ROOT / "SKILL.md", skill / "SKILL.md")
        shutil.copytree(ROOT / "references", skill / "references")
        note = workspace / "release-note.md"
        note.write_bytes(source)
        command = [
            "codex", "exec", "--ephemeral", "--ignore-user-config",
            "--skip-git-repo-check", "--sandbox", "workspace-write",
        ]
        if model:
            command.extend(["--model", model])
        result = subprocess.run(
            command + [PROMPT], cwd=workspace, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300,
        )
        if result.returncode:
            sys.stderr.buffer.write(result.stdout)
            result.check_returncode()
        return note.read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", help="Codex model to use for both edits")
    model = parser.parse_args().model
    source = FIXTURE.read_bytes()
    edited = rewrite(source, model)
    for label, data in (("Original", source), ("Edited", edited)):
        print(f"{label}: {len(data)} bytes, SHA-256 {hashlib.sha256(data).hexdigest()}")
    identical = edited == source
    if identical:
        print("Clean note: byte-for-byte match.")
    else:
        print("Clean note: bytes differ.")
        sys.stdout.flush()
        sys.stdout.buffer.writelines(difflib.diff_bytes(
            difflib.unified_diff, source.splitlines(True), edited.splitlines(True),
            fromfile=b"original", tofile=b"edited",
        ))
        print()

    # A runner that ignores every file would otherwise pass the clean case.
    filler = b"I hope this helps!"
    control = rewrite(source + b"\n" + filler + b"\n", model)
    control_ok = filler.lower() not in control.lower() and all(
        fact in control.lower() for fact in (b"invoice", b"currency", b"tax", b"1,000")
    )
    if control_ok:
        print("Control: removed filler and retained the checked facts.")
    else:
        print("Control failed: expected the filler to disappear and the checked facts to remain.")
    return 0 if identical and control_ok else 1


if __name__ == "__main__":
    sys.exit(main())
