/* StockProd - caisse : panier, validation, et file d'attente quand il n'y a pas de réseau */
(function () {
  "use strict";

  const CLE_FILE = "fb_file_ventes";
  const grille = document.getElementById("grille");
  const panierBloc = document.getElementById("panier");
  const lignesBloc = document.getElementById("lignes-panier");
  const totalEl = document.getElementById("total");
  const erreurEl = document.getElementById("erreur-vente");
  const valider = document.getElementById("valider");
  const infoFile = document.getElementById("info-file");
  const recherche = document.getElementById("recherche");
  const panier = {}; // id -> {nom, prix, stock, qte}

  function csrf() {
    const m = document.cookie.match(/csrftoken=([^;]+)/);
    return m ? m[1] : "";
  }
  function fcfa(n) { return n.toLocaleString("fr-FR").replace(/ | /g, " ") + " FCFA"; }

  /* ---- File d'attente des ventes non envoyées ---- */
  function lireFile() {
    try { return JSON.parse(localStorage.getItem(CLE_FILE) || "[]"); } catch (e) { return []; }
  }
  function ecrireFile(f) {
    try { localStorage.setItem(CLE_FILE, JSON.stringify(f)); } catch (e) { /* rien */ }
  }
  function majInfoFile() {
    const n = lireFile().length;
    infoFile.hidden = n === 0;
    infoFile.textContent = n ? "! " + n + " vente(s) gardée(s) sur le téléphone, envoi dès que le réseau revient." : "";
  }

  async function envoyer(vente) {
    try {
      const r = await fetch("/vendre/valider/", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf(), "X-Requested-With": "fetch" },
        body: JSON.stringify(vente),
      });
      if (r.ok) return { etat: "ok" };
      if (r.status >= 500 || r.status === 401 || r.status === 403) return { etat: "reessayer" };
      let message = "Vente refusée.";
      try { message = (await r.json()).erreur || message; } catch (e) { /* rien */ }
      return { etat: "refus", message: message };
    } catch (e) {
      return { etat: "reessayer" }; // pas de réseau
    }
  }

  let envoiEnCours = false;
  async function vider() {
    if (envoiEnCours) return; // un seul envoi à la fois, sinon une vente pourrait partir deux fois
    envoiEnCours = true;
    try {
      const file = lireFile();
      const restantes = [];
      for (const vente of file) {
        const res = await envoyer(vente);
        if (res.etat === "reessayer") restantes.push(vente);
        else if (res.etat === "refus") { alert("Une vente gardée a été refusée : " + res.message); }
      }
      // On garde aussi les ventes ajoutées pendant l'envoi
      const nouvelles = lireFile().filter(function (v) { return !file.some(function (f) { return f.ref === v.ref; }); });
      ecrireFile(restantes.concat(nouvelles));
    } finally {
      envoiEnCours = false;
      majInfoFile();
    }
  }

  /* ---- Panier ---- */
  function dessiner() {
    const ids = Object.keys(panier);
    panierBloc.hidden = ids.length === 0;
    lignesBloc.innerHTML = "";
    let total = 0;
    ids.forEach(function (id) {
      const p = panier[id];
      total += p.prix * p.qte;
      const ligne = document.createElement("div");
      ligne.className = "panier-ligne";
      ligne.innerHTML = '<div><b></b><div class="detail"></div></div><div class="pm"><button type="button" class="moins" aria-label="Moins">−</button><button type="button" class="plus" aria-label="Plus">+</button></div>';
      ligne.querySelector("b").textContent = p.nom + " × " + p.qte;
      ligne.querySelector(".detail").textContent = fcfa(p.prix * p.qte);
      ligne.querySelector(".moins").addEventListener("click", function () { changer(id, -1); });
      ligne.querySelector(".plus").addEventListener("click", function () { changer(id, 1); });
      lignesBloc.appendChild(ligne);
    });
    totalEl.textContent = fcfa(total);
    grille.querySelectorAll(".produit-carte").forEach(function (carte) {
      const p = panier[carte.dataset.id];
      const compteur = carte.querySelector(".compteur");
      carte.classList.toggle("choisi", !!p);
      compteur.hidden = !p;
      if (p) compteur.textContent = p.qte;
    });
  }

  function changer(id, delta) {
    const p = panier[id];
    if (!p) return;
    const nouvelle = p.qte + delta;
    if (nouvelle <= 0) delete panier[id];
    else if (nouvelle > p.stock) { montrerErreur("Il ne reste que " + p.stock + " " + p.nom + "."); return; }
    else p.qte = nouvelle;
    montrerErreur("");
    dessiner();
  }

  function montrerErreur(texte) {
    erreurEl.hidden = !texte;
    erreurEl.textContent = texte ? "✗ " + texte : "";
  }

  grille.addEventListener("click", function (e) {
    const carte = e.target.closest(".produit-carte");
    if (!carte || carte.disabled) return;
    const id = carte.dataset.id;
    if (!panier[id]) {
      panier[id] = { nom: carte.dataset.nom, prix: parseInt(carte.dataset.prix, 10), stock: parseInt(carte.dataset.stock, 10), qte: 0 };
    }
    changer(id, 1);
  });

  if (recherche) {
    recherche.addEventListener("input", function () {
      const q = recherche.value.trim().toLowerCase();
      grille.querySelectorAll(".produit-carte").forEach(function (carte) {
        carte.hidden = q !== "" && carte.dataset.nom.toLowerCase().indexOf(q) === -1;
      });
    });
  }

  function nouvelleRef() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
  }

  valider.addEventListener("click", async function () {
    const ids = Object.keys(panier);
    if (!ids.length) return;
    valider.disabled = true;
    montrerErreur("");
    const vente = { ref: nouvelleRef(), articles: ids.map(function (id) { return { id: parseInt(id, 10), qte: panier[id].qte }; }) };
    const res = await envoyer(vente);
    if (res.etat === "refus") {
      montrerErreur(res.message);
      valider.disabled = false;
      return;
    }
    if (res.etat === "reessayer") {
      const file = lireFile();
      file.push(vente);
      ecrireFile(file);
      majInfoFile();
    }
    // Vente enregistrée (ou gardée sur le téléphone) : on remet la caisse à zéro
    // et on met à jour les stocks affichés.
    ids.forEach(function (id) {
      const carte = grille.querySelector('.produit-carte[data-id="' + id + '"]');
      const reste = panier[id].stock - panier[id].qte;
      carte.dataset.stock = reste;
      if (reste <= 0) {
        carte.disabled = true;
        carte.classList.add("fini");
      }
      delete panier[id];
    });
    dessiner();
    valider.disabled = false;
    valider.textContent = "✓ Vente enregistrée";
    setTimeout(function () { valider.textContent = "✓ Valider la vente"; }, 1500);
  });

  window.addEventListener("online", vider);
  majInfoFile();
  if (navigator.onLine) vider();
})();
