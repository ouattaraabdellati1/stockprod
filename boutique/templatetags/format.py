from django import template

register = template.Library()


@register.filter
def milliers(valeur):
    """13500 -> « 13 500 » (espace insécable : le montant ne se coupe jamais sur deux lignes)."""
    try:
        return f"{int(valeur):,}".replace(",", " ")
    except (TypeError, ValueError):
        return valeur
