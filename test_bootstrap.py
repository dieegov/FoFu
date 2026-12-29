import unittest
from ipaddress import IPv4Network
from unittest.mock import patch

from bootstrap import addresses, choose_tv, endpoints, free_port


class InstallerTests(unittest.TestCase):
    def test_private_interfaces(self):
        hosts = addresses("eth0 192.168.1.10/24\nlo 127.0.0.1/8\nwan 8.8.8.8/24")
        self.assertEqual(
            hosts, {"192.168.1.10": ("eth0", IPv4Network("192.168.1.0/24"))}
        )

    def test_only_matching_lan_services(self):
        services = """arvio-arvio-1 127.0.0.1:4330->3000/tcp
arvio-catalog-1 0.0.0.0:9800->8080/tcp
db 0.0.0.0:1234->3000/tcp
jellyfin 0.0.0.0:8097->8096/tcp, [::]:8097->8096/tcp
arvio 10.4.0.5:9000->3000/tcp"""
        self.assertEqual(
            list(endpoints(services, "192.168.1.10")),
            [("arvio", "http://127.0.0.1:4330"), ("jellyfin", "http://127.0.0.1:8097")],
        )

    def test_tv_default_and_invalid_addresses(self):
        hosts = addresses("eth0 192.168.1.10/24")
        with patch("builtins.input", side_effect=["192.168.1.10", "192.168.1.255", ""]):
            self.assertEqual(
                choose_tv(hosts, "192.168.1.10", "192.168.1.23"), "192.168.1.23"
            )

    def test_busy_port(self):
        with patch("bootstrap.socket.socket") as sock:
            sock.return_value.__enter__.return_value.bind.side_effect = [
                OSError(),
                None,
            ]
            self.assertEqual(free_port("192.168.1.10"), 4333)
