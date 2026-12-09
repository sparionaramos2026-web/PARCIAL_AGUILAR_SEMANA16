import time

from django.core.management.base import BaseCommand

from facturacion.services import reenviar_pendientes


class Command(BaseCommand):
    help = "Reintenta los comprobantes pendientes (RF-19). Con --cada N se repite cada N segundos."

    def add_arguments(self, parser):
        parser.add_argument("--cada", type=int, default=0, help="Segundos entre ejecuciones (0 = una vez)")

    def handle(self, *args, cada, **opts):
        while True:
            for c in reenviar_pendientes():
                self.stdout.write(f"{c.codigo}: {c.estado}")
            if not cada:
                break
            time.sleep(cada)
