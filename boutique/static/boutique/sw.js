/* StockProd - fonctionnement hors-ligne : on essaie le réseau d'abord, sinon la dernière copie gardée */
const NOM_CACHE = "stockprod-v1";

self.addEventListener("install", function () { self.skipWaiting(); });

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys().then(function (cles) {
      return Promise.all(cles.filter(function (c) { return c !== NOM_CACHE; }).map(function (c) { return caches.delete(c); }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("fetch", function (event) {
  const requete = event.request;
  if (requete.method !== "GET") return;
  const url = new URL(requete.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/admin") || url.pathname.startsWith("/deconnexion")) return;

  event.respondWith(
    fetch(requete)
      .then(function (reponse) {
        if (reponse.ok && !reponse.redirected) {
          const copie = reponse.clone();
          caches.open(NOM_CACHE).then(function (cache) { cache.put(requete, copie); });
        }
        return reponse;
      })
      .catch(function () {
        return caches.match(requete).then(function (copie) {
          return copie || new Response("Pas de réseau. Réessayez plus tard.", { status: 503, headers: { "Content-Type": "text/plain; charset=utf-8" } });
        });
      })
  );
});
