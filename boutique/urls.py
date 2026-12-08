from django.urls import path

from . import views

urlpatterns = [
    path("connexion/", views.connexion, name="connexion"),
    path("creer-boutique/", views.creer_boutique, name="creer_boutique"),
    path("bienvenue/", views.bienvenue, name="bienvenue"),
    path("deconnexion/", views.deconnexion, name="deconnexion"),
    path("", views.accueil, name="accueil"),
    path("vendre/", views.vendre, name="vendre"),
    path("vendre/valider/", views.valider_vente, name="valider_vente"),
    path("produits/", views.produits, name="produits"),
    path("produits/nouveau/", views.produit_nouveau, name="produit_nouveau"),
    path("produits/<int:pk>/modifier/", views.produit_modifier, name="produit_modifier"),
    path("produits/<int:pk>/stock/", views.ajouter_stock, name="ajouter_stock"),
    path("produits/<int:pk>/retirer/", views.retirer, name="retirer_stock"),
    path("gains/", views.gains, name="gains"),
    path("plus/", views.plus, name="plus"),
    path("plus/historique/", views.historique, name="historique"),
    path("plus/historique/<int:pk>/annuler/", views.annuler, name="annuler_vente"),
    path("plus/codes/", views.codes, name="codes"),
    path("sw.js", views.service_worker, name="sw"),
    path("manifest.webmanifest", views.manifest, name="manifest"),
]
