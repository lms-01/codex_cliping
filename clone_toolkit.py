from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parent


def clone(repo):
    target = ROOT / "toolkit" / repo.replace("/", "__")
    url = f"https://github.com/{repo}.git"
    if not target.exists():
        result = subprocess.run(
            ["git", "-c", "core.longpaths=true", "clone", "--depth", "1", url, str(target)],
            capture_output=True, text=True,
        )
        if result.returncode:
            return repo, "", result.stderr.strip()
    revision = subprocess.run(
        ["git", "-C", str(target), "rev-parse", "--verify", "HEAD"],
        capture_output=True, text=True,
    )
    origin = subprocess.run(
        ["git", "-C", str(target), "remote", "get-url", "origin"],
        capture_output=True, text=True,
    )
    if revision.returncode or origin.stdout.strip() != url:
        return repo, "", "Existing checkout could not be verified."
    return repo, revision.stdout.strip(), ""


if __name__ == "__main__":
    repo_list = (ROOT / "toolkit-repos.txt").read_text().splitlines()
    assert repo_list and len(set(repo_list)) == len(repo_list)
    (ROOT / "toolkit").mkdir(exist_ok=True)
    successful = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for repo, revision, error in pool.map(clone, repo_list):
            print(f"{repo} {revision or error}", flush=True)
            if revision:
                successful.append(f"https://github.com/{repo}.git {revision}")
    (ROOT / "toolkit" / "revisions.txt").write_text("\n".join(successful) + "\n")
    raise SystemExit(0 if len(successful) == len(repo_list) else 1)
