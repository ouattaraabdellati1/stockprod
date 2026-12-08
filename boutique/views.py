import json
from datetime import datetime, time, timedelta
from functools import wraps
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import ExpressionWrapper, F, IntegerField, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import ProduitForm
from .models import (
    EMPLOYE,
    GERANT,
    Boutique,
    Invitation,
    LigneVente,
    Produit,
    StockInsuffisant,
    Vente,
    annuler_vente,
    enregistrer_entree,
    enregistrer_vente,
    pin_valide,
    retirer_stock,
)


# ---------- Accès : connexion par code PIN, profils Gérant / Employé ----------

def _veut_json(request):
    return request.headers.get("X-Requested-With") == "fetch"


def role_requis(*roles):
    """Page réservée aux profils donnés (tous les profils connectés si aucun n'est donné)."""

    def decorateur(vue):
        @wraps(vue)
        def enveloppe(request, *args, **kwargs):
            boutique_id = request.session.get("boutique_id")
            role = request.session.get("role")
            boutique = Boutique.objects.filter(pk=boutique_id).first() if boutique_id else None
            if not boutique or role not in (GERANT, EMPLOYE):
                request.session.flush()
                if _veut_json(request):
                    return JsonResponse({"erreur": "Reconnectez-vous."}, status=401)
                return redirect("connexion")
            if roles and role not in roles:
                if _veut_json(request):
                    return JsonResponse({"erreur": "Accès refusé."}, status=403)
                return redirect("accueil" if role == GERANT else "vendre")
            request.boutique = boutique
            request.role = role
            return vue(request, *args, **kwargs)

        return enveloppe

    return decorateur


def _entier(valeur, defaut=0):
    try:
        return int(str(valeur).strip())
    except (TypeError, ValueError):
        return defaut


def _retour(request, defaut):
    cible = request.POST.get("suite") or request.GET.get("suite") or ""
    if cible and url_has_allowed_host_and_scheme(cible, allowed_hosts={request.get_host()}):
        return redirect(cible)
    return redirect(defaut)


COOKIE_BOUTIQUE = "fb_boutique"
MSG_CODE_FAUX = "Code faux. Essayez encore."


def _poser_cookie_boutique(reponse, code):
    """Le téléphone retient le code de la boutique : ensuite on ne tape plus que le code secret."""
    reponse.set_cookie(COOKIE_BOUTIQUE, code, max_age=60 * 60 * 24 * 365, samesite="Lax", secure=not settings.DEBUG, httponly=True)
    return reponse


def _ouvrir_session(request, boutique, role):
    request.session.cycle_key()
    request.session["boutique_id"] = boutique.pk
    request.session["role"] = role


def connexion(request):
    role = request.POST.get("role", GERANT)
    if request.GET.get("changer"):
        code = ""
    else:
        code = (request.POST.get("code") or request.COOKIES.get(COOKIE_BOUTIQUE) or "").strip()
    erreur = ""
    if request.method == "POST":
        boutique = Boutique.objects.filter(code=code).first() if code else None
        if not code:
            erreur = "Écrivez le code de la boutique."
        elif not boutique:
            erreur = MSG_CODE_FAUX  # même message qu'un mauvais code secret : on ne révèle pas quelles boutiques existent
        else:
            ok, erreur = boutique.tenter_connexion(role, request.POST.get("pin", ""))
            if ok:
                _ouvrir_session(request, boutique, role)
                reponse = redirect("accueil" if role == GERANT else "vendre")
                return _poser_cookie_boutique(reponse, boutique.code)
    return render(request, "boutique/connexion.html", {"code": code, "erreur": erreur, "role_choisi": role})


MAX_ESSAIS_INVITATION = 10
FENETRE_INVITATION = 15 * 60


def creer_boutique(request):
    """Un commerçant crée sa boutique avec le code d'invitation que lui a remis le développeur."""
    erreur = ""
    valeurs = {"code": "", "nom": ""}
    if request.method == "POST":
        valeurs = {"code": "".join(request.POST.get("code", "").split()), "nom": request.POST.get("nom", "").strip()}
        pin, pin2 = request.POST.get("pin", ""), request.POST.get("pin2", "")
        essais = cache.get("essais_invitation", 0)
        if essais >= MAX_ESSAIS_INVITATION:
            erreur = "Trop d'essais. Réessayez dans quelques minutes."
        elif not valeurs["nom"]:
            erreur = "Écrivez le nom de votre boutique."
        elif not pin_valide(pin):
            erreur = "Le code secret doit avoir exactement 4 chiffres."
        elif pin != pin2:
            erreur = "Les deux codes secrets ne sont pas les mêmes."
        else:
            with transaction.atomic():
                invitation = Invitation.objects.select_for_update().filter(code=valeurs["code"]).first()
                if not invitation or not invitation.valide:
                    cache.set("essais_invitation", essais + 1, FENETRE_INVITATION)
                    erreur = "Ce code d'invitation ne marche pas (faux, déjà utilisé ou trop ancien)."
                else:
                    boutique = Boutique(nom=valeurs["nom"][:120])
                    boutique.definir_pin(GERANT, pin)
                    boutique.save()
                    invitation.boutique = boutique
                    invitation.save(update_fields=["boutique"])
            if not erreur:
                _ouvrir_session(request, boutique, GERANT)
                return _poser_cookie_boutique(redirect("bienvenue"), boutique.code)
    return render(request, "boutique/creer_boutique.html", {"erreur": erreur, "valeurs": valeurs})


