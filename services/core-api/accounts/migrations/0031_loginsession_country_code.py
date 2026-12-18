from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0030_email_setup_challenge")]

    operations = [
        migrations.AddField(
            model_name="loginsession",
            name="country_code",
            field=models.CharField(max_length=2, null=True, blank=True),
        ),
    ]
