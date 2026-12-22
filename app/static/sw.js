"use strict";
// Apenas navegações no painel. Vídeos, APIs e credenciais nunca entram em cache.
self.addEventListener("activate", event => event.waitUntil(self.clients.claim()));
self.addEventListener("fetch", event => {
  const url = new URL(event.request.url);
  if (event.request.mode !== "navigate" || event.request.method !== "GET" ||
      url.origin !== self.location.origin || url.pathname !== "/") return;
  event.respondWith(fetch(event.request).catch(() => new Response(`<!doctype html>
    <html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
    <meta http-equiv="refresh" content="8"><title>Utisoft CFTV Manager</title>
    <style>body{background:#090e15;color:#edf3fa;font:16px/1.55 system-ui;display:grid;min-height:90vh;place-items:center}
    main{max-width:32rem;padding:2rem}a,h1{color:#45e2bf}h1{font-size:1.5rem}</style></head>
    <body><main><h1>Utisoft CFTV Manager</h1><h2>Aguardando o servidor local</h2>
    <p>Vamos tentar novamente em 8 segundos. Se o painel não abrir, inicie o servidor na pasta do programa.</p>
    <p>Linux · <code>bash iniciar-linux.sh</code><br>Windows · <code>iniciar-windows.cmd</code></p>
    <a href="/">Tentar agora</a></main></body></html>`,
    {headers:{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store"}})));
});
