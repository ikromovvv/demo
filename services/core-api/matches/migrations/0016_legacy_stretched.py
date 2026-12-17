"""Relabel exports from the pre-Studio POV release. Earlier 4:3 rows require a media audit."""
import hashlib
import json

from django.db import migrations


def relabel(apps, schema_editor, old="4:3", new="4:3-stretched"):
    clips = apps.get_model("matches", "Clip").objects.using(schema_editor.connection.alias)
    for clip in clips.filter(options__format=old).iterator(chunk_size=500):
        if "template" in clip.options or "victim_pov" not in clip.options:
            continue
        options = {**clip.options, "format": new}
        keyed = {k: v for k, v in options.items() if k != "victim_pov" or v}
        key = hashlib.sha1(json.dumps(keyed, sort_keys=True).encode()).hexdigest()[:16]
        if clip.options_key.endswith(":kills"):
            key += ":kills"
        clips.filter(pk=clip.pk).update(options=options, options_key=key)


def restore(apps, schema_editor):
    relabel(apps, schema_editor, "4:3-stretched", "4:3")


class Migration(migrations.Migration):
    dependencies = [("matches", "0015_clip_sources")]
    operations = [migrations.RunPython(relabel, restore)]
