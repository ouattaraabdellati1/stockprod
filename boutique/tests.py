import json
from datetime import timedelta

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    EMPLOYE,
    GERANT,
    MAX_ESSAIS,
    Boutique,
    Invitation,
    MouvementStock,
    Produit,
    StockInsuffisant,
    Vente,
    annuler_vente,
    enregistrer_entree,
    enregistrer_vente,
)


def creer_boutique():
    b = Boutique(nom="Alimentation Test")
    b.definir_pin(GERANT, "1234")
    b.definir_pin(EMPLOYE, "5678")
    b.save()
    return b


def creer_produit(b, nom="Riz 25kg", achat=12000, vente=13500, stock=10):
    p = Produit.objects.create(boutique=b, nom=nom, prix_achat=achat, prix_vente=vente)
    if stock:
        enregistrer_entree(p, stock)
    return p


class LogiqueMetierTests(TestCase):
    def setUp(self):
        self.b = creer_boutique()
        self.riz = creer_produit(self.b)
        self.sucre = creer_produit(self.b, "Sucre 1kg", 700, 850, 24)

    def test_vente_baisse_le_stock_et_calcule_le_total(self):
        vente, creee = enregistrer_vente(self.b, [(self.sucre.pk, 2), (self.riz.pk, 1)])
        self.assertTrue(creee)
        self.assertEqual(vente.total, 2 * 850 + 13500)
        self.riz.refresh_from_db(); self.sucre.refresh_from_db()
        self.assertEqual(self.riz.quantite_stock, 9)
        self.assertEqual(self.sucre.quantite_stock, 22)
        self.assertEqual(MouvementStock.objects.filter(type=MouvementStock.SORTIE).count(), 2)

    def test_stock_insuffisant_refuse_toute_la_vente(self):
        with self.assertRaises(StockInsuffisant):
            enregistrer_vente(self.b, [(self.sucre.pk, 1), (self.riz.pk, 11)])
        self.sucre.refresh_from_db()
        self.assertEqual(self.sucre.quantite_stock, 24)  # rien n'a été enlevé
        self.assertEqual(Vente.objects.count(), 0)

    def test_meme_ref_n_enregistre_pas_deux_fois(self):
        v1, c1 = enregistrer_vente(self.b, [(self.riz.pk, 1)], ref="abc")
        v2, c2 = enregistrer_vente(self.b, [(self.riz.pk, 1)], ref="abc")
        self.assertTrue(c1); self.assertFalse(c2)
        self.assertEqual(v1.pk, v2.pk)
        self.riz.refresh_from_db()
        self.assertEqual(self.riz.quantite_stock, 9)

    def test_annulation_remet_le_stock(self):
        vente, _ = enregistrer_vente(self.b, [(self.riz.pk, 3)])
        annuler_vente(vente)
        annuler_vente(vente)  # deuxième appel sans effet
        self.riz.refresh_from_db()
        self.assertEqual(self.riz.quantite_stock, 10)

    def test_prix_du_moment_conserves(self):
        vente, _ = enregistrer_vente(self.b, [(self.riz.pk, 1)])
        self.riz.prix_vente = 20000
        self.riz.save()
        ligne = vente.lignes.get()
        self.assertEqual(ligne.prix_unitaire, 13500)
        self.assertEqual(ligne.benefice, 1500)

    def test_statuts(self):
        p = creer_produit(self.b, "Savon", stock=0)
        self.assertEqual(p.statut, "fini")
        enregistrer_entree(p, 3)
        p.refresh_from_db()
        self.assertEqual(p.statut, "presque")
        enregistrer_entree(p, 20)
        p.refresh_from_db()
        self.assertEqual(p.statut, "ok")


