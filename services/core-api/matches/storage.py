"""Keep the native parser's filesystem boundary local even with remote storage."""
import hashlib
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from botocore.exceptions import ClientError, HTTPClientError, ConnectionError as StorageConnectionError


@contextmanager
def parser_path(demo):
    try:
        path = demo.file.path
    except NotImplementedError:
        path = None
    if path is not None:
        yield path
        return
    with TemporaryDirectory(prefix="demolens-") as folder:
        target = Path(folder) / "match.dem"
        digest = hashlib.sha256()
        try:
            with demo.file.open("rb") as src, target.open("wb") as dst:
                for chunk in src.chunks(1024 * 1024):
                    digest.update(chunk)
                    dst.write(chunk)
        except (StorageConnectionError, HTTPClientError) as exc:
            raise ConnectionError("Object store unavailable") from exc
        except ClientError as exc:
            code = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
            if code >= 500 or code == 429:
                raise ConnectionError("Object store temporarily unavailable") from exc
            raise
        if digest.hexdigest() != demo.sha256:
            raise ValueError("file hash changed after upload")
        yield str(target)
