"""Clone each repository of repos.json at its pinned commit into DEST/NAME and install the packages its tests need."""

import json
import subprocess
import sys
from pathlib import Path


def main(listing: str, dest: str) -> int:
    for repo in json.loads(Path(listing).read_text(encoding="utf-8")):
        folder = Path(dest) / repo["name"]
        folder.mkdir(parents=True)
        for argv in (
            ["git", "init", "-q"],
            ["git", "fetch", "-q", "--depth", "1", repo["url"], repo["commit"]],
            ["git", "checkout", "-q", "FETCH_HEAD"],
        ):
            subprocess.run(argv, cwd=folder, check=True)
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=folder, check=True, capture_output=True, text=True)
        if head.stdout.strip() != repo["commit"]:
            raise SystemExit(f"{repo['name']}: HEAD is {head.stdout.strip()}, not the pin")
        if repo.get("pip"):
            subprocess.run([sys.executable, "-m", "pip", "install", "--no-cache-dir", *repo["pip"]], check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
