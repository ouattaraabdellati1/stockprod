from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from boutique.models import Boutique, MouvementStock, Produit, Vente


class Command(BaseCommand):
    help = (
        "Remet UNE boutique à zéro avant le vrai démarrage (après les essais). "
        "Efface ses ventes et ses mouvements de stock, et met le stock de chaque produit à 0. "
        "Avec --tout, efface aussi ses produits. Les codes et le nom de la boutique sont gardés. "
        "Ajoutez --oui pour confirmer."
    )

    def add_arguments(self, parser):
        parser.add_argument("--boutique", help="Code de la boutique (5 chiffres). Obligatoire s'il y a plusieurs boutiques.")
        parser.add_argument("--tout", action="store_true", help="Efface aussi tous les produits de cette boutique")
        parser.add_argument("--oui", action="store_true", help="Confirme : sans cela, rien n'est effacé")

    @transaction.atomic
    def handle(self, *args, **options):
        boutiques = Boutique.objects.all()
        if options["boutique"]:
            boutiques = boutiques.filter(code=options["boutique"])
        if not boutiques.exists():
            raise CommandError("Boutique introuvable. Créez-la d'abord avec creer_boutique.")
        if boutiques.count() > 1:
            raise CommandError("Il y a plusieurs boutiques : précisez laquelle avec --boutique CODE (le code à 5 chiffres).")
        boutique = boutiques.get()

        ventes = Vente.objects.filter(boutique=boutique)
        produits = Produit.objects.filter(boutique=boutique)
        if not options["oui"]:
            self.stdout.write(
                f"Boutique « {boutique.nom} » ({boutique.code}) : cela effacerait {ventes.count()} vente(s) et l'historique du stock"
                + (f", et les {produits.count()} produit(s)" if options["tout"] else f", et remettrait le stock des {produits.count()} produit(s) à 0")
                + ".\nAjoutez --oui pour confirmer."
            )
            return
        ventes.delete()  # supprime aussi les lignes de vente
        MouvementStock.objects.filter(produit__boutique=boutique).delete()
        if options["tout"]:
            produits.delete()
        else:
            produits.update(quantite_stock=0)
        self.stdout.write(self.style.SUCCESS(f"C'est remis à zéro pour « {boutique.nom} »."))
