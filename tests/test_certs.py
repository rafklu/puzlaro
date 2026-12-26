import ipaddress
import ssl
from datetime import UTC, datetime, timedelta

import pytest
from cryptography import x509
from cryptography.x509.oid import ExtendedKeyUsageOID

from app.certs import MAX_HOSTS, CertStore, HostNotAllowed

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)


def leaf(store: CertStore) -> x509.Certificate:
    return x509.load_pem_x509_certificate(store.server_path.read_bytes())


def test_nothing_exists_before_the_first_visit(tmp_path):
    store = CertStore(tmp_path / "certs")
    assert not store.ready
    assert store.hosts == []


def test_first_visit_creates_ca_and_certificate(tmp_path):
    store = CertStore(tmp_path)
    assert store.ensure("192.168.1.20", NOW) is True
    assert store.ready
    assert store.hosts == ["192.168.1.20"]
    names = leaf(store).extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert names.get_values_for_type(x509.IPAddress) == [ipaddress.ip_address("192.168.1.20")]


def test_same_host_does_not_change_the_certificate(tmp_path):
    store = CertStore(tmp_path)
    store.ensure("192.168.1.20", NOW)
    before = store.server_path.read_bytes()
    assert store.ensure("192.168.1.20", NOW) is False
    assert store.server_path.read_bytes() == before


def test_new_host_is_added_and_ca_stays(tmp_path):
    store = CertStore(tmp_path)
    store.ensure("192.168.1.20", NOW)
    ca = store.ca_der()
    assert store.ensure("puzlaro.local", NOW) is True
    assert store.hosts == ["192.168.1.20", "puzlaro.local"]
    assert store.ca_der() == ca


def test_restart_keeps_ca_and_hosts(tmp_path):
    first = CertStore(tmp_path)
    first.ensure("192.168.1.20", NOW)
    second = CertStore(tmp_path)
    assert second.ready
    assert second.hosts == ["192.168.1.20"]
    assert second.ca_der() == first.ca_der()
    assert second.ensure("192.168.1.20", NOW) is False


def test_every_installation_has_its_own_ca(tmp_path):
    a, b = CertStore(tmp_path / "a"), CertStore(tmp_path / "b")
    a.ensure("10.0.0.5", NOW)
    b.ensure("10.0.0.5", NOW)
    assert a.ca_der() != b.ca_der()


def test_certificate_meets_ios_requirements(tmp_path):
    store = CertStore(tmp_path)
    store.ensure("10.0.0.5", NOW)
    cert = leaf(store)
    assert cert.not_valid_after_utc - cert.not_valid_before_utc <= timedelta(days=825)
    usage = cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    assert ExtendedKeyUsageOID.SERVER_AUTH in usage


def test_certificate_is_renewed_before_it_expires(tmp_path):
    store = CertStore(tmp_path)
    store.ensure("10.0.0.5", NOW)
    end = leaf(store).not_valid_after_utc
    assert store.ensure("10.0.0.5", end - timedelta(days=60)) is False
    assert store.ensure("10.0.0.5", end - timedelta(days=5)) is True
    assert leaf(store).not_valid_after_utc > end


@pytest.mark.parametrize("host", ["example.com", "8.8.8.8", "nas", "local.example.com"])
def test_foreign_names_are_refused_once_ca_exists(tmp_path, host):
    store = CertStore(tmp_path)
    store.ensure("192.168.1.20", NOW)
    with pytest.raises(HostNotAllowed):
        store.ensure(host, NOW)
    assert store.hosts == ["192.168.1.20"]


@pytest.mark.parametrize("host", ["puzzle.example.com", "nas", "2a02::5"])
def test_name_from_the_first_visit_is_allowed(tmp_path, host):
    store = CertStore(tmp_path)
    store.ensure(host, NOW)
    assert store.ensure("192.168.1.20", NOW) is True
    assert store.hosts == [host, "192.168.1.20"]


def test_number_of_hosts_is_limited(tmp_path):
    store = CertStore(tmp_path)
    for i in range(MAX_HOSTS + 2):
        store.ensure(f"10.0.0.{i + 1}", NOW)
    assert len(store.hosts) == MAX_HOSTS
    assert store.hosts[-1] == f"10.0.0.{MAX_HOSTS + 2}"


def handshake(server_context: ssl.SSLContext, client_context: ssl.SSLContext, host: str) -> None:
    a, b = ssl.MemoryBIO(), ssl.MemoryBIO()
    c = client_context.wrap_bio(a, b, server_hostname=host)
    d = server_context.wrap_bio(b, a, server_side=True)
    for _ in range(5):
        for side in (c, d):
            try:
                side.do_handshake()
            except ssl.SSLWantReadError:
                pass


def test_client_that_trusts_the_ca_accepts_ip_and_name(tmp_path):
    store = CertStore(tmp_path)
    now = datetime.now(UTC)
    store.ensure("192.168.1.20", now)
    store.ensure("puzlaro.local", now)
    client = ssl.create_default_context(cadata=store.ca_der())
    handshake(store.ssl_context, client, "192.168.1.20")
    handshake(store.ssl_context, client, "puzlaro.local")
    with pytest.raises(ssl.SSLCertVerificationError):
        handshake(store.ssl_context, client, "192.168.1.21")


def test_ca_cannot_sign_for_foreign_names(tmp_path):
    """Even with the authority key, a site outside the home cannot be impersonated."""
    store = CertStore(tmp_path)
    now = datetime.now(UTC)
    store.ensure("192.168.1.20", now)
    store._issue(["bank.example.com"], now)
    client = ssl.create_default_context(cadata=store.ca_der())
    with pytest.raises(ssl.SSLCertVerificationError, match="permitted subtree"):
        handshake(store.ssl_context, client, "bank.example.com")
