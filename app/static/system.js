"use strict";

// Preferências do monitor local, independentes da configuração do gravador.
const monitoring = (() => {
  const key = "utisoft.monitoring";
  const dialog = document.getElementById("system");
  const form = document.getElementById("preferences");
  const fields = form.elements;
  const defaults = {keep:false, protect:false, live:false, idle:20, total:8};
  function read() {
    try {
      const data = JSON.parse(localStorage.getItem(key)) || {};
      return {
        total:[1,2,4,8,9,16,32].includes(data.total) ? data.total : defaults.total,
        keep:data.keep === true, protect:data.protect === true, live:data.live === true,
        idle:[10,20,60,120].includes(data.idle) ? data.idle : 20
      };
    } catch { return {...defaults}; }
  }
  let options = read();
  let socket = null, subscribed = "", timer = null;
  let away = document.hidden || !document.hasFocus();
  let leaving = false;

  function disconnect() {
    clearTimeout(timer);
    if (socket) {
      socket.onclose = null;
      socket.close();
      socket = null;
    }
    subscribed = "";
  }

  // A presença independe dos temporizadores que podem parar em abas ocultas.
  function sync() {
    const channels = channelList(cameras.filter(c => !c.card.hidden));
    if (!options.keep || leaving || !channels || !window.WebSocket) return disconnect();
    if (socket && subscribed === channels && socket.readyState <= WebSocket.OPEN) return;
    disconnect();
    subscribed = channels;
    socket = new WebSocket("ws://" + location.host + "/presenca/" + channels);
    socket.onclose = () => {
      socket = null;
      timer = setTimeout(sync, 4000);
    };
  }

  function visibility() {
    const wasAway = away;
    away = document.hidden || !document.hasFocus();
    if (!wasAway || away || leaving) return;
    sync();
    if (!options.protect && !options.live && !options.keep) return;
    for (const camera of cameras) {
      if (!camera.card.hidden) camera.resume(options);
    }
    poll();
  }

  function fill(values) {
    for (const name of ["keep","protect","live"]) fields[name].checked = values[name];
    fields.cameraCount.value = values.total;
    fields.idle.value = values.idle;
  }

  function apply(values) {
    const changed = options.total !== values.total;
    options = values;
    if (changed) return configureCameras();
    sync();
    poll();
  }

  document.getElementById("systemButton").onclick = () => {
    fill(options);
    document.getElementById("systemWarning").hidden = false;
    dialog.showModal();
  };
  document.getElementById("defaults").onclick = () => fill(defaults);
  document.getElementById("closeSystem").onclick = () => dialog.close();
  form.onsubmit = event => {
    event.preventDefault();
    const values = {total:Number(fields.cameraCount.value), keep:fields.keep.checked, protect:fields.protect.checked,
      live:fields.live.checked, idle:Number(fields.idle.value)};
    apply(values);
    try {
      localStorage.setItem(key, JSON.stringify(values));
      dialog.close();
    } catch {
      document.getElementById("systemWarning").textContent =
        "Opções aplicadas nesta aba. O navegador bloqueou o salvamento das preferências.";
    }
  };
  window.addEventListener("storage", event => {
    if (event.key === key || event.key === null) apply(read());
  });
  window.addEventListener("blur", () => { away = true; });
  window.addEventListener("focus", visibility);
  document.addEventListener("visibilitychange", visibility);
  window.addEventListener("pagehide", () => { leaving = true; disconnect(); });
  window.addEventListener("pageshow", () => { leaving = false; sync(); visibility(); });
  return {
    sync,
    get total() { return options.total; },
    get idle() { return options.idle; },
    get protected() { return options.protect && (away || document.hidden); }
  };
})();
