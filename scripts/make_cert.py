"""Create a self-signed TLS certificate for local HTTPS (encryption in transit).
  python scripts/make_cert.py   -> config/certs/localhost.crt + localhost.key (valid 365 days)"""
import pathlib, datetime, ipaddress
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa

CERTS = pathlib.Path(__file__).resolve().parents[1] / "config" / "certs"


def make(force=False):
    CERTS.mkdir(parents=True, exist_ok=True)
    crt, key = CERTS / "localhost.crt", CERTS / "localhost.key"
    if crt.exists() and key.exists() and not force:
        return crt, key
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost"),
                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "EarthScape Climate Agency (eProject demo)")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(minutes=1))
            .not_valid_after(now + datetime.timedelta(days=365))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
            .sign(k, hashes.SHA256()))
    crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))
    return crt, key


if __name__ == "__main__":
    c, k = make(force=True); print("Certificate:", c, "\nPrivate key:", k)
