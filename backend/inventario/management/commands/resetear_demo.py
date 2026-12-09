from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Devuelve la base al estado inicial de la demo."

    def handle(self, *args, **opts):
        call_command("cargar_demo", reset=True)
