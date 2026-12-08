# StockProd

Application de gestion de stock et de ventes pour petits commerçants (Django + PWA installable sur téléphone).
Écrans : connexion par code PIN (Gérant / Employé), accueil, vendre (caisse), produits et stock, gains, menu Plus (historique, annulation, codes).

## 1. Essayer sur ton ordinateur (Windows)

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        # puis mets DEBUG=True dans l'environnement (voir ci-dessous)
set DEBUG=True
python manage.py migrate
python manage.py creer_boutique "Alimentation Wend-Kouni" 1234 --employe 5678 --demo
python manage.py runserver
```

La commande affiche le **CODE BOUTIQUE** (5 chiffres). Ouvre http://127.0.0.1:8000, tape ce code, choisis « Gérant » puis le code secret `1234` (ajoute `--employe 5678` à la commande pour avoir aussi un code Employé). Change les codes secrets avant de mettre en ligne (menu Plus).
`--demo` ajoute 6 produits d'exemple. Sans `--demo`, la boutique est vide.

Tests automatiques : `set DEBUG=True` puis `python manage.py test boutique`

> Le projet lit sa configuration dans des variables d'environnement (SECRET_KEY, DEBUG, DATABASE_URL, CLOUDINARY_URL).
> Sur Windows (cmd) : `set DEBUG=True`. Sur Render, on les saisit dans l'onglet Environment.

## 2. Mettre en ligne (Render + Neon, gratuit)

1. **GitHub** : crée un dépôt et envoie ce dossier (le fichier `.gitignore` empêche d'envoyer `.env` et la base locale).
2. **Neon** (neon.com) : crée un projet, copie la « connection string » (`postgresql://...`).
3. **Cloudinary** (facultatif au début) : crée un compte gratuit, copie la variable `CLOUDINARY_URL` (`cloudinary://...`). Sans elle, les photos sont gardées sur le disque de Render et **sont perdues à chaque redémarrage**.
4. **Render** (render.com) : *New > Web Service*, relie le dépôt GitHub, plan **Free**.
   - Build Command : `./build.sh`
   - Start Command : `gunicorn config.wsgi`
   - Environment (variables) :
     - `SECRET_KEY` = une longue chaîne au hasard
     - `DATABASE_URL` = l'adresse Neon
     - `PYTHON_VERSION` = `3.12.7` (ou le fichier `.python-version` du dépôt)
     - `CLOUDINARY_URL` = l'adresse Cloudinary (si utilisée)
     - `DEBUG` = `False` (ou ne pas la mettre)
5. **Créer la boutique** (une seule fois). Render gratuit n'a pas de terminal : lance la commande depuis ton ordinateur, en pointant vers Neon :
   ```bash
   set DATABASE_URL=postgresql://...adresse Neon...
   set DEBUG=True
   python manage.py migrate
   python manage.py creer_boutique "Nom de la boutique" 1234 --employe 5678
   ```
   Note le **CODE BOUTIQUE** affiché. Puis change le code secret dans l'application (menu Plus > Changer les codes).
6. **Installer sur le téléphone** : ouvre l'adresse `.onrender.com` dans Chrome, menu ⋮ > « Ajouter à l'écran d'accueil ».
7. **Éviter l'endormissement** (facultatif) : un service gratuit de ping (ex. UptimeRobot) qui visite `https://ton-adresse.onrender.com/connexion/` toutes les 5 à 10 minutes.

## 3. Démarrer à zéro (les produits de ta mère)

- **Ne mets pas `--demo`** quand tu crées la boutique : elle est alors complètement vide (0 produit, 0 vente, 0 stock).
- Dans « Nouveau produit », tous les chiffres commencent à 0 : touche la case et tape directement le nombre.
- Si tu as fait des essais (ventes de test, produits d'exemple), remets tout à zéro avant le vrai démarrage :
  ```bash
  python manage.py remettre_a_zero --boutique 48213          # montre ce qui serait effacé, sans rien effacer
  python manage.py remettre_a_zero --boutique 48213 --oui    # efface les ventes et met tous les stocks à 0 (produits gardés)
  python manage.py remettre_a_zero --boutique 48213 --oui --tout   # efface aussi les produits
  ```
  `48213` = le code de la boutique concernée (obligatoire dès qu'il y a plusieurs boutiques : les autres ne sont jamais touchées). Le nom et les codes de la boutique sont gardés. Sur Neon, lance la commande depuis ton ordinateur avec `DATABASE_URL` (voir plus haut).

## 4. Inviter un autre commerçant

Le commerçant crée **lui-même** sa boutique et choisit **son** code secret : tu ne les connais pas.

1. Crée un code d'invitation (à usage unique, valable 7 jours) :
   ```bash
   python manage.py creer_invitation --note "Boutique de Moussa"
   ```
   (sur Neon : avec `set DATABASE_URL=...` comme pour le reste). Tu peux aussi le faire dans l'administration du site (`/admin/`, après `python manage.py createsuperuser`) : Invitations > Ajouter.
2. Donne-lui le code à 8 chiffres (ex. `3682 0555`).
3. Sur son téléphone, il ouvre l'adresse, touche **« Créer ma boutique »**, écrit le code d'invitation, le nom de sa boutique et choisit son code secret (2 fois).
4. L'écran « Bienvenue » lui montre le **code de sa boutique** (5 chiffres) : il doit le noter sur papier. Il le retrouve ensuite dans le menu Plus.
5. Sur un autre téléphone, il tape le code boutique + son code secret. Sur le même téléphone, le code boutique est retenu : il ne tape plus que son code secret.

Chaque boutique ne voit que ses propres produits et ventes. Toi, tu vois tout (base de données, administration) : préviens les commerçants.
Après 10 codes d'invitation faux, la création de boutiques est bloquée quelques minutes.

## 5. Messages vocaux (bouton haut-parleur)

Enregistre les fichiers décrits dans `boutique/static/boutique/audio/LISEZMOI.txt` (français « fr », mooré « mos »).
Si un fichier manque, le bouton ne fait rien.

## 6. Ce qui est déjà fait / pas encore fait

Fait : plusieurs boutiques avec invitation, connexion code boutique + PIN avec blocage après 5 essais, profils Gérant/Employé, vente avec calcul du stock, prix d'achat et bénéfice,
historique et annulation, retrait de stock, photos réduites à 400 px sur le téléphone, ventes gardées sans réseau puis envoyées sans doublon.

Pas encore fait (version 2 du cahier des charges) : reconnaissance du produit par la photo, reconnaissance vocale du mooré,
graphique par jour dans Gains, plusieurs employés avec chacun leur code (V1 : un seul code employé).

## 7. Sauvegardes

Neon gratuit ne garde que 6 heures d'historique. Une fois par semaine, exporte les données depuis ton ordinateur :
```bash
set DATABASE_URL=postgresql://...adresse Neon...
set DEBUG=True
python manage.py dumpdata boutique --indent 2 > sauvegarde.json
```
