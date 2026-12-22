"use strict";
(() => {
  const standalone = matchMedia("(display-mode: standalone)");
  const banner = document.getElementById("installBanner");
  const button = document.getElementById("installApp");
  const alternative = document.getElementById("installFromSystem");
  const status = document.getElementById("installStatus");
  let pending = null, installed = false, dismissed = false;
  try { dismissed = sessionStorage.getItem("utisoft.installLater") === "1"; } catch {}

  function render() {
    const running = standalone.matches || installed;
    banner.hidden = running || !pending || dismissed;
    alternative.hidden = running || !pending;
    status.textContent = running ? "Aplicativo instalado." : pending
      ? "Abra o painel em uma janela própria pelo menu de aplicativos."
      : "Se o navegador oferecer a instalação, use o menu dele ou o ícone na barra de endereços.";
  }

  window.addEventListener("beforeinstallprompt", event => {
    event.preventDefault();
    pending = event;
    render();
  });
  window.addEventListener("appinstalled", () => {
    pending = null;
    installed = true;
    render();
  });
  standalone.addEventListener("change", render);
  document.getElementById("installLater").onclick = () => {
    dismissed = true;
    try { sessionStorage.setItem("utisoft.installLater", "1"); } catch {}
    render();
  };
  button.onclick = alternative.onclick = async () => {
    const prompt = pending;
    if (!prompt) return;
    pending = null;
    render();
    try {
      await prompt.prompt();
      const choice = await prompt.userChoice;
      if (choice.outcome === "dismissed") dismissed = true;
    } catch {
      status.textContent = "Não foi possível abrir a instalação. Tente pelo menu do navegador.";
    }
  };
  render();
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {
      console.warn("A tela de espera do Utisoft não está disponível neste navegador.");
    });
  }
})();
