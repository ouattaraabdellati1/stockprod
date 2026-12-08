import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.db import models, transaction
from django.utils import timezone

GERANT = "gerant"
EMPLOYE = "employe"
ROLES = [(GERANT, "Gérant (Patron)"), (EMPLOYE, "Employé (Vendeur)")]

MAX_ESSAIS = 5
DUREE_BLOCAGE = timedelta(minutes=10)


class StockInsuffisant(ValueError):
    pass


def pin_valide(pin):
    return isinstance(pin, str) and len(pin) == 4 and pin.isdigit()


def nouveau_code_boutique():
    """Code boutique : 5 chiffres, unique. Il sert d'identifiant (comme un nom d'utilisateur), le secret reste le code PIN."""
    while True:
        code = str(10000 + secrets.randbelow(90000))
        if not Boutique.objects.filter(code=code).exists():
            return code


def nouveau_code_invitation():
    """Code d'invitation : 8 chiffres au hasard, à usage unique."""
    while True:
        code = f"{secrets.randbelow(10**8):08d}"
        if not Invitation.objects.filter(code=code).exists():
            return code


def expiration_invitation():
    return timezone.now() + timedelta(days=7)


class Boutique(models.Model):
    """Un commerce. V1 : une seule boutique, mais le modèle permet d'en avoir plusieurs (V2)."""

    nom = models.CharField(max_length=120)
    code = models.CharField(max_length=8, unique=True, default=nouveau_code_boutique, editable=False)
    pin_gerant = models.CharField(max_length=128)  # stocké sous forme chiffrée (hash), jamais en clair
    pin_employe = models.CharField(max_length=128, blank=True)
    essais_rates = models.PositiveSmallIntegerField(default=0)
    bloque_jusqua = models.DateTimeField(null=True, blank=True)
    cree_le = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.nom

    def definir_pin(self, role, pin):
        if not pin_valide(pin):
            raise ValueError("Le code doit avoir exactement 4 chiffres.")
        if role == GERANT:
            self.pin_gerant = make_password(pin)
        elif role == EMPLOYE:
            self.pin_employe = make_password(pin)
        else:
            raise ValueError("Profil inconnu.")

    def minutes_restantes_blocage(self):
        if self.bloque_jusqua and self.bloque_jusqua > timezone.now():
            return int((self.bloque_jusqua - timezone.now()).total_seconds() // 60) + 1
        return 0

    def tenter_connexion(self, role, pin):
        """Retourne (ok, message). Bloque la boutique 10 minutes après 5 codes faux."""
        minutes = self.minutes_restantes_blocage()
        if minutes:
            return False, f"Trop d'essais. Réessayez dans {minutes} minute(s)."
        hash_attendu = self.pin_gerant if role == GERANT else self.pin_employe if role == EMPLOYE else ""
        if hash_attendu and pin_valide(pin) and check_password(pin, hash_attendu):
            if self.essais_rates or self.bloque_jusqua:
                self.essais_rates = 0
                self.bloque_jusqua = None
                self.save(update_fields=["essais_rates", "bloque_jusqua"])
            return True, ""
        self.essais_rates += 1
        if self.essais_rates >= MAX_ESSAIS:
            self.bloque_jusqua = timezone.now() + DUREE_BLOCAGE
            self.essais_rates = 0
            self.save(update_fields=["essais_rates", "bloque_jusqua"])
            return False, "Trop d'essais. Réessayez dans 10 minutes."
        self.save(update_fields=["essais_rates"])
        return False, "Code faux. Essayez encore."


class Invitation(models.Model):
    """Code remis par le développeur à un commerçant : il sert une seule fois à créer sa boutique."""

    code = models.CharField(max_length=8, unique=True, default=nouveau_code_invitation, editable=False)
    note = models.CharField(max_length=120, blank=True, help_text="Pour qui ? (ex. : boutique de Moussa)")
    cree_le = models.DateTimeField(auto_now_add=True)
    expire_le = models.DateTimeField(default=expiration_invitation)
    boutique = models.OneToOneField(Boutique, null=True, blank=True, on_delete=models.SET_NULL, related_name="invitation")

    class Meta:
        ordering = ["-cree_le"]

    @property
    def valide(self):
        return self.boutique_id is None and self.expire_le > timezone.now()

    @property
    def code_lisible(self):
        return f"{self.code[:4]} {self.code[4:]}"

    def __str__(self):
        return f"{self.code_lisible} ({self.note or 'sans nom'})"


class Produit(models.Model):
    boutique = models.ForeignKey(Boutique, on_delete=models.CASCADE, related_name="produits")
    nom = models.CharField(max_length=150)
    photo = models.ImageField(upload_to="produits/", blank=True)
    # Prix en FCFA (pas de décimales)
    prix_achat = models.PositiveIntegerField(default=0)
    prix_vente = models.PositiveIntegerField(default=0)
    quantite_stock = models.IntegerField(default=0)
    seuil_alerte = models.PositiveIntegerField(default=5)
    actif = models.BooleanField(default=True)
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nom"]
        constraints = [models.UniqueConstraint(fields=["boutique", "nom"], name="produit_nom_unique_par_boutique")]

    @property
    def statut(self):
        if self.quantite_stock <= 0:
            return "fini"
        if self.quantite_stock <= self.seuil_alerte:
            return "presque"
        return "ok"

    def __str__(self):
        return f"{self.nom} ({self.quantite_stock})"


class MouvementStock(models.Model):
    ENTREE = "entree"
    SORTIE = "sortie"
    AJUSTEMENT = "ajustement"
    TYPES = [(ENTREE, "Entrée"), (SORTIE, "Sortie (vente)"), (AJUSTEMENT, "Ajustement (casse, perte, annulation)")]

    produit = models.ForeignKey(Produit, on_delete=models.CASCADE, related_name="mouvements")
    type = models.CharField(max_length=12, choices=TYPES)
    quantite = models.IntegerField()  # positif = le stock augmente, négatif = il diminue
    note = models.CharField(max_length=200, blank=True)
    date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date"]


class Vente(models.Model):
    boutique = models.ForeignKey(Boutique, on_delete=models.CASCADE, related_name="ventes")
    # Identifiant créé par le téléphone : évite d'enregistrer deux fois la même vente après une coupure de réseau
    ref = models.CharField(max_length=64, unique=True, null=True, blank=True)
    date = models.DateTimeField(default=timezone.now)
    total = models.PositiveIntegerField(default=0)
    par = models.CharField(max_length=10, choices=ROLES, default=GERANT)
    annulee = models.BooleanField(default=False)

    class Meta:
        ordering = ["-date"]

    def __str__(self):
        return f"Vente #{self.pk} - {self.total} FCFA"


class LigneVente(models.Model):
    vente = models.ForeignKey(Vente, on_delete=models.CASCADE, related_name="lignes")
    produit = models.ForeignKey(Produit, on_delete=models.PROTECT)
    quantite = models.PositiveIntegerField()
    # Prix du moment : ils peuvent changer plus tard sans fausser les gains passés
    prix_unitaire = models.PositiveIntegerField()
    prix_achat_unitaire = models.PositiveIntegerField(default=0)

    @property
    def benefice(self):
        return (self.prix_unitaire - self.prix_achat_unitaire) * self.quantite


# ---------- Logique métier ----------

@transaction.atomic
def enregistrer_entree(produit, quantite, note=""):
    if quantite <= 0:
        raise ValueError("La quantité doit être positive.")
    produit = Produit.objects.select_for_update().get(pk=produit.pk)
    produit.quantite_stock += quantite
    produit.save(update_fields=["quantite_stock"])
    return MouvementStock.objects.create(produit=produit, type=MouvementStock.ENTREE, quantite=quantite, note=note)


@transaction.atomic
def retirer_stock(produit, quantite, note=""):
    """Casse, perte, erreur de comptage. Le stock ne peut pas devenir négatif."""
    if quantite <= 0:
        raise ValueError("La quantité doit être positive.")
    produit = Produit.objects.select_for_update().get(pk=produit.pk)
    if quantite > produit.quantite_stock:
        raise StockInsuffisant(f"Il ne reste que {produit.quantite_stock} en stock.")
    produit.quantite_stock -= quantite
    produit.save(update_fields=["quantite_stock"])
    return MouvementStock.objects.create(produit=produit, type=MouvementStock.AJUSTEMENT, quantite=-quantite, note=note)


@transaction.atomic
def enregistrer_vente(boutique, articles, role=GERANT, ref=None):
    """
    articles : liste de (produit_id, quantite).
    Crée la vente et ses lignes, et baisse le stock. Si `ref` existe déjà, renvoie la vente d'origine.
    """
    if ref:
        existante = Vente.objects.filter(ref=ref, boutique=boutique).first()
        if existante:
            return existante, False
    if not articles:
        raise ValueError("Aucun produit dans la vente.")

    # On regroupe les lignes d'un même produit
    quantites = {}
    for produit_id, quantite in articles:
        if quantite <= 0:
            raise ValueError("Quantité invalide.")
        quantites[produit_id] = quantites.get(produit_id, 0) + quantite

    produits = {
        p.pk: p
        for p in Produit.objects.select_for_update().filter(boutique=boutique, actif=True, pk__in=quantites)
    }
    if len(produits) != len(quantites):
        raise ValueError("Produit introuvable.")

    vente = Vente.objects.create(boutique=boutique, ref=ref, par=role)
    total = 0
    for produit_id, quantite in quantites.items():
        produit = produits[produit_id]
        if produit.quantite_stock < quantite:
            raise StockInsuffisant(f"{produit.nom} : il ne reste que {max(produit.quantite_stock, 0)}.")
        LigneVente.objects.create(
            vente=vente,
            produit=produit,
            quantite=quantite,
            prix_unitaire=produit.prix_vente,
            prix_achat_unitaire=produit.prix_achat,
        )
        produit.quantite_stock -= quantite
        produit.save(update_fields=["quantite_stock"])
        MouvementStock.objects.create(
            produit=produit, type=MouvementStock.SORTIE, quantite=-quantite, note=f"Vente #{vente.pk}"
        )
        total += produit.prix_vente * quantite
    vente.total = total
    vente.save(update_fields=["total"])
    return vente, True


@transaction.atomic
def annuler_vente(vente):
    vente = Vente.objects.select_for_update().get(pk=vente.pk)
    if vente.annulee:
        return vente
    for ligne in vente.lignes.select_related("produit"):
        produit = Produit.objects.select_for_update().get(pk=ligne.produit_id)
        produit.quantite_stock += ligne.quantite
        produit.save(update_fields=["quantite_stock"])
        MouvementStock.objects.create(
            produit=produit, type=MouvementStock.AJUSTEMENT, quantite=ligne.quantite, note=f"Annulation vente #{vente.pk}"
        )
    vente.annulee = True
    vente.save(update_fields=["annulee"])
    return vente
