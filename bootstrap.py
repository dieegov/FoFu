import json
import os
import re
import socket
from getpass import getpass
from ipaddress import IPv4Address, IPv4Interface
from pathlib import Path

import requests

from pairing import lan, token


def addresses(lines):
    result = {}
    for line in lines.splitlines():
        name, cidr = line.split()
        interface = IPv4Interface(cidr)
        if lan(str(interface.ip)):
            result[str(interface.ip)] = (name, interface.network)
    return result


def endpoints(lines, host):
    for line in lines.splitlines():
        name, _, ports = line.partition(" ")
        service = name.lower()
        if "catalog" in service:
            continue
        for address, port, target in re.findall(r"([\d.]+):(\d+)->(\d+)/tcp", ports):
            if address not in ("127.0.0.1", "0.0.0.0", host):
                continue
            address = "127.0.0.1" if address == "0.0.0.0" else address
            if "jellyfin" in service and target == "8096":
                yield "jellyfin", f"http://{address}:{port}"
            elif "arvio" in service and target in ("3000", "80", "8080", "4330"):
                yield "arvio", f"http://{address}:{port}"


def discover(lines, host):
    found = {}
    with requests.Session() as session:
        session.trust_env = False
        for service, url in endpoints(lines, host):
            if service in found:
                continue
            path = (
                "/api/tmdb/movie/157336"
                if service == "arvio"
                else "/System/Info/Public"
            )
            try:
                response = session.get(url + path, timeout=3, allow_redirects=False)
                if response.status_code != 200:
                    continue
                data = response.json()
                if isinstance(data, dict) and (
                    data.get("id") == 157336
                    if service == "arvio"
                    else "jellyfin" in str(data.get("ProductName", "")).lower()
                ):
                    found[service] = url
            except (requests.RequestException, ValueError):
                continue
    return found


def ask(question, default=""):
    hint = f" [{default}]" if default else ""
    return input(question + hint + ": ").strip() or default


def choose_host(hosts):
    if not hosts:
        raise SystemExit(
            "No private LAN interface found. Check ip -4 addr on the server."
        )
    for ip, (name, _) in hosts.items():
        print(f"  {name}  {ip}")
    while True:
        ip = ask("Server IP", next(iter(hosts)))
        if ip in hosts:
            return ip
        print("Choose a server IP listed above.")


def choose_tv(hosts, host, devices):
    known = [ip for ip in devices.split() if lan(ip) and ip not in hosts]
    if known:
        print("Connected Tizen devices:", ", ".join(known))
    print("On the TV open Settings > Network > Network Status > IP Settings.")
    network = hosts[host][1]
    while True:
        tv = ask("Samsung TV IP", known[0] if len(known) == 1 else "")
        if (
            not lan(tv)
            or tv in hosts
            or IPv4Address(tv) in (network.network_address, network.broadcast_address)
        ):
            print("Enter the TV's private IPv4 address, different from the server.")
            continue
        if IPv4Address(tv) in network or ask(
            "Different subnet. Use this TV anyway? (y/N)"
        ).lower() in ("y", "yes"):
            return tv


def free_port(host):
    for port in range(4332, 4352):
        try:
            with socket.socket() as sock:
                sock.bind((host, port))
                return port
        except OSError:
            continue
    raise SystemExit("No free port between 4332 and 4351. Use manual setup.")


def main():
    path = Path(os.environ["ARVIO_CONFIG"])
    if path.exists():
        raise SystemExit("Existing configuration preserved.")
    print("\nFoFu  /  Network")
    hosts = addresses(os.environ["FOFU_LAN"])
    host = choose_host(hosts)
    tv = choose_tv(hosts, host, os.getenv("FOFU_TVS", ""))
    port = free_port(host)
    print(f"\nFoFu  /  {host}:{port}  →  TV {tv}")
    config = json.loads(Path("config.example.json").read_text())
    config.update(host=host, tv=tv, port=port)
    services = discover(os.getenv("FOFU_SERVICES", ""), host)
    if "arvio" in services:
        url = services["arvio"]
        if ask(f"Use ARVIO at {url}? (Y/n)", "y").lower() in ("y", "yes"):
            config["arvio_url"] = url
    if not config["arvio_url"]:
        print("Set up TMDB by phone on first launch, or set arvio_url in config.json.")
    if "jellyfin" in services:
        url = services["jellyfin"]
        print(f"Jellyfin found at {url}. Press Enter to configure it later by phone.")
        while True:
            key = getpass("Jellyfin API key (optional): ").strip()
            if not key:
                break
            if token(key):
                config.update(jellyfin_url=url, jellyfin_token=key)
                break
            print("Invalid key format. Try again or press Enter to skip.")
    if not config["jellyfin_url"]:
        print("Choose Jellyfin or Meteor by phone on first launch.")
    if ask("Start FoFu with these settings? (Y/n)", "y").lower() not in ("yes", "y"):
        raise SystemExit("Cancelled.")
    os.umask(0o077)
    with path.open("x") as output:
        json.dump(config, output, indent=2)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("Cancelled.") from None
