"""Generate a seven-day localhost leaf certificate. Does not change Windows trust."""
from datetime import datetime, timedelta, timezone
import secrets
import sys

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from native_faceit import DATA, ROOT


def main():
    if sys.platform != "win32":
        sys.exit("This profile requires Windows DPAPI.")
    sys.path.insert(0, str(ROOT / "services/render-agent"))
    import secure_store
    secure_store.ENTROPY = b"demolens-local-v1"
    DATA.mkdir(parents=True, exist_ok=True)
    if any((DATA / ("localhost." + ext)).exists() for ext in ("cer", "pem", "key", "dpapi")):
        sys.exit("Move the old localhost certificate files aside before renewal.")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.now(timezone.utc)
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(minutes=1))
            .not_valid_after(now + timedelta(days=7))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), True)
            .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), False)
            .add_extension(x509.KeyUsage(True, False, True, False, False, False, False, False, False), True)
            .sign(key, hashes.SHA256()))
    pw = secrets.token_hex(32).encode()
    files = {
        "localhost.cer": cert.public_bytes(serialization.Encoding.DER),
        "localhost.pem": cert.public_bytes(serialization.Encoding.PEM),
        "localhost.key": key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.BestAvailableEncryption(pw)),
        "localhost.dpapi": secure_store._crypt(pw, True),
    }
    for filename, raw in files.items():
        with (DATA / filename).open("xb") as stream:
            stream.write(raw)
    print("Windows thumbprint", cert.fingerprint(hashes.SHA1()).hex().upper())


if __name__ == "__main__":
    main()
