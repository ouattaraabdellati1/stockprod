from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from boutique.models import Invitation


class Command(BaseCommand):
    help = "Crée un code d'invitation à remettre à un commerçant : il lui sert une seule fois à créer sa boutique et à choisir son code secret."

    def add_arguments(self, parser):
        parser.add_argument("--note", default="", help="Pour qui ? Exemple : --note 'Boutique de Moussa'")
        parser.add_argument("--jours", type=int, default=7, help="Durée de validité en jours (7 par défaut)")

    def handle(self, *args, **options):
        invitation = Invitation.objects.create(note=options["note"], expire_le=timezone.now() + timedelta(days=options["jours"]))
        self.stdout.write(self.style.SUCCESS(f"Code d'invitation : {invitation.code_lisible}"))
        self.stdout.write(f"Valable {options['jours']} jours, une seule fois. Le commerçant l'écrit sur la page « Créer ma boutique ».")
