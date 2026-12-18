import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0029_teammembership_private_default")]

    operations = [
        migrations.CreateModel(
            name="EmailSetupChallenge",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("email", models.EmailField(max_length=254)),
                ("session_key", models.CharField(max_length=64)),
                ("code_hash", models.CharField(max_length=64)),
                ("sent_at", models.DateTimeField()),
                ("window_started_at", models.DateTimeField()),
                ("send_count", models.PositiveSmallIntegerField()),
                ("failed_attempts", models.PositiveSmallIntegerField(default=0)),
                ("confirmed", models.BooleanField(default=False)),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
            ],
        ),
    ]
