"""Download the pinned public Parquet mirror into the local research data directory."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import shutil
from urllib.request import Request, urlopen

from src.netflow_v3.config import DEFAULT_CONFIG, DEFAULT_INPUT, MIRROR, load_config


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download(domain, revision, output):
    name = domain["asset"] + ".parquet"
    path = output / name
    expected_size = domain["mirror_bytes"]
    if path.is_file():
        if path.stat().st_size != expected_size or checksum(path) != domain["mirror_sha256"]:
            raise ValueError(f"{name}: existing file SHA-256 does not match the pinned mirror")
        return f"{name} verified"

    staged = path.with_suffix(".parquet.partial")
    offset = staged.stat().st_size if staged.is_file() else 0
    if offset < expected_size:
        url = f"{MIRROR}/resolve/{revision}/data/{name}?download=true"
        headers = {}
        if offset:
            url += f"&offset={offset}"
            headers["Range"] = f"bytes={offset}-"
        print(f"Downloading {name} from byte {offset:,}", flush=True)
        with urlopen(Request(url, headers=headers), timeout=60) as incoming:
            if incoming.status == 206:
                expected_range = f"bytes {offset}-{expected_size - 1}/{expected_size}"
                if incoming.headers.get("Content-Range") != expected_range:
                    raise ValueError(f"{name}: server returned an unexpected byte range")
            elif incoming.status == 200:
                offset = 0
            with staged.open("ab" if offset else "wb") as outgoing:
                shutil.copyfileobj(incoming, outgoing, length=1024 * 1024)
    if staged.stat().st_size < expected_size:
        raise ValueError(f"{name}: transfer ended early. Run the download again to resume")
    if staged.stat().st_size != expected_size or checksum(staged) != domain["mirror_sha256"]:
        staged.unlink()
        raise ValueError(f"{name}: downloaded size or SHA-256 did not match the manifest")
    staged.replace(path)
    return f"{name} downloaded and verified"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--domains", nargs="+", help="Domain keys to download, by default all configured domains")
    args = parser.parse_args()
    config = load_config(args.config)
    keys = list(dict.fromkeys(args.domains or config["domains"]))
    if set(keys) - config["domains"].keys():
        parser.error("Unknown domain key")
    args.output.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=min(3, len(keys))) as pool:
        tasks = [pool.submit(download, config["domains"][key], config["mirror_revision"], args.output) for key in keys]
        for task in tasks:
            print(task.result(), flush=True)


if __name__ == "__main__":
    main()
