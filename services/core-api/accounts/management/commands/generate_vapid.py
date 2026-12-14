import base64
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.core.management.base import BaseCommand, CommandError


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def make_pair() -> tuple[str, str]:
    """(public, private) as unpadded base64url: the public key is the 65-byte uncompressed point browsers want as
    applicationServerKey, the private key the raw 32-byte scalar pywebpush accepts."""
    key = ec.generate_private_key(ec.SECP256R1())
    public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    private = key.private_numbers().private_value.to_bytes(32, "big")
    return b64(public), b64(private)


class Command(BaseCommand):
    help = ("Create a VAPID key pair for Web Push. With --env-file the keys are appended to that file and the private key is not printed; "
            "otherwise both are printed (copy them into the server's environment).")

    def add_arguments(self, parser):
        parser.add_argument("--env-file", help="append VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY to this .env file")

    def handle(self, *args, **opts):
        public, private = make_pair()
        path = opts.get("env_file")
        if not path:
            self.stdout.write(f"VAPID_PUBLIC_KEY={public}\nVAPID_PRIVATE_KEY={private}")
            return
        p = Path(path)
        if p.exists() and "VAPID_PRIVATE_KEY=" in p.read_text(encoding="utf-8"):
            raise CommandError(f"{p} already has VAPID keys; remove them first if you really want new ones (existing subscriptions would stop working).")
        with p.open("a", encoding="utf-8", newline="\n") as f:
            f.write(f"\nVAPID_PUBLIC_KEY={public}\nVAPID_PRIVATE_KEY={private}\n")
        self.stdout.write(f"Keys written to {p} (private key not shown). Public key length {len(public)}.")