@role_requis(GERANT)
def bienvenue(request):
    return render(request, "boutique/bienvenue.html", {"page": "plus"})


def deconnexion(request):
    request.session.flush()
    return redirect("connexion")


# ---------- Accueil ----------

@role_requis(GERANT)
def accueil(request):
    aujourdhui = timezone.localdate()
    base = Vente.objects.filter(boutique=request.boutique, annulee=False)
    vendu = base.filter(date__date=aujourdhui).aggregate(total=Sum("total"))["total"] or 0
    nombre = base.filter(date__date=aujourdhui).count()
    hier = base.filter(date__date=aujourdhui - timedelta(days=1)).aggregate(total=Sum("total"))["total"] or 0
    presque = Produit.objects.filter(boutique=request.boutique, actif=True, quantite_stock__lte=F("seuil_alerte")).order_by("quantite_stock", "nom")
    return render(request, "boutique/accueil.html", {"vendu": vendu, "nombre": nombre, "hier": hier, "presque": presque[:10], "nb_alertes": presque.count(), "page": "accueil"})


# ---------- Vendre ----------

@role_requis()
def vendre(request):
    produits = Produit.objects.filter(boutique=request.boutique, actif=True)
    return render(request, "boutique/vendre.html", {"produits": produits, "page": "vendre"})


@require_POST
@role_requis()
def valider_vente(request):
    try:
        donnees = json.loads(request.body or "{}")
        articles = [(int(a["id"]), int(a["qte"])) for a in donnees.get("articles", [])]
        ref = str(donnees.get("ref") or "")[:64] or None
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"erreur": "Vente illisible."}, status=400)
    try:
        try:
            vente, creee = enregistrer_vente(request.boutique, articles, role=request.role, ref=ref)
        except IntegrityError:
            # Deux envois de la même vente en même temps : le deuxième retrouve la vente déjà enregistrée
            vente = Vente.objects.filter(ref=ref, boutique=request.boutique).first() if ref else None
            if not vente:
                raise
            creee = False
    except StockInsuffisant as e:
        return JsonResponse({"erreur": str(e)}, status=409)
    except ValueError as e:
        return JsonResponse({"erreur": str(e)}, status=400)
    return JsonResponse({"ok": True, "id": vente.pk, "total": vente.total, "deja_enregistree": not creee})


# ---------- Produits et stock ----------

@role_requis()
def produits(request):
    filtre = request.GET.get("f", "tout")
    tous = Produit.objects.filter(boutique=request.boutique, actif=True)
    nb = {
        "tout": tous.count(),
        "presque": tous.filter(quantite_stock__gt=0, quantite_stock__lte=F("seuil_alerte")).count(),
        "fini": tous.filter(quantite_stock__lte=0).count(),
    }
    if filtre == "presque":
        liste = tous.filter(quantite_stock__gt=0, quantite_stock__lte=F("seuil_alerte"))
    elif filtre == "fini":
        liste = tous.filter(quantite_stock__lte=0)
    else:
        filtre, liste = "tout", tous
    return render(request, "boutique/produits.html", {"produits": liste, "filtre": filtre, "nb": nb, "page": "produits"})


@role_requis()
def produit_nouveau(request):
    form = ProduitForm(request.POST or None, request.FILES or None, boutique=request.boutique)
    if request.method == "POST" and form.is_valid():
        produit = form.save(commit=False)
        produit.boutique = request.boutique
        produit.save()
        quantite = form.cleaned_data.get("quantite_initiale") or 0
        if quantite > 0:
            enregistrer_entree(produit, quantite, "Stock de départ")
        messages.success(request, f"{produit.nom} est enregistré.")
        return redirect("produits")
    return render(request, "boutique/produit_form.html", {"form": form, "nouveau": True, "page": "produits"})


@role_requis(GERANT)
def produit_modifier(request, pk):
    produit = get_object_or_404(Produit, pk=pk, boutique=request.boutique)
    form = ProduitForm(request.POST or None, request.FILES or None, instance=produit, boutique=request.boutique)
    if request.method == "POST":
        if request.POST.get("desactiver"):
            produit.actif = False
            produit.save(update_fields=["actif"])
            messages.success(request, f"{produit.nom} est retiré de la liste.")
            return redirect("produits")
        if form.is_valid():
            form.save()
            messages.success(request, "Modifié.")
            return redirect("produits")
    return render(request, "boutique/produit_form.html", {"form": form, "produit": produit, "nouveau": False, "page": "produits"})


