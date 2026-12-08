def session_boutique(request):
    """Rend la boutique et le profil (gérant/employé) disponibles dans tous les gabarits."""
    return {
        "boutique": getattr(request, "boutique", None),
        "role": getattr(request, "role", None),
    }
