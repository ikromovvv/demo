"""Run a disposable PostgreSQL 16 or 18 and local Django media restore drill."""
import argparse
from contextlib import closing, contextmanager
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from time import monotonic
from urllib.parse import urlsplit

API = Path(__file__).resolve().parents[1] / "services" / "core-api"
POSTGRES_BIN = Path("/Library/PostgreSQL/18/bin")
SOURCE = "drill_source"
TARGET = "drill_target"
USER = "restore_drill"
PORT = "5432"  # The unique socket directory isolates it from other servers.
DEMO_BYTES = b"synthetic restore drill demo\n"
CLIP_BYTES = b"0123456789"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def clean_env(workspace):
    return {
        "HOME": str(workspace), "TMPDIR": str(workspace), "LC_ALL": "C",
        "DJANGO_LOAD_DOTENV": "0",
    }


def run(*args, env, timeout=120):
    return subprocess.run(
        [str(arg) for arg in args],
        env=env, cwd=env["HOME"], check=True, timeout=timeout, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    ).stdout


def find_tools(bin_dir):
    if bin_dir is None:
        initdb = shutil.which("initdb")
        bin_dir = Path(initdb).absolute().parent if initdb else POSTGRES_BIN
    bin_dir = bin_dir.resolve()
    names = ("initdb", "pg_ctl", "postgres", "createdb", "pg_dump", "pg_restore")
    for name in names:
        require(os.access(bin_dir / name, os.X_OK), f"Missing executable {bin_dir / name}")
    return bin_dir


@contextmanager
def stage(label):
    start = monotonic()
    print(f"{label}…", flush=True)
    yield
    print(f"{label} complete ({monotonic() - start:.2f} s)", flush=True)


def server_version(output):
    match = re.match(r"postgres \(PostgreSQL\) ((?:16|18)\.\d+)(?:\s|$)", output)
    require(match, "Expected PostgreSQL 16 or 18")
    return match.group(1)


@contextmanager
def cluster(bin_dir):
    # Keep well below the Unix socket path limit, even with a long caller TMPDIR.
    workspace = Path(tempfile.mkdtemp(prefix="dl-drill-", dir="/tmp"))
    data = workspace / "pg"
    socket_dir = workspace / "socket"
    env = clean_env(workspace)
    try:
        version = server_version(run(bin_dir / "postgres", "--version", env=env))
        socket_dir.mkdir(mode=0o700)
        run(bin_dir / "initdb", "-D", data, "-U", USER, "--auth-local=trust",
            "--auth-host=reject", "--encoding=UTF8", "--locale=C", env=env)
        with (data / "postgresql.conf").open("a", encoding="utf-8") as config:
            config.write(
                f"\nlisten_addresses = ''\nport = {PORT}\n"
                f"unix_socket_directories = '{socket_dir}'\nunix_socket_permissions = 0700\n"
            )
        with stage(f"Start PostgreSQL {version}"):
            run(bin_dir / "pg_ctl", "-D", data, "-l", workspace / "postgres.log",
                "-w", "-t", "20", "start", env=env)
        yield workspace, socket_dir, {
            **env, "PGHOST": str(socket_dir), "PGPORT": PORT, "PGUSER": USER,
        }
    finally:
        try:
            if (data / "postmaster.pid").is_file():
                run(bin_dir / "pg_ctl", "-D", data, "-w", "-t", "20",
                    "-m", "fast", "stop", env=env)
        except (OSError, subprocess.SubprocessError, KeyboardInterrupt):
            print(f"Cluster shutdown failed. Preserved {workspace} for inspection.", file=sys.stderr)
            raise
        else:
            shutil.rmtree(workspace)


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def digest_tree(root):
    result = {}
    pending = [root]
    while pending:
        path = pending.pop()
        info = path.lstat()
        # Check the root too, before traversing any directory junctions.
        reparse = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        require(not stat.S_ISLNK(info.st_mode) and not reparse, f"Media symlink or reparse point found: {path}")
        if stat.S_ISDIR(info.st_mode):
            pending.extend(path.iterdir())
        else:
            require(path != root and stat.S_ISREG(info.st_mode), f"Unexpected media entry: {path}")
            result[path.relative_to(root).as_posix()] = sha256(path)
    return result


def restore_media(backup, target, checksums):
    require(digest_tree(backup) == checksums, "Backup media checksums differ from source")
    shutil.copytree(backup, target)
    require(digest_tree(target) == checksums, "Restored media checksums differ from source")


def restore_database(bin_dir, pg_env, archive, checksum):
    require(sha256(archive) == checksum, "Database archive checksum differs")
    run(bin_dir / "createdb", "-T", "template0", TARGET, env=pg_env)
    run(bin_dir / "pg_restore", "--single-transaction", "--no-owner", "--no-acl",
        "-d", TARGET, archive, env=pg_env)


def verify_connection(cursor, database, data):
    cursor.execute("SELECT current_database(), current_setting('data_directory')")
    active_db, data_dir = cursor.fetchone()
    require(active_db == database and Path(data_dir).resolve() == data.resolve(),
            "Django is connected outside the expected drill database or cluster")


def django_setup(socket_dir, database, media):
    sys.path.insert(0, str(API))
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"

    import django
    from config import settings
    from django.db import connection

    settings.DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": database, "USER": USER, "HOST": str(socket_dir), "PORT": PORT,
    }}
    settings.MEDIA_ROOT = media
    settings.ALLOWED_HOSTS = ["testserver"]
    django.setup()
    with connection.cursor() as cursor:
        verify_connection(cursor, database, socket_dir.parent / "pg")


