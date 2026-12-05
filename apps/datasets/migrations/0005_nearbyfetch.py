import django.contrib.gis.db.models.fields
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("datasets", "0004_nearbyplace")]

    operations = [
        migrations.CreateModel(
            name="NearbyFetch",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("property_id", models.CharField(max_length=120, unique=True)),
                ("center", django.contrib.gis.db.models.fields.PointField(srid=4326)),
                ("radius_m", models.PositiveIntegerField(default=1500)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("ready", "Ready"), ("empty", "Empty"), ("failed", "Failed")], default="pending", max_length=20)),
                ("attempts", models.PositiveIntegerField(default=0)),
                ("retry_after", models.DateTimeField(blank=True, null=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "nearby fetch", "verbose_name_plural": "nearby fetches", "ordering": ("property_id",)},
        )
    ]
