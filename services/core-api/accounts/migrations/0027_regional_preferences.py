from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0026_mobile_push_session_cascade")]
    operations = [
        # Preserve the time zone of accounts created before automatic detection was available.
        migrations.AddField(
            model_name="user", name="timezone_auto",
            field=models.BooleanField(db_default=False, default=False),
        ),
        migrations.AlterField(
            model_name="user", name="timezone_auto",
            field=models.BooleanField(db_default=True, default=True),
        ),
        migrations.AddField(
            model_name="user", name="region",
            field=models.CharField(blank=True, db_default="", default="", max_length=2),
        ),
        migrations.AddField(
            model_name="user", name="hour_cycle",
            field=models.CharField(
                choices=[("auto", "Automatic"), ("h12", "12-hour"), ("h23", "24-hour")],
                db_default="auto", default="auto", max_length=4,
            ),
        ),
    ]
