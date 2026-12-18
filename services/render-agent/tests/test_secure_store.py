import base64
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import secure_store


DEVICE = {"access": "synthetic-access", "refresh": "synthetic-refresh", "expires_at": 123.5}


class SecureStoreTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.directory / "device.json"

    def test_legacy_data_loads_and_retains_its_values(self):
        device = {**DEVICE, "legacy_metadata": "keep"}
        self.path.write_text(json.dumps(device), encoding="utf-8")
        self.assertEqual(secure_store.load_with_protection(self.path), (device, False))

    def test_bad_documents_do_not_produce_credentials(self):
        for raw in (
            b"\xff", b"null", b"[]", b"293", b"\"text\"", b"{}",
            b'{"access":"a","access":"b","refresh":"r","expires_at":1}',
            b'{"access":"a","refresh":"r","expires_at":NaN}',
            b'{"access":"a","refresh":"r","expires_at":1e999}',
            json.dumps({**DEVICE, "expires_at": True}).encode(),
            json.dumps({**DEVICE, "expires_at": "123"}).encode(),
            json.dumps({**DEVICE, "access": 3}).encode(),
            json.dumps({**DEVICE, "access": "injected\r\nheader"}).encode(),
            json.dumps({**DEVICE, "refresh": " \t "}).encode(),
            json.dumps({**DEVICE, "dpapi": "bad!"}).encode(),
        ):
            with self.subTest(raw=raw):
                self.path.write_bytes(raw)
                self.assertEqual(secure_store.load_with_protection(self.path), ({}, False))

    def test_bad_save_keeps_existing_file(self):
        self.path.write_bytes(b"previous")
        with self.assertRaisesRegex(ValueError, "Invalid device credential"):
            secure_store.save(self.path, {**DEVICE, "expires_at": float("inf")})
        self.assertEqual(self.path.read_bytes(), b"previous")
        self.assertEqual(list(self.directory.iterdir()), [self.path])

    def test_size_limit_bounds_read_and_rejects_oversized_save(self):
        limit = secure_store.MAX_CREDENTIAL_BYTES
        previous = json.dumps(DEVICE).encode()
        self.path.write_bytes(previous + b" " * limit)
        self.assertEqual(secure_store.load(self.path), {})
        self.path.write_bytes(previous)
        with patch.object(secure_store, "_crypt") as crypt:
            with self.assertRaisesRegex(ValueError, "exceeds size limit"):
                secure_store.save(self.path, {**DEVICE, "metadata": "x" * limit})
            crypt.assert_not_called()
        self.assertEqual(self.path.read_bytes(), previous)

    @unittest.skipIf(os.name == "nt", "POSIX owner-only file modes")
    def test_staged_and_replaced_file_are_owner_only(self):
        self.path.write_bytes(b"previous")
        self.path.chmod(0o644)
        real_sync = os.fsync

        def inspect_staged(fd):
            self.assertEqual(stat.S_IMODE(os.fstat(fd).st_mode), 0o600)
            self.assertEqual(self.path.read_bytes(), b"previous")
            self.assertEqual(len(list(self.directory.glob(".device.json.*.tmp"))), 1)
            real_sync(fd)

        with patch.object(secure_store.os, "fsync", side_effect=inspect_staged) as fsync:
            secure_store.save(self.path, DEVICE)
        fsync.assert_called_once()
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(secure_store.load_with_protection(self.path), (DEVICE, False))
        self.assertEqual(list(self.directory.iterdir()), [self.path])

    def test_fsync_or_replace_error_keeps_previous_file_and_cleans_staging(self):
        previous = json.dumps({**DEVICE, "expires_at": 10.0}).encode()
        self.path.write_bytes(previous)
        fault = OSError("simulated write failure")
        for owner, method in ((secure_store.os, "fsync"), (Path, "replace")):
            with self.subTest(method=method), patch.object(owner, method, side_effect=fault):
                with self.assertRaises(OSError) as raised:
                    secure_store.save(self.path, DEVICE)
                self.assertIs(raised.exception, fault)
                self.assertEqual(self.path.read_bytes(), previous)
                self.assertEqual(list(self.directory.iterdir()), [self.path])

    def test_encryption_precedes_staging_and_decryption_detects_format(self):
        real_temp = tempfile.NamedTemporaryFile
        encrypt = Mock(return_value=b"protected fixture")

        def stage(*args, **kwargs):
            encrypt.assert_called_once_with(json.dumps(DEVICE).encode(), True)
            return real_temp(*args, **kwargs)

        with patch.object(secure_store, "available", return_value=True), patch.object(
            secure_store, "_crypt", encrypt
        ), patch.object(secure_store, "NamedTemporaryFile", side_effect=stage):
            secure_store.save(self.path, DEVICE)
            doc = json.loads(self.path.read_bytes())
            self.assertEqual(doc, {"v": 2, "dpapi": base64.b64encode(b"protected fixture").decode()})
            encrypt.return_value = json.dumps(DEVICE).encode()
            self.assertEqual(secure_store.load_with_protection(self.path), (DEVICE, True))
            encrypt.assert_called_with(b"protected fixture", False)

    def test_invalid_envelope_is_rejected_before_decryption(self):
        for doc in (
            {"v": 2}, {"dpapi": "YQ=="}, {"v": 1, "dpapi": "YQ=="},
            {"v": 2.0, "dpapi": "YQ=="}, {"v": 2, "dpapi": []},
            {"v": 2, "dpapi": ""}, {"v": 2, "dpapi": "abcd!"},
            {"v": 2, "dpapi": "YQ==", **DEVICE},
        ):
            self.path.write_text(json.dumps(doc), encoding="utf-8")
            with self.subTest(doc=doc), patch.object(secure_store, "available", return_value=True), patch.object(
                secure_store, "_crypt"
            ) as crypt:
                self.assertEqual(secure_store.load_with_protection(self.path), ({}, False))
                crypt.assert_not_called()

    def test_decrypted_payload_is_validated_and_protect_failure_preserves_existing_file(self):
        encoded = json.dumps({"v": 2, "dpapi": "YQ=="}).encode()
        self.path.write_bytes(encoded)
        with patch.object(secure_store, "available", return_value=True), patch.object(
            secure_store, "_crypt", return_value=b"[]"
        ) as crypt:
            self.assertEqual(secure_store.load(self.path), {})
            crypt.side_effect = OSError("simulated DPAPI failure")
            self.assertEqual(secure_store.load(self.path), {})
            with self.assertRaises(OSError):
                secure_store.save(self.path, DEVICE)
        self.assertEqual(self.path.read_bytes(), encoded)
        self.assertEqual(list(self.directory.iterdir()), [self.path])

    @unittest.skipUnless(os.name == "nt", "Requires Windows DPAPI")
    def test_native_dpapi_round_trip_rejects_modified_ciphertext(self):
        secure_store.save(self.path, DEVICE)
        self.assertEqual(secure_store.load_with_protection(self.path), (DEVICE, True))
        raw = self.path.read_bytes()
        self.assertNotIn(DEVICE["refresh"].encode(), raw)
        doc = json.loads(raw)
        ciphertext = bytearray(base64.b64decode(doc["dpapi"]))
        ciphertext[len(ciphertext) // 2] ^= 1
        doc["dpapi"] = base64.b64encode(ciphertext).decode()
        self.path.write_text(json.dumps(doc), encoding="utf-8")
        self.assertEqual(secure_store.load(self.path), {})
