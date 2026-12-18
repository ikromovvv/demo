from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("matches", "0022_reels")]

    operations = [
        migrations.AddField(
            model_name="steamhistoryaccess",
            name="last_checked_at",
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
        migrations.AddField(
            model_name="steamhistoryaccess",
            name="detected",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="steamhistoryaccess",
            name="discovery_status",
            field=models.CharField(default="never", max_length=24),
        ),
    ]
