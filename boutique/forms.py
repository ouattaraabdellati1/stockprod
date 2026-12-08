from django import forms

from .models import Produit


class ProduitForm(forms.ModelForm):
    quantite_initiale = forms.IntegerField(min_value=0, required=False, initial=0)

    class Meta:
        model = Produit
        fields = ["nom", "photo", "prix_achat", "prix_vente"]

    def __init__(self, *args, boutique, **kwargs):
        super().__init__(*args, **kwargs)
        self.boutique = boutique
        self.fields["nom"].error_messages["required"] = "Écrivez le nom du produit."
        self.fields["prix_vente"].error_messages["required"] = "Mettez le prix de vente."
        self.fields["prix_achat"].error_messages["required"] = "Mettez le prix d'achat."
        self.fields["photo"].required = False

    def clean_nom(self):
        nom = self.cleaned_data["nom"].strip()
        doublon = Produit.objects.filter(boutique=self.boutique, nom__iexact=nom)
        if self.instance.pk:
            doublon = doublon.exclude(pk=self.instance.pk)
        if doublon.exists():
            raise forms.ValidationError("Ce produit existe déjà.")
        return nom

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and hasattr(photo, "size") and photo.size > 3 * 1024 * 1024:
            raise forms.ValidationError("Photo trop grande. Reprenez-la.")
        return photo
