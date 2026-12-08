#!/usr/bin/env bash
# Script de construction pour Render : installe, prépare les fichiers statiques, crée/maj les tables dans Neon
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
