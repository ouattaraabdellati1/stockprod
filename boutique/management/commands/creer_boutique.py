from django.core.management.base import BaseCommand, CommandError

from boutique.models import EMPLOYE, GERANT, Boutique, Produit, enregistrer_entree


class Command(BaseCommand):
    help = (
        "Crée une boutique avec le code secret du gérant (et de l'employé) et affiche son code boutique. "
        "Exemple : python manage.py creer_boutique 'Alimentation Wend-Kouni' 1234 --employe 5678. "
        "Pour un autre commerçant, il vaut mieux lui donner un code d'invitation (creer_invitation) : il crée sa boutique lui-même."
    )

    def add_arguments(self, parser):
        parser.add_argument("nom")
        parser.add_argument("pin_gerant", help="4 chiffres")
        parser.add_argument("--employe", help="Code employé, 4 chiffres (facultatif)")
        parser.add_argument("--demo", action="store_true", help="Ajoute quelques produits d'exemple")

    def handle(self, *args, **options):
        boutique = Boutique(nom=options["nom"])
        try:
            boutique.definir_pin(GERANT, options["pin_gerant"])
            if options["employe"]:
                boutique.definir_pin(EMPLOYE, options["employe"])
        except ValueError as e:
            raise CommandError(str(e))
        boutique.save()
        if options["demo"]:
            exemples = [
                ("Riz 25kg", 12000, 13500, 18),
                ("Huile 5L", 4800, 5500, 4),
                ("Sucre 1kg", 700, 850, 24),
                ("Spaghetti", 400, 500, 30),
                ("Lait Bonnet Rouge", 650, 800, 3),
                ("Savon BF", 250, 350, 0),
            ]
            for nom, achat, vente, stock in exemples:
                p = Produit.objects.create(boutique=boutique, nom=nom, prix_achat=achat, prix_vente=vente)
                if stock:
                    enregistrer_entree(p, stock, "Stock de départ")
        self.stdout.write(self.style.SUCCESS(f"Boutique « {boutique.nom} » créée. CODE BOUTIQUE : {boutique.code}"))
