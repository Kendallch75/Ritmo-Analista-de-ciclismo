from django.core.management.base import BaseCommand

from cycling.services import ensure_defaults


class Command(BaseCommand):
    help = "Crea perfiles y almacenamiento predeterminados."

    def handle(self, *args, **options):
        ensure_defaults()
        self.stdout.write(self.style.SUCCESS("Datos locales preparados."))
