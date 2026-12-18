"""Ask Software Heritage to archive a git origin and print the snapshot's SWHID.

    save_to_software_heritage.py <origin url>

Uses the public save-code-now API without any account; waits up to ten minutes.
"""
import json
import sys
import time
import urllib.request


def save(origin: str, wait: int = 600) -> str:
    api = f"https://archive.softwareheritage.org/api/1/origin/save/git/url/{origin}/"
    headers = {"Accept": "application/json"}
    with urllib.request.urlopen(urllib.request.Request(api, method="POST", headers=headers), timeout=60) as r:
        request_id = json.loads(r.read()).get("id")
    for _ in range(wait // 10):
        time.sleep(10)
        with urllib.request.urlopen(urllib.request.Request(api, headers=headers), timeout=60) as r:
            latest = json.loads(r.read())[0]
        if latest.get("id") == request_id and latest.get("snapshot_swhid"):
            return latest["snapshot_swhid"]
    raise SystemExit("Software Heritage has not produced a snapshot yet")


if __name__ == "__main__":
    print(save(sys.argv[1].rstrip("/")))
