from django.contrib import admin

from .models import Boutique, Invitation, LigneVente, MouvementStock, Produit, Vente


@admin.register(Boutique)
class BoutiqueAdmin(admin.ModelAdmin):
    list_display = ("nom", "code", "cree_le")
    readonly_fields = ("code",)
    exclude = ("pin_gerant", "pin_employe")  # les codes se changent depuis l'application, jamais ici


@admin.register(Produit)
class ProduitAdmin(admin.ModelAdmin):
    list_display = ("nom", "boutique", "prix_achat", "prix_vente", "quantite_stock", "actif")
    list_filter = ("boutique", "actif")
    search_fields = ("nom",)


class LigneInline(admin.TabularInline):
    model = LigneVente
    extra = 0


@admin.register(Vente)
class VenteAdmin(admin.ModelAdmin):
    list_display = ("id", "boutique", "date", "total", "par", "annulee")
    inlines = [LigneInline]


admin.site.register(MouvementStock)


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    """Pour inviter un commerçant : ajoutez une invitation, notez le code affiché dans la liste et remettez-le-lui."""

    list_display = ("code_lisible", "note", "expire_le", "boutique")
    fields = ("note", "expire_le", "code_lisible", "boutique")
    readonly_fields = ("code_lisible", "boutique")