class ConnexionTests(TestCase):
    def setUp(self):
        self.b = creer_boutique()

    def test_codes_stockes_en_hash(self):
        self.assertNotIn("1234", self.b.pin_gerant)

    def test_connexion_gerant_et_employe(self):
        r = self.client.post(reverse("connexion"), {"code": self.b.code, "role": "gerant", "pin": "1234"})
        self.assertRedirects(r, reverse("accueil"))
        self.client.get(reverse("deconnexion"))
        r = self.client.post(reverse("connexion"), {"code": self.b.code, "role": "employe", "pin": "5678"})
        self.assertRedirects(r, reverse("vendre"))

    def test_mauvais_code(self):
        r = self.client.post(reverse("connexion"), {"code": self.b.code, "role": "gerant", "pin": "0000"})
        self.assertContains(r, "Code faux")
        self.assertEqual(self.client.get(reverse("accueil")).status_code, 302)

    def test_le_code_employe_n_ouvre_pas_le_profil_gerant(self):
        r = self.client.post(reverse("connexion"), {"code": self.b.code, "role": "gerant", "pin": "5678"})
        self.assertContains(r, "Code faux")

    def test_blocage_apres_trop_d_essais(self):
        for _ in range(MAX_ESSAIS):
            self.client.post(reverse("connexion"), {"code": self.b.code, "role": "gerant", "pin": "0000"})
        # Même le bon code est refusé pendant le blocage
        r = self.client.post(reverse("connexion"), {"code": self.b.code, "role": "gerant", "pin": "1234"})
        self.assertContains(r, "Réessayez dans")
        self.b.refresh_from_db()
        self.b.bloque_jusqua = timezone.now() - timedelta(minutes=1)
        self.b.save()
        r = self.client.post(reverse("connexion"), {"code": self.b.code, "role": "gerant", "pin": "1234"})
        self.assertRedirects(r, reverse("accueil"))

    def test_employe_pas_sans_code(self):
        self.b.pin_employe = ""
        self.b.save()
        r = self.client.post(reverse("connexion"), {"code": self.b.code, "role": "employe", "pin": ""})
        self.assertContains(r, "Code faux")


