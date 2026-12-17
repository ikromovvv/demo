from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("matches", "0017_coach_drill_completion")]

    operations = [
        migrations.AddField(
            model_name="clip",
            name="operator_claim",
            field=models.BooleanField(null=True),
        ),
    ]
