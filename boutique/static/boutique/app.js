/* StockProd - comportements communs à toutes les pages */
(function () {
  "use strict";

  const corps = document.body;

  function lire(cle, defaut) {
    try { return localStorage.getItem(cle) || defaut; } catch (e) { return defaut; }
  }
  function ecrire(cle, valeur) {
    try { localStorage.setItem(cle, valeur); } catch (e) { /* stockage indisponible */ }
  }

  /* ---- Application installable + fonctionnement hors-ligne ---- */
  if ("serviceWorker" in navigator && corps.dataset.sw) {
    navigator.serviceWorker.register(corps.dataset.sw, { scope: "/" }).catch(function () {});
  }

  /* ---- À la sortie, on vide la mémoire des pages (téléphone partagé) ---- */
  document.querySelectorAll("[data-deconnexion]").forEach(function (lien) {
    lien.addEventListener("click", function () {
      try {
        localStorage.removeItem("fb_file_ventes");
        if (window.caches) caches.keys().then(function (cles) { cles.forEach(function (c) { caches.delete(c); }); });
      } catch (e) { /* rien */ }
    });
  });

  /* ---- Indicateur de connexion ---- */
  const etat = document.getElementById("etat-reseau");
  const etatTexte = document.getElementById("etat-texte");
  function majReseau() {
    if (!etat) return;
    const en_ligne = navigator.onLine;
    etat.classList.toggle("hors", !en_ligne);
    etatTexte.textContent = en_ligne ? "En ligne" : "Pas de réseau : les ventes sont gardées";
  }
  window.addEventListener("online", majReseau);
  window.addEventListener("offline", majReseau);
  majReseau();

  /* ---- Haut-parleur : lit un message enregistré (français ou mooré) ---- */
  const bouton = document.getElementById("haut-parleur");
  const langue = document.getElementById("langue");
  let langueCourante = lire("fb_langue", "fr");
  function majLangue() { if (langue) langue.textContent = langueCourante === "fr" ? "FR" : "MO"; }
  majLangue();
  if (langue) {
    langue.addEventListener("click", function () {
      langueCourante = langueCourante === "fr" ? "mos" : "fr";
      ecrire("fb_langue", langueCourante);
      majLangue();
    });
  }
  if (bouton) {
    bouton.addEventListener("click", function () {
      const page = corps.dataset.page || "connexion";
      const fichier = corps.dataset.audioBase + page + "-" + langueCourante + ".mp3";
      const audio = new Audio(fichier);
      bouton.classList.add("joue");
      audio.addEventListener("ended", function () { bouton.classList.remove("joue"); });
      audio.addEventListener("error", function () { bouton.classList.remove("joue"); });
      audio.play().catch(function () { bouton.classList.remove("joue"); });
    });
  }

  /* ---- Clavier du code PIN ---- */
  const clavier = document.getElementById("clavier");
  if (clavier) {
    const champPin = document.getElementById("pin");
    const ronds = document.querySelectorAll("#ronds span");
    const ouvrir = document.getElementById("ouvrir");
    function afficher() {
      ronds.forEach(function (r, i) { r.classList.toggle("plein", i < champPin.value.length); });
      ouvrir.disabled = champPin.value.length !== 4;
    }
    clavier.addEventListener("click", function (e) {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.chiffre !== undefined && champPin.value.length < 4) champPin.value += b.dataset.chiffre;
      if (b.hasAttribute("data-effacer")) champPin.value = champPin.value.slice(0, -1);
      afficher();
    });
    document.querySelectorAll(".choix-role [data-role]").forEach(function (b) {
      b.addEventListener("click", function () {
        document.getElementById("role").value = b.dataset.role;
        document.querySelectorAll(".choix-role [data-role]").forEach(function (x) { x.classList.toggle("actif", x === b); });
      });
    });
    afficher();
  }

  /* ---- Boutons + / - et montants rapides ---- */
  document.addEventListener("click", function (e) {
    const b = e.target.closest("[data-pas], [data-ajout]");
    if (!b) return;
    const carte = b.closest(".carte");
    const champ = carte && carte.querySelector("[data-champ]");
    if (!champ) return;
    const valeur = parseInt(champ.value, 10) || 0;
    const delta = parseInt(b.dataset.pas || b.dataset.ajout, 10);
    champ.value = Math.max(0, valeur + delta);
  });

  /* ---- Les cases de nombres : en touchant, le 0 est sélectionné, on tape directement ---- */
  document.querySelectorAll("[data-champ]").forEach(function (champ) {
    champ.addEventListener("focus", function () { champ.select(); });
  });

  /* ---- Photo : deux boutons, l'appareil photo (caméra arrière) ou la galerie ---- */
  document.querySelectorAll("[data-photo]").forEach(function (bouton) {
    bouton.addEventListener("click", function () {
      const input = document.getElementById("id_photo");
      if (!input) return;
      if (bouton.dataset.photo === "camera") input.setAttribute("capture", "environment");
      else input.removeAttribute("capture");
      input.click();
    });
  });

  /* ---- Photo : on la réduit sur le téléphone avant l'envoi (économise la connexion et l'espace gratuit) ---- */
  const MAX = 400;
  document.querySelectorAll("input[data-redimensionner]").forEach(function (input) {
    input.addEventListener("change", function () {
      const fichier = input.files && input.files[0];
      if (!fichier || !fichier.type.startsWith("image/")) return;
      const image = new Image();
      image.onload = function () {
        const ratio = Math.min(1, MAX / Math.max(image.width, image.height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.round(image.width * ratio);
        canvas.height = Math.round(image.height * ratio);
        canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
        canvas.toBlob(function (blob) {
          if (!blob) return;
          try {
            const transfert = new DataTransfer();
            transfert.items.add(new File([blob], "photo.jpg", { type: "image/jpeg" }));
            input.files = transfert.files;
          } catch (e) { /* ancien navigateur : la photo part en taille normale */ }
          const apercu = document.getElementById("apercu");
          if (apercu) apercu.innerHTML = "";
          if (apercu) { const img = document.createElement("img"); img.src = canvas.toDataURL("image/jpeg", 0.7); apercu.appendChild(img); }
        }, "image/jpeg", 0.7);
        URL.revokeObjectURL(image.src);
      };
      image.src = URL.createObjectURL(fichier);
    });
  });
})();
