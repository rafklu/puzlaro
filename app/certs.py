"""Local certificate authority and the server certificate.

The authority is created on the first visit, separately in every installation.
It may only sign local addresses and the name used on that first visit, so a
stolen key cannot be used to impersonate other sites.
"""

import ipaddress
import os
import secrets
import ssl
import threading
from datetime import datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

LOCAL_NETWORKS = [
    ipaddress.ip_network(n)
    for n in (
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "169.254.0.0/16",
        "100.64.0.0/10",
        "fc00::/7",
        "fe80::/10",
    )
]
LOCAL_SUFFIXES = ["local", "lan", "home", "internal", "localdomain", "home.arpa"]

CA_LIFETIME = timedelta(days=3650)
# iOS rejects server certificates valid for more than 825 days.
SERVER_LIFETIME = timedelta(days=800)
RENEW_BEFORE = timedelta(days=30)
CLOCK_SKEW = timedelta(days=1)
MAX_HOSTS = 20


class HostNotAllowed(Exception):
    """The authority is not allowed to sign this address."""


def _general_name(host: str) -> x509.GeneralName:
    try:
        return x509.IPAddress(ipaddress.ip_address(host))
    except ValueError:
        return x509.DNSName(host)


def _permitted_names(first_host: str) -> list[x509.GeneralName]:
    names: list[x509.GeneralName] = [x509.IPAddress(n) for n in LOCAL_NETWORKS]
    names += [x509.DNSName(s) for s in LOCAL_SUFFIXES]
    if not _permits(names, first_host):
        try:
            names.append(x509.IPAddress(ipaddress.ip_network(first_host)))
        except ValueError:
            names.append(x509.DNSName(first_host))
    return names


def is_local(host: str) -> bool:
    """Whether the address belongs to a home network, judging by itself alone."""
    names = [x509.IPAddress(n) for n in LOCAL_NETWORKS] + [x509.DNSName(s) for s in LOCAL_SUFFIXES]
    return _permits(names, host)


def _permits(names: list[x509.GeneralName], host: str) -> bool:
    wanted = _general_name(host)
    for name in names:
        if isinstance(wanted, x509.IPAddress) and isinstance(name, x509.IPAddress):
            if wanted.value in name.value:
                return True
        elif isinstance(wanted, x509.DNSName) and isinstance(name, x509.DNSName):
            if host == name.value or host.endswith("." + name.value):
                return True
    return False


def _write_private(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.unlink(missing_ok=True)
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as file:
        file.write(data)
    temporary.replace(path)


def _key_pem(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def _key_usage(*, signs_certificates: bool) -> x509.KeyUsage:
    return x509.KeyUsage(
        digital_signature=not signs_certificates,
        key_cert_sign=signs_certificates,
        crl_sign=signs_certificates,
        content_commitment=False,
        key_encipherment=False,
        data_encipherment=False,
        key_agreement=False,
        encipher_only=False,
        decipher_only=False,
    )


class CertStore:
    """Keeps both certificates on disk and a live TLS context.

    Reloading the certificate into the same context applies it to new
    connections without restarting the server.
    """

    def __init__(self, directory: Path):
        self.ca_path = directory / "ca.pem"
        self.server_path = directory / "server.pem"
        self.ssl_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ready = False
        self.hosts: list[str] = []
        self._ca: x509.Certificate | None = None
        self._ca_key: ec.EllipticCurvePrivateKey | None = None
        self._expires: datetime | None = None
        self._lock = threading.Lock()
        self._load()

    def ca_der(self) -> bytes:
        assert self._ca is not None
        return self._ca.public_bytes(serialization.Encoding.DER)

    def ensure(self, host: str, now: datetime) -> bool:
        """Make sure the certificate covers `host`. Returns True if it changed."""
        with self._lock:
            if self._ca is None:
                self._create_ca(host, now)
            if not self._permits(host):
                raise HostNotAllowed(host)
            if self.ready and host in self.hosts and now < self._expires - RENEW_BEFORE:
                return False
            hosts = self.hosts if host in self.hosts else [*self.hosts, host]
            self._issue(hosts[-MAX_HOSTS:], now)
            return True

    def _permits(self, host: str) -> bool:
        constraints = self._ca.extensions.get_extension_for_class(x509.NameConstraints)
        return _permits(constraints.value.permitted_subtrees, host)

    def _load(self) -> None:
        if not self.ca_path.exists():
            return
        data = self.ca_path.read_bytes()
        self._ca = x509.load_pem_x509_certificate(data)
        self._ca_key = serialization.load_pem_private_key(data, password=None)
        if self.server_path.exists():
            self._use_server_certificate()

    def _use_server_certificate(self) -> None:
        cert = x509.load_pem_x509_certificate(self.server_path.read_bytes())
        names = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        self.ssl_context.load_cert_chain(self.server_path)
        self.hosts = [str(name.value) for name in names]
        self._expires = cert.not_valid_after_utc
        self.ready = True

    def _create_ca(self, first_host: str, now: datetime) -> None:
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name(
            [x509.NameAttribute(NameOID.COMMON_NAME, f"Puzlaro CA {secrets.token_hex(2)}")]
        )
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - CLOCK_SKEW)
            .not_valid_after(now + CA_LIFETIME)
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(_key_usage(signs_certificates=True), critical=True)
            .add_extension(
                x509.NameConstraints(_permitted_names(first_host), excluded_subtrees=None),
                critical=True,
            )
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False
            )
            .sign(key, hashes.SHA256())
        )
        _write_private(self.ca_path, cert.public_bytes(serialization.Encoding.PEM) + _key_pem(key))
        self._ca, self._ca_key = cert, key

    def _issue(self, hosts: list[str], now: datetime) -> None:
        key = ec.generate_private_key(ec.SECP256R1())
        cert = (
            x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Puzlaro server")]))
            .issuer_name(self._ca.subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - CLOCK_SKEW)
            .not_valid_after(now + SERVER_LIFETIME)
            .add_extension(
                x509.SubjectAlternativeName([_general_name(h) for h in hosts]), critical=False
            )
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(_key_usage(signs_certificates=False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False
            )
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(self._ca_key.public_key()),
                critical=False,
            )
            .sign(self._ca_key, hashes.SHA256())
        )
        pem = serialization.Encoding.PEM
        _write_private(
            self.server_path, cert.public_bytes(pem) + self._ca.public_bytes(pem) + _key_pem(key)
        )
        self._use_server_certificate()