def django_phase(socket_dir, database, media):
    require(database in (SOURCE, TARGET), "Unknown drill database")
    django_setup(Path(socket_dir), database, Path(media))
    if database == SOURCE:
        from django.core.management import call_command

        call_command("migrate", interactive=False, verbosity=0)
        create_fixture()
    else:
        verify_fixture()


def create_fixture():
    from django.contrib.auth import get_user_model
    from django.core.files.base import ContentFile
    from matches.models import Clip, Demo, DemoUpload, Match

    owner = get_user_model().objects.create_user(username=USER)
    demo = Demo(
        sha256=hashlib.sha256(DEMO_BYTES).hexdigest(), original_name="drill.dem",
        size_bytes=len(DEMO_BYTES), status=Demo.Status.ANALYZED,
    )
    demo.file.save("drill.dem", ContentFile(DEMO_BYTES))
    DemoUpload.objects.create(user=owner, demo=demo)
    match = Match.objects.create(demo=demo, map_name="de_drill", rounds_played=1,
                                 rating_formula="drill")
    clip = Clip(
        match=match, requested_by=owner, kind=Clip.Kind.ROUND, round_number=1,
        player_name=USER, start_tick=0, end_tick=64, status=Clip.Status.READY,
        size_bytes=len(CLIP_BYTES),
    )
    clip.file.save("drill.mp4", ContentFile(CLIP_BYTES))


def verify_fixture():
    from django.contrib.auth import get_user_model
    from django.test import Client
    from config.media import clip_url
    from matches.models import Clip, DemoUpload

    owner = get_user_model().objects.get(username=USER)
    upload = DemoUpload.objects.select_related("demo__match").get(user=owner)
    demo = upload.demo
    require(demo.match.map_name == "de_drill" and demo.match.rounds_played == 1,
            "Restored match metadata differs")
    require(demo.sha256 == hashlib.sha256(DEMO_BYTES).hexdigest(), "Restored demo hash differs")
    clip = Clip.objects.get(match=demo.match, requested_by=owner, status=Clip.Status.READY)
    for record, expected in ((demo, DEMO_BYTES), (clip, CLIP_BYTES)):
        with record.file.open("rb") as stream:
            require(record.size_bytes == len(expected) and stream.read() == expected,
                    "Restored file differs from fixture")

    client = Client()
    url = clip_url(clip)
    with closing(client.get(url, HTTP_RANGE="bytes=2-4")) as response:
        require(response.status_code == 206, "Signed clip Range did not return HTTP 206")
        require(response["Content-Range"] == f"bytes 2-4/{len(CLIP_BYTES)}"
                and response["Cache-Control"] == "private, no-store"
                and b"".join(response.streaming_content) == CLIP_BYTES[2:5],
                "Signed clip Range returned unexpected content")
    for path in (urlsplit(url).path, f"/media/{demo.file.name}"):
        require(client.get(path).status_code == 404, "Private media served without a ticket")


def run_django(workspace, socket_dir, database, media):
    # A fresh isolated interpreter per database prevents Django connection and storage reuse.
    code = "import runpy, sys; runpy.run_path(sys.argv[1])['django_phase'](*sys.argv[2:])"
    run(sys.executable, "-I", "-B", "-c", code, __file__, socket_dir, database, media,
        env=clean_env(workspace))


def drill(bin_dir):
    start = monotonic()
    with cluster(bin_dir) as (workspace, socket_dir, pg_env):
        source_media = workspace / "source-media"
        backup_media = workspace / "backup-media"
        target_media = workspace / "target-media"
        archive = workspace / "source.dump"
        manifest = workspace / "media-sha256.json"

        with stage("Migrate and seed source"):
            run(bin_dir / "createdb", SOURCE, env=pg_env)
            run_django(workspace, socket_dir, SOURCE, source_media)
        with stage("Back up database and media"):
            run(bin_dir / "pg_dump", "-Fc", "-f", archive, SOURCE, env=pg_env)
            checksums = digest_tree(source_media)
            require(len(checksums) == 2, "Expected two source media files")
            manifest.write_text(json.dumps({
                "database": sha256(archive), "media": checksums,
            }), encoding="utf-8")
            shutil.copytree(source_media, backup_media)
        with stage("Restore into fresh database and media directory"):
            checksums = json.loads(manifest.read_text(encoding="utf-8"))
            restore_database(bin_dir, pg_env, archive, checksums["database"])
            restore_media(backup_media, target_media, checksums["media"])
        with stage("Verify recovered relationships and private Range playback"):
            run_django(workspace, socket_dir, TARGET, target_media)
    print(f"Local restore drill passed ({monotonic() - start:.2f} s including shutdown and cleanup).")


def interrupt(signum, frame):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pg-bin", type=Path, help="PostgreSQL 16 or 18 binary directory")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, interrupt)
    try:
        drill(find_tools(args.pg_bin))
    except (OSError, RuntimeError, subprocess.SubprocessError, KeyboardInterrupt) as error:
        output = getattr(error, "stdout", None)
        if output:
            print(output, file=sys.stderr)
        parser.exit(1, f"Restore drill failed: {str(error) or 'interrupted'}\n")


if __name__ == "__main__":
    main()
