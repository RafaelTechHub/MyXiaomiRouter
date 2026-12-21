"""Opt-in host timer for the official MyXiaomiRouter Docker deployments."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import time

LATEST = "ghcr.io/rafaeltechhub/myxiaomirouter:latest"
DATA = "/var/lib/myxiaomi"
BACKUPS = Path("/var/lib/myxiaomi-update")


def docker(*args):
    return subprocess.run(
        ["docker", *args], check=True, text=True, stdout=subprocess.PIPE
    ).stdout.strip()


def volume(info):
    mounts = [m for m in info["Mounts"] if m["Destination"] == DATA]
    if len(mounts) != 1 or mounts[0]["Type"] != "volume" or not mounts[0]["RW"]:
        raise RuntimeError("A writable named settings volume is required.")
    return mounts[0]["Name"]


def inspect(name):
    return json.loads(docker("container", "inspect", name))[0]


def address(info):
    return next(
        v.split("=", 1)[1]
        for v in info["Config"]["Env"]
        if v.startswith("LAN_ADDRESS=")
    )


def check_running(name, image, original):
    for _ in range(45):
        current = inspect(name)
        if (
            current["Image"] != image
            or volume(current) != volume(original)
            or address(current) != address(original)
        ):
            raise RuntimeError("Image, address or data volume mismatch")
        if current["State"]["Running"]:
            try:
                docker("exec", name, "python", "pi_server.py", "health")
                return
            except subprocess.CalledProcessError:
                pass
        time.sleep(2)
    raise RuntimeError("Dashboard failed its HTTPS health check")


def standalone(name, source, info):
    docker(
        "run",
        "-d",
        "--name",
        name,
        "--network",
        "host",
        "--restart",
        "unless-stopped",
        "--stop-timeout",
        "90",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges:true",
        "-e",
        "LAN_ADDRESS=" + address(info),
        "-v",
        volume(info) + ":" + DATA,
        "--tmpfs",
        "/run/myxiaomi:mode=0700,uid=10001,gid=10001",
        source,
    )


def update(name, project=None, check_only=False):
    old = inspect(name)
    if not old["State"]["Running"]:
        print("Stopped manually. Skipping.")
        return
    config = old["Config"]
    if (
        config["Entrypoint"] != ["python", "pi_server.py"]
        or config["Cmd"] != ["serve"]
        or old["HostConfig"]["NetworkMode"] != "host"
    ):
        raise RuntimeError("Expected the official host-network dashboard.")
    labels = config.get("Labels") or {}
    if labels.get("com.docker.compose.project") != project:
        raise RuntimeError("Use the matching Compose project or standalone mode.")
    if any(m["Destination"] not in (DATA, "/run/myxiaomi") for m in old["Mounts"]):
        raise RuntimeError("Custom mounts require manual update.")
    if project and labels.get("com.docker.compose.service") != "myxiaomi":
        raise RuntimeError("Expected the myxiaomi Compose service.")
    data = volume(old)
    previous = old["Image"]
    docker("pull", LATEST)
    candidate = json.loads(docker("image", "inspect", LATEST))[0]
    if (candidate["Os"], candidate["Architecture"]) != ("linux", "arm64"):
        raise RuntimeError("Expected linux/arm64")
    new = candidate["Id"]
    # A local starter image may be ahead of the public registry. Do not
    # replace it with an older dashboard that cannot defer active sessions.
    if (
        labels.get("org.myxiaomirouter.drain") == "1"
        and (candidate.get("Config", {}).get("Labels") or {}).get(
            "org.myxiaomirouter.drain"
        )
        != "1"
    ):
        print("Registry build lacks update coordination. Keeping the installed build.")
        return
    if new == previous:
        print("Already current. No restart.")
        return
    print("Update available:", previous, "->", new, "volume", data, flush=True)
    if check_only:
        return
    # A local tag keeps the previous image available even after latest moves.
    rollback = "localhost/myxiaomirouter:rollback"
    if project:
        os.environ["MYXIAOMI_IMAGE"] = LATEST
        compose = ["compose", "-p", project, "-f", "compose.yaml"]
        model = json.loads(docker(*compose, "config", "--format", "json"))
        service = model["services"]["myxiaomi"]
        mount = next(v for v in service["volumes"] if v["target"] == DATA)
        if (
            model["volumes"][mount["source"]]["name"] != data
            or service["environment"]["LAN_ADDRESS"] != address(old)
            or service["image"] != LATEST
        ):
            raise RuntimeError(
                "Compose must select latest and preserve the live address and volume."
            )
    current = inspect(name)
    if current["Id"] != old["Id"] or not current["State"]["Running"]:
        print("Deployment changed during pull. Skipping.")
        return
    if labels.get("org.myxiaomirouter.drain") == "1":
        if docker("exec", name, "python", "pi_server.py", "prepare-update") != "ready":
            print("Dashboard busy. Deferring until the next check.")
            return
    docker("tag", previous, rollback)
    backup = BACKUPS / old["Id"][:12]
    backup.mkdir(mode=0o700, parents=True, exist_ok=True)
    docker("cp", name + ":" + DATA + "/.", str(backup))
    print("Settings backup:", backup, flush=True)
    if project:

        def deploy(target):
            os.environ["MYXIAOMI_IMAGE"] = target
            docker(*compose, "up", "-d", "--no-deps", "--pull", "never", "myxiaomi")

        try:
            deploy(LATEST)
            check_running(name, new, old)
        except Exception:
            deploy(rollback)
            check_running(name, previous, old)
            raise
    else:
        saved = name + "-previous-" + old["Id"][:12]
        docker("stop", "-t", "90", name)
        try:
            docker("rename", name, saved)
        except Exception:
            docker("start", name)
            raise
        try:
            standalone(name, new, old)
            check_running(name, new, old)
        except Exception:
            if docker(
                "ps", "-a", "--filter", "name=^/" + name + "$", "--format", "{{.ID}}"
            ):
                if inspect(name)["Image"] != new:
                    raise RuntimeError(
                        "Unexpected container name conflict. Previous container: "
                        + saved
                    )
                docker("rm", "-f", name)
            docker("rename", saved, name)
            docker("start", name)
            check_running(name, previous, old)
            raise
        docker("rm", saved)
    print("Updated and verified", new)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("container")
    parser.add_argument("--project")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    update(args.container, args.project, args.check)
