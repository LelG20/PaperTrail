from django.core.management.base import BaseCommand

from ledger.seed import seed


class Command(BaseCommand):
    help = "Load synthetic demo data (no-op if data exists)."

    def handle(self, *a, **k):
        seed()
        self.stdout.write("seeded")
