import secrets

import django.db.models.deletion
from django.db import migrations, models

import boutique.models


def donner_un_code_aux_boutiques_existantes(apps, schema_editor):
    Boutique = apps.get_model("boutique", "Boutique")
    deja = set()
    for b in Boutique.objects.filter(code__isnull=True):
        while True:
            code = str(10000 + secrets.randbelow(90000))
            if code not in deja and not Boutique.objects.filter(code=code).exists():
                break
        deja.add(code)
        b.code = code
        b.save(update_fields=["code"])


class Migration(migrations.Migration):

    dependencies = [
        ("boutique", "0001_initial"),
    ]

    operations = [
        # 1. la colonne est d'abord facultative, 2. on remplit les boutiques existantes, 3. on la rend obligatoire et unique
        migrations.AddField(
            model_name="boutique",
            name="code",
            field=models.CharField(max_length=8, null=True, editable=False),
        ),
        migrations.RunPython(donner_un_code_aux_boutiques_existantes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="boutique",
            name="code",
            field=models.CharField(default=boutique.models.nouveau_code_boutique, editable=False, max_length=8, unique=True),
        ),
        migrations.CreateModel(
            name="Invitation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(default=boutique.models.nouveau_code_invitation, editable=False, max_length=8, unique=True)),
                ("note", models.CharField(blank=True, help_text="Pour qui ? (ex. : boutique de Moussa)", max_length=120)),
                ("cree_le", models.DateTimeField(auto_now_add=True)),
                ("expire_le", models.DateTimeField(default=boutique.models.expiration_invitation)),
                (
                    "boutique",
                    models.OneToOneField(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="invitation",
                        to="boutique.boutique",
                    ),
                ),
            ],
            options={"ordering": ["-cree_le"]},
        ),
    ]