@role_requis()
def ajouter_stock(request, pk):
    produit = get_object_or_404(Produit, pk=pk, boutique=request.boutique, actif=True)
    if request.method == "POST":
        quantite = _entier(request.POST.get("quantite"))
        if quantite <= 0:
            messages.error(request, "Mettez combien vous avez reçu.")
        else:
            enregistrer_entree(produit, quantite, "Réception de marchandise")
            messages.success(request, f"{quantite} ajouté à {produit.nom}.")
            return _retour(request, "produits")
    return render(request, "boutique/ajouter_stock.html", {"produit": produit, "page": "produits", "suite": request.GET.get("suite", "")})


@require_POST
@role_requis(GERANT)
def retirer(request, pk):
    produit = get_object_or_404(Produit, pk=pk, boutique=request.boutique)
    quantite = _entier(request.POST.get("quantite"))
    motif = request.POST.get("motif", "")[:100]
    try:
        retirer_stock(produit, quantite, f"Retrait : {motif}" if motif else "Retrait (casse ou perte)")
        messages.success(request, f"{quantite} retiré de {produit.nom}.")
    except ValueError as e:
        messages.error(request, str(e))
    return redirect("produit_modifier", pk=produit.pk)


# ---------- Gains ----------

@role_requis(GERANT)
def gains(request):
    periode = request.GET.get("p", "jour")
    aujourdhui = timezone.localdate()
    if periode == "semaine":
        premier_jour = aujourdhui - timedelta(days=aujourdhui.weekday())
    elif periode == "mois":
        premier_jour = aujourdhui.replace(day=1)
    else:
        periode, premier_jour = "jour", aujourdhui
    debut = timezone.make_aware(datetime.combine(premier_jour, time.min))

    ventes = Vente.objects.filter(boutique=request.boutique, annulee=False, date__gte=debut)
    lignes = LigneVente.objects.filter(vente__in=ventes)
    gain = ExpressionWrapper((F("prix_unitaire") - F("prix_achat_unitaire")) * F("quantite"), output_field=IntegerField())

    vendu = ventes.aggregate(t=Sum("total"))["t"] or 0
    gagne = lignes.aggregate(g=Sum(gain))["g"] or 0
    meilleurs = list(lignes.values("produit_id").annotate(gain_total=Sum(gain)).order_by("-gain_total")[:3])
    produits = Produit.objects.in_bulk([m["produit_id"] for m in meilleurs])
    for m in meilleurs:
        m["produit"] = produits.get(m["produit_id"])

    return render(request, "boutique/gains.html", {"periode": periode, "vendu": vendu, "gagne": gagne, "meilleurs": meilleurs, "page": "gains"})


# ---------- Menu « Plus » : historique, annulation, codes ----------

@role_requis(GERANT)
def plus(request):
    return render(request, "boutique/plus.html", {"page": "plus"})


@role_requis(GERANT)
def historique(request):
    ventes = Vente.objects.filter(boutique=request.boutique).prefetch_related("lignes__produit")[:40]
    return render(request, "boutique/historique.html", {"ventes": ventes, "page": "plus"})


@require_POST
@role_requis(GERANT)
def annuler(request, pk):
    vente = get_object_or_404(Vente, pk=pk, boutique=request.boutique)
    annuler_vente(vente)
    messages.success(request, f"La vente de {vente.total} FCFA est annulée. Le stock est remis.")
    return redirect("historique")


@role_requis(GERANT)
def codes(request):
    if request.method == "POST":
        role = request.POST.get("role")
        pin = request.POST.get("pin", "")
        if role not in (GERANT, EMPLOYE):
            messages.error(request, "Choisissez quel code changer.")
        elif not pin_valide(pin):
            messages.error(request, "Le code doit avoir exactement 4 chiffres.")
        elif pin != request.POST.get("pin2", ""):
            messages.error(request, "Les deux codes ne sont pas les mêmes.")
        else:
            request.boutique.definir_pin(role, pin)
            request.boutique.save(update_fields=["pin_gerant", "pin_employe"])
            messages.success(request, "Le code est changé.")
            return redirect("codes")
    return render(request, "boutique/codes.html", {"page": "plus", "a_employe": bool(request.boutique.pin_employe)})


# ---------- Application installable (PWA) ----------

def service_worker(request):
    contenu = (Path(__file__).parent / "static" / "boutique" / "sw.js").read_text(encoding="utf-8")
    reponse = HttpResponse(contenu, content_type="application/javascript")
    reponse["Service-Worker-Allowed"] = "/"
    reponse["Cache-Control"] = "no-cache"
    return reponse


def manifest(request):
    donnees = {
        "name": "StockProd",
        "short_name": "StockProd",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#f5f7ff",
        "theme_color": "#14532d",
        "lang": "fr",
        "icons": [
            {"src": static("boutique/icons/icon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static("boutique/icons/icon-512.png"), "sizes": "512x512", "type": "image/png"},
        ],
    }
    return HttpResponse(json.dumps(donnees), content_type="application/manifest+json")
