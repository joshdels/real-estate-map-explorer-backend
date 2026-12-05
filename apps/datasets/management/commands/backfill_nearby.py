from django.core.management.base import BaseCommand, CommandError

from apps.datasets.models import AppDataset
from apps.datasets.nearby import sync_missing_nearby


class Command(BaseCommand):
    help = (
        "Fetch and store OpenStreetMap nearby places for listings in the current "
        "dataset. By default only listings without stored places are fetched; pass "
        "--force to refresh every listing."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Refresh every listing, even those that already have nearby places.",
        )

    def handle(self, *args, **options):
        dataset = AppDataset.objects.order_by("pk").first()
        if dataset is None:
            raise CommandError("The dataset has not been seeded yet.")
        summary = sync_missing_nearby(dataset.payload, force=options["force"])
        self.stdout.write(
            self.style.SUCCESS(
                f"Nearby places synced: {summary['places']} places across "
                f"{summary['listings']} listings."
            )
        )