class PagesTests(TestCase):
    def setUp(self):
        self.b = creer_boutique()
        self.riz = creer_produit(self.b)
        self.huile = creer_produit(self.b, "Huile 5L", 4800, 5500, 4)
        self.savon = creer_produit(self.b, "Savon BF", 250, 350, 0)

    def connecter(self, role="gerant", pin="1234"):
        self.client.post(reverse("connexion"), {"code": self.b.code, "role": role, "pin": pin})

    def test_toutes_les_pages_du_gerant_s_affichent(self):
        self.connecter()
        for nom in ["accueil", "vendre", "produits", "produit_nouveau", "gains", "plus", "historique", "codes"]:
            r = self.client.get(reverse(nom))
            self.assertEqual(r.status_code, 200, nom)
        self.assertEqual(self.client.get(reverse("produit_modifier", args=[self.riz.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("ajouter_stock", args=[self.riz.pk])).status_code, 200)
        for f in ("tout", "presque", "fini"):
            self.assertEqual(self.client.get(reverse("produits"), {"f": f}).status_code, 200)
        for p in ("jour", "semaine", "mois"):
            self.assertEqual(self.client.get(reverse("gains"), {"p": p}).status_code, 200)

    def test_accueil_liste_les_presque_finis(self):
        self.connecter()
        r = self.client.get(reverse("accueil"))
        self.assertContains(r, "Huile 5L")
        self.assertContains(r, "Savon BF")
        self.assertNotContains(r, "Riz 25kg")

    def test_employe_ne_voit_pas_les_gains(self):
        self.connecter("employe", "5678")
        self.assertEqual(self.client.get(reverse("vendre")).status_code, 200)
        self.assertEqual(self.client.get(reverse("produits")).status_code, 200)
        for nom in ["gains", "plus", "historique", "codes", "accueil"]:
            self.assertEqual(self.client.get(reverse(nom)).status_code, 302, nom)
        self.assertEqual(self.client.get(reverse("produit_modifier", args=[self.riz.pk])).status_code, 302)

    def post_vente(self, articles, ref="r1"):
        return self.client.post(
            reverse("valider_vente"),
            data=json.dumps({"ref": ref, "articles": articles}),
            content_type="application/json",
            headers={"X-Requested-With": "fetch"},
        )

    def test_vente_par_json_puis_gains(self):
        self.connecter()
        r = self.post_vente([{"id": self.riz.pk, "qte": 2}])
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["total"], 27000)
        gains = self.client.get(reverse("gains"), {"p": "jour"})
        self.assertEqual(gains.context["vendu"], 27000)
        self.assertEqual(gains.context["gagne"], 3000)
        self.assertEqual(gains.context["meilleurs"][0]["produit"].nom, "Riz 25kg")

    def test_vente_envoyee_deux_fois_n_est_comptee_qu_une_fois(self):
        self.connecter()
        self.post_vente([{"id": self.riz.pk, "qte": 1}], ref="x")
        r = self.post_vente([{"id": self.riz.pk, "qte": 1}], ref="x")
        self.assertTrue(r.json()["deja_enregistree"])
        self.riz.refresh_from_db()
        self.assertEqual(self.riz.quantite_stock, 9)

    def test_vente_refusee_si_stock_insuffisant(self):
        self.connecter()
        r = self.post_vente([{"id": self.savon.pk, "qte": 1}])
        self.assertEqual(r.status_code, 409)
        self.assertIn("Savon BF", r.json()["erreur"])

    def test_vente_sans_connexion_renvoie_401_json(self):
        r = self.post_vente([{"id": self.riz.pk, "qte": 1}])
        self.assertEqual(r.status_code, 401)

    def test_vente_illisible(self):
        self.connecter()
        r = self.client.post(reverse("valider_vente"), data="pas du json", content_type="application/json", headers={"X-Requested-With": "fetch"})
        self.assertEqual(r.status_code, 400)

    def test_vente_annulee_ne_compte_plus_dans_les_gains(self):
        self.connecter()
        self.post_vente([{"id": self.riz.pk, "qte": 1}])
        vente = Vente.objects.get()
        self.client.post(reverse("annuler_vente", args=[vente.pk]))
        gains = self.client.get(reverse("gains"), {"p": "jour"})
        self.assertEqual(gains.context["vendu"], 0)
        self.riz.refresh_from_db()
        self.assertEqual(self.riz.quantite_stock, 10)

    def test_nouveau_produit_avec_stock_de_depart(self):
        self.connecter()
        r = self.client.post(reverse("produit_nouveau"), {"nom": "Lait Bonnet Rouge", "prix_vente": 800, "prix_achat": 650, "quantite_initiale": 12})
        self.assertRedirects(r, reverse("produits"))
        p = Produit.objects.get(nom="Lait Bonnet Rouge")
        self.assertEqual((p.quantite_stock, p.prix_achat, p.prix_vente), (12, 650, 800))

    def test_produit_en_double_refuse(self):
        self.connecter()
        r = self.client.post(reverse("produit_nouveau"), {"nom": "riz 25kg", "prix_vente": 1, "prix_achat": 1})
        self.assertContains(r, "existe déjà")

    def test_prix_d_achat_obligatoire(self):
        self.connecter()
        r = self.client.post(reverse("produit_nouveau"), {"nom": "Tomate", "prix_vente": 100})
        self.assertContains(r, "prix d&#x27;achat")

    def test_ajouter_et_retirer_du_stock(self):
        self.connecter()
        self.client.post(reverse("ajouter_stock", args=[self.savon.pk]), {"quantite": 12})
        self.savon.refresh_from_db()
        self.assertEqual(self.savon.quantite_stock, 12)
        self.client.post(reverse("retirer_stock", args=[self.savon.pk]), {"quantite": 2, "motif": "cassé"})
        self.savon.refresh_from_db()
        self.assertEqual(self.savon.quantite_stock, 10)
        self.client.post(reverse("retirer_stock", args=[self.savon.pk]), {"quantite": 50})
        self.savon.refresh_from_db()
        self.assertEqual(self.savon.quantite_stock, 10)  # refusé : pas assez de stock

    def test_retour_ne_suit_pas_un_site_exterieur(self):
        self.connecter()
        r = self.client.post(reverse("ajouter_stock", args=[self.riz.pk]), {"quantite": 1, "suite": "https://exemple.com/pirate"})
        self.assertRedirects(r, reverse("produits"))

    def test_changer_les_codes(self):
        self.connecter()
        self.client.post(reverse("codes"), {"role": "employe", "pin": "4321", "pin2": "4321"})
        self.client.get(reverse("deconnexion"))
        r = self.client.post(reverse("connexion"), {"code": self.b.code, "role": "employe", "pin": "4321"})
        self.assertRedirects(r, reverse("vendre"))
        self.client.get(reverse("deconnexion"))
        self.connecter()
        self.client.post(reverse("codes"), {"role": "gerant", "pin": "12", "pin2": "12"})  # trop court : refusé
        self.client.get(reverse("deconnexion"))
        r = self.client.post(reverse("connexion"), {"code": self.b.code, "role": "gerant", "pin": "1234"})
        self.assertRedirects(r, reverse("accueil"))

    def test_pwa(self):
        self.assertEqual(self.client.get(reverse("manifest")).status_code, 200)
        r = self.client.get(reverse("sw"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Service-Worker-Allowed"], "/")


class RemiseAZeroTests(TestCase):
    def setUp(self):
        self.b = creer_boutique()
        self.p = creer_produit(self.b, stock=10)
        enregistrer_vente(self.b, [(self.p.pk, 2)])

    def lancer(self, *args):
        from django.core.management import call_command
        from io import StringIO
        sortie = StringIO()
        call_command("remettre_a_zero", *args, stdout=sortie)
        return sortie.getvalue()

    def test_sans_confirmation_rien_n_est_efface(self):
        self.assertIn("--oui", self.lancer("--boutique", self.b.code))
        self.assertEqual(Vente.objects.count(), 1)
        self.p.refresh_from_db()
        self.assertEqual(self.p.quantite_stock, 8)

    def test_remise_a_zero_garde_produits_et_codes(self):
        self.lancer("--boutique", self.b.code, "--oui")
        self.assertEqual(Vente.objects.count(), 0)
        self.assertEqual(MouvementStock.objects.count(), 0)
        self.p.refresh_from_db()
        self.assertEqual(self.p.quantite_stock, 0)
        self.assertTrue(self.b.tenter_connexion(GERANT, "1234")[0])

    def test_remise_a_zero_totale(self):
        self.lancer("--boutique", self.b.code, "--oui", "--tout")
        self.assertEqual(Produit.objects.count(), 0)
        self.assertEqual(Boutique.objects.count(), 1)


class MultiBoutiquesTests(TestCase):
    def setUp(self):
        cache.clear()
        self.a = creer_boutique()
        self.pa = creer_produit(self.a, "Riz A", stock=10)
        self.b = Boutique(nom="Boutique de Moussa")
        self.b.definir_pin(GERANT, "9999")
        self.b.save()
        self.pb = creer_produit(self.b, "Riz B", stock=7)

    def test_codes_boutique_differents_5_chiffres(self):
        self.assertNotEqual(self.a.code, self.b.code)
        self.assertRegex(self.b.code, r"^\d{5}$")

    def test_chaque_boutique_ne_voit_que_ses_produits_et_ses_ventes(self):
        self.client.post(reverse("connexion"), {"code": self.b.code, "role": "gerant", "pin": "9999"})
        r = self.client.get(reverse("produits"))
        self.assertContains(r, "Riz B")
        self.assertNotContains(r, "Riz A")
        # vendre un produit de l'autre boutique est refusé
        r = self.client.post(reverse("valider_vente"), data=json.dumps({"ref": "z", "articles": [{"id": self.pa.pk, "qte": 1}]}), content_type="application/json", headers={"X-Requested-With": "fetch"})
        self.assertEqual(r.status_code, 400)
        # modifier ou ajouter du stock sur un produit de l'autre boutique : introuvable
        self.assertEqual(self.client.get(reverse("produit_modifier", args=[self.pa.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("ajouter_stock", args=[self.pa.pk]), {"quantite": 5}).status_code, 404)
        self.pa.refresh_from_db()
        self.assertEqual(self.pa.quantite_stock, 10)

    def test_le_code_secret_d_une_boutique_n_ouvre_pas_une_autre(self):
        r = self.client.post(reverse("connexion"), {"code": self.b.code, "role": "gerant", "pin": "1234"})
        self.assertContains(r, "Code faux")

    def test_code_boutique_inconnu_meme_message(self):
        r = self.client.post(reverse("connexion"), {"code": "00000", "role": "gerant", "pin": "1234"})
        self.assertContains(r, "Code faux")

    def test_connexion_sans_code_boutique(self):
        r = self.client.post(reverse("connexion"), {"role": "gerant", "pin": "1234"})
        self.assertContains(r, "code de la boutique")

    def test_le_telephone_retient_le_code_boutique(self):
        self.client.post(reverse("connexion"), {"code": self.a.code, "role": "gerant", "pin": "1234"})
        self.client.get(reverse("deconnexion"))
        r = self.client.get(reverse("connexion"))
        self.assertContains(r, f"Boutique n° <b>{self.a.code}</b>")
        r = self.client.post(reverse("connexion"), {"role": "gerant", "pin": "1234"})  # sans retaper le code
        self.assertRedirects(r, reverse("accueil"))
        r = self.client.get(reverse("connexion"), {"changer": 1})
        self.assertNotContains(r, "Boutique n°")

    def test_blocage_d_une_boutique_ne_touche_pas_l_autre(self):
        for _ in range(MAX_ESSAIS):
            self.client.post(reverse("connexion"), {"code": self.a.code, "role": "gerant", "pin": "0000"})
        r = self.client.post(reverse("connexion"), {"code": self.b.code, "role": "gerant", "pin": "9999"})
        self.assertRedirects(r, reverse("accueil"))

    def donnees_creation(self, invitation, **autres):
        d = {"code": invitation.code, "nom": "Chez Awa", "pin": "4321", "pin2": "4321"}
        d.update(autres)
        return d

    def test_creation_de_boutique_avec_invitation(self):
        inv = Invitation.objects.create(note="Awa")
        r = self.client.post(reverse("creer_boutique"), self.donnees_creation(inv))
        self.assertRedirects(r, reverse("bienvenue"))
        boutique = Boutique.objects.get(nom="Chez Awa")
        inv.refresh_from_db()
        self.assertEqual(inv.boutique, boutique)
        self.assertTrue(boutique.tenter_connexion(GERANT, "4321")[0])
        self.assertContains(self.client.get(reverse("bienvenue")), boutique.code)
        # la boutique est vide et bien separee des autres
        self.assertEqual(self.client.get(reverse("produits")).context["nb"]["tout"], 0)

    def test_code_invitation_a_usage_unique(self):
        inv = Invitation.objects.create()
        self.client.post(reverse("creer_boutique"), self.donnees_creation(inv))
        self.client.get(reverse("deconnexion"))
        r = self.client.post(reverse("creer_boutique"), self.donnees_creation(inv, nom="Autre"))
        self.assertContains(r, "ne marche pas")
        self.assertFalse(Boutique.objects.filter(nom="Autre").exists())

    def test_invitation_expiree_ou_fausse_refusee(self):
        inv = Invitation.objects.create(expire_le=timezone.now() - timedelta(days=1))
        self.assertContains(self.client.post(reverse("creer_boutique"), self.donnees_creation(inv)), "ne marche pas")
        faux = Invitation(code="00000000")
        self.assertContains(self.client.post(reverse("creer_boutique"), self.donnees_creation(faux)), "ne marche pas")

    def test_code_invitation_accepte_les_espaces(self):
        inv = Invitation.objects.create()
        r = self.client.post(reverse("creer_boutique"), self.donnees_creation(inv, code=inv.code_lisible))
        self.assertRedirects(r, reverse("bienvenue"))

    def test_creation_verifie_le_code_secret(self):
        inv = Invitation.objects.create()
        self.assertContains(self.client.post(reverse("creer_boutique"), self.donnees_creation(inv, pin2="1111")), "pas les mêmes")
        self.assertContains(self.client.post(reverse("creer_boutique"), self.donnees_creation(inv, pin="12", pin2="12")), "4 chiffres")
        self.assertContains(self.client.post(reverse("creer_boutique"), self.donnees_creation(inv, nom="")), "nom de votre boutique")
        inv.refresh_from_db()
        self.assertIsNone(inv.boutique)  # l'invitation n'est pas consommée par une erreur

    def test_trop_d_essais_d_invitation_bloque_la_creation(self):
        mauvais = {"code": "11111111", "nom": "X", "pin": "1234", "pin2": "1234"}
        for _ in range(10):
            self.client.post(reverse("creer_boutique"), mauvais)
        inv = Invitation.objects.create()
        r = self.client.post(reverse("creer_boutique"), self.donnees_creation(inv))
        self.assertContains(r, "Trop d")
        self.assertFalse(Boutique.objects.filter(nom="Chez Awa").exists())

    def test_commande_creer_invitation(self):
        from django.core.management import call_command
        from io import StringIO
        sortie = StringIO()
        call_command("creer_invitation", "--note", "Moussa", stdout=sortie)
        inv = Invitation.objects.get(note="Moussa")
        self.assertIn(inv.code_lisible, sortie.getvalue())
        self.assertTrue(inv.valide)

    def test_remise_a_zero_exige_de_choisir_la_boutique(self):
        from django.core.management import call_command
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError):
            call_command("remettre_a_zero", "--oui")
        call_command("remettre_a_zero", "--boutique", self.a.code, "--oui", "--tout")
        self.assertEqual(Produit.objects.filter(boutique=self.a).count(), 0)
        self.assertEqual(Produit.objects.filter(boutique=self.b).count(), 1)  # l'autre boutique est intacte
        self.pb.refresh_from_db()
        self.assertEqual(self.pb.quantite_stock, 7)
