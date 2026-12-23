"use strict";
const $ = selector => document.querySelector(selector);
const grid = $("#grid");
let capacity = 9, start = 0, enlarged = null;
const cameras = [];
const mode = $("#mode");
const fit = $("#fit");
try {
  const saved = localStorage.getItem("utisoft.fit");
  if (["contain", "cover", "fill"].includes(saved)) fit.value = saved;
} catch {}
grid.style.setProperty("--fit", fit.value);
fit.onchange = () => {
  grid.style.setProperty("--fit", fit.value);
  try { localStorage.setItem("utisoft.fit", fit.value); } catch {}
};
try {
  if (localStorage.getItem("utisoft.mode") === "stable") mode.value = "stable";
} catch {}
mode.onchange = () => {
  try { localStorage.setItem("utisoft.mode", mode.value); } catch {}
  for (const camera of cameras) {
    camera.reset();
    camera.retryAt = 0;
    camera.fallback = false;
    show(camera.card, "conectando");
  }
  poll();
};
let busy = false, refresh = false;
const states = {
  pendente: ["Pendente", "Conecte a CAM01 ao gravador"],
  invalida: ["Erro", "URL RTSP inválida. Revise o arquivo .env"],
  conectando: ["Conectando", "Aguardando sinal da câmera…"],
  online: ["Ao vivo", ""],
  pausada: ["Pausada", ""],
  parado: ["Sem atualização", ""],
  offline: ["Offline", "Sem sinal. Reconexão automática…"],
  erro: ["Erro", "Não foi possível iniciar o FFmpeg."],
  servidor: ["Desconectado", "Servidor local indisponível."],
  video: ["Erro", "Não foi possível reproduzir o vídeo."],
  inativa: ["Inativa", "Canal não habilitado"]
};

function updateSummary() {
  const visible = cameras.filter(c => !c.card.hidden);
  const online = visible.filter(c => c.card.dataset.state === "online").length;
  const stable = visible.filter(c => c.active && !c.fast).length;
  const fallback = mode.value === "fast" && stable ? " · " + stable + " em HLS" : "";
  const summary = $("#summary");
  summary.dataset.live = online > 0;
  const text = online + " de " + visible.length + " ao vivo nesta página" + fallback;
  if (summary.textContent !== text) summary.textContent = text;
}

function show(card, state) {
  const [label, message] = states[state];
  if (card.dataset.state === state) return;
  card.dataset.state = state;
  const setupButton = card.querySelector(".configure");
  if (setupButton) setupButton.hidden = !["pendente", "invalida"].includes(state);
  card.querySelector(".badge").textContent = label;
  card.querySelector(".message span").textContent = message;
  card.querySelector(".message").hidden = !message;
  card.querySelector(".retry").hidden = !["offline","erro","servidor","video"].includes(state);
}

function zoom(card) {
  if (document.fullscreenElement === card) document.exitFullscreen().catch(() => {});
  enlarged = enlarged ? null : card;
  card.classList.toggle("zoom", !!enlarged);
  const button = card.querySelector(".expand");
  button.title = enlarged ? "Restaurar (Esc)" : "Ampliar " + card.querySelector("strong").textContent;
  button.setAttribute("aria-label", button.title);
  button.querySelector("path").setAttribute("d", enlarged
    ? "M4 9h5V4m6 0v5h5m0 6h-5v5m-6 0v-5H4"
    : "M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5");
  $("main section").inert = $("footer").inert = !!enlarged;
  for (const item of grid.children) item.inert = !!enlarged && item !== enlarged;
}

function addCamera(n) {
  const card = $("template").content.firstElementChild.cloneNode(true);
  const name = cameraName(n);
  card.querySelector("strong").textContent = name;
  const button = card.querySelector(".expand");
  button.title = "Ampliar " + name;
  button.setAttribute("aria-label", button.title);
  button.onclick = () => zoom(card);
  card.ondblclick = event => {
    if (event.target.closest("button")) return;
    zoom(card);
    // A ampliação na janela continua funcionando se o navegador negar a tela cheia.
    if (enlarged && !document.fullscreenElement) card.requestFullscreen?.().catch(() => {});
  };
  card.querySelector(".star").onclick = () => setSpotlight(featured === n ? 0 : n);
  cameras.push(new Camera(card, n));
  if (n === 1) {
    const setupButton = document.createElement("button");
    setupButton.className = "configure";
    setupButton.textContent = "Configurar DVR";
    setupButton.onclick = () => $("#settings").click();
    card.querySelector(".message").append(setupButton);
  }
  show(card, "conectando");
  grid.append(card);
}
document.addEventListener("keydown", e => {
  if (e.key !== "Escape" || $("dialog[open]")) return;
  if (enlarged) zoom(enlarged);
  else if (!showMenus.hidden) showMenus.click();
});
document.addEventListener("fullscreenchange", event => {
  if (document.fullscreenElement) return;
  if (event.target === document.documentElement && !showMenus.hidden) {
    if (enlarged) zoom(enlarged);
    showMenus.click();
  } else if (enlarged === event.target) {
    zoom(enlarged);
  }
});

const showMenus = $("#showMenus");
let fadeTimer;
function revealMenusButton() {
  showMenus.classList.remove("faded");
  clearTimeout(fadeTimer);
  fadeTimer = setTimeout(() => showMenus.classList.add("faded"), 3000);
}
$("#onlyCameras").onclick = () => {
  // O elemento raiz inclui a grade, os diálogos e o botão de retorno.
  // Se a tela cheia for bloqueada, os menus continuam ocultos na janela.
  document.documentElement.requestFullscreen?.({navigationUI:"hide"}).catch(() => {});
  document.body.classList.add("only-cameras");
  showMenus.hidden = false;
  revealMenusButton();
  document.addEventListener("pointermove", revealMenusButton);
  document.addEventListener("pointerdown", revealMenusButton);
};
showMenus.onclick = () => {
  if (document.fullscreenElement === document.documentElement) {
    document.exitFullscreen().catch(() => {});
  }
  document.body.classList.remove("only-cameras");
  showMenus.hidden = true;
  clearTimeout(fadeTimer);
  document.removeEventListener("pointermove", revealMenusButton);
  document.removeEventListener("pointerdown", revealMenusButton);
  $("#onlyCameras").focus({preventScroll:true});
};

function channelList(visible) {
  return visible.length ? "c" + visible.map(camera => camera.number).join(",") : "";
}

const spotlight = $("#spotlight");
let featured = 0;
try { featured = Number(localStorage.getItem("utisoft.featured")) || 0; } catch {}
function setSpotlight(number) {
  featured = number;
  try { localStorage.setItem("utisoft.featured", number); } catch {}
  arrange();
}
spotlight.onchange = () => setSpotlight(Number(spotlight.value));

const desktop = matchMedia("(min-width:900px) and (min-height:600px)");
const phone = matchMedia("(max-width:650px)");
const tablet = matchMedia("(max-width:950px)");
for (const media of [desktop, phone, tablet]) media.addEventListener("change", arrange);

function columnsFor(count) {
  if (count === 8) return 4;
  if (count === 32) return 8;
  return Math.ceil(Math.sqrt(count));
}

// Só muda a geometria. Os vídeos continuam nos mesmos elementos, sem reconexão.
function arrange() {
  const visible = cameras.filter(c => !c.card.hidden);
  const total = visible.length;
  const main = total > 1 && visible.find(c => c.number === featured);
  spotlight.hidden = total < 2;
  spotlight.replaceChildren(new Option("Sem destaque", 0),
    ...visible.map(c => new Option("Destacar " + cameraName(c.number), c.number)));
  spotlight.value = main ? main.number : 0;

  let columns = columnsFor(total), width = 0, height = 0;
  if (main) {
    width = 2;
    height = total <= 4 ? total - 1 : 2;
    columns = total <= 4 ? 3 : Math.ceil(Math.sqrt(total + 3));
  }
  if (!desktop.matches && tablet.matches) {
    columns = phone.matches || total === 1 ? 1 : 2;
    if (main) {
      width = columns;
      height = columns === 1 ? 1 : 2;
    }
  }
  // Subdivide as colunas para que a última fileira ocupe toda a largura.
  const cells = total + (main ? width * height - 1 : 0);
  const last = cells % columns;
  const units = last || 1;
  grid.style.setProperty("--cols", columns * units);
  grid.classList.toggle("dense", columns >= 5);
  let index = 0;
  for (const camera of visible) {
    const card = camera.card, active = camera === main;
    const star = card.querySelector(".star");
    star.hidden = total === 1;
    star.title = (active ? "Remover destaque de " : "Destacar ") + cameraName(camera.number);
    star.setAttribute("aria-label", star.title);
    star.setAttribute("aria-pressed", active);
    card.classList.toggle("featured", active);
    const span = active ? width * units : (++index > total - (main ? 1 : 0) - last ? columns : units);
    card.style.gridColumn = "span " + span;
    card.style.gridRow = "span " + (active ? height : 1);
  }
}

function layout(offset) {
  const count = capacity, total = cameras.length;
  start = Math.floor(offset / count) * count;
  cameras.forEach(({card}, i) => card.hidden = i < start || i >= start + count);
  arrange();
  for (const button of $("nav").children) {
    button.setAttribute("aria-pressed", Number(button.value) === count);
  }
  const end = Math.min(total, start + count);
  $("#range").textContent = (start + 1 === end ? "Câmera " + end
    : "Câmeras " + (start + 1) + " a " + end) + " de " + total;
  $("#pages").hidden = count >= total;
  $("#page").textContent = (start / count + 1) + " / " + Math.ceil(total / count);
  $("#prev").disabled = start === 0;
  $("#next").disabled = end >= total;
  for (const camera of cameras) {
    if (camera.card.hidden && camera.active) camera.reset();
  }
  monitoring.sync();
  updateSummary();
  poll();
}

function configureCameras() {
  if (enlarged) zoom(enlarged);
  const total = monitoring.total;
  while (cameras.length > total) {
    const camera = cameras.pop();
    camera.card.hidden = true;
    camera.reset();
    camera.card.remove();
  }
  while (cameras.length < total) addCamera(cameras.length + 1);

  const channel = $("#channel");
  const previous = Number(channel.value);
  channel.replaceChildren(...cameras.map(c => new Option(cameraName(c.number), c.number)));
  channel.value = previous > 0 && previous <= total ? previous : 1;

  $("nav").replaceChildren();
  for (const count of [1, 2, 4, 8, 9, 16, 32]) {
    const columns = columnsFor(count);
    const button = document.createElement("button");
    const icon = document.createElement("i");
    icon.style.gridTemplateColumns = "repeat(" + columns + ",1fr)";
    for (let j = 0; j < count; j++) icon.append(document.createElement("b"));
    button.append(icon, columns + "×" + count / columns);
    button.value = count;
    button.onclick = () => { capacity = count; layout(start); };
    $("nav").append(button);
    if (count >= total) {
      capacity = count;
      break;
    }
  }
  layout(0);
}
$("#prev").onclick = () => layout(start - capacity);
$("#next").onclick = () => layout(start + capacity);
configureCameras();

async function poll(retry = 0) {
  if (busy) { refresh = true; return; }
  busy = true;
  const visible = cameras.filter(camera => !camera.card.hidden);
  const channels = channelList(visible);
  try {
    const response = await fetch("/api/cameras?canais=" + channels + "&retry=" + retry + "&inatividade=" + monitoring.idle, {
      method:"POST", headers:{"X-Painel":"1"}, signal:AbortSignal.timeout(6000)
    });
    if (!response.ok) throw Error();
    const status = await response.json();
    for (const camera of visible) {
      if (!camera.card.hidden) camera.update(status[camera.number]);
    }
  } catch {
    for (const camera of visible) camera.update({estado:"servidor"});
  } finally {
    busy = false;
    updateSummary();
    if (refresh) { refresh = false; poll(); }
  }
}
function tick() { $("time").textContent = new Date().toLocaleString("pt-BR"); }
tick();
setInterval(tick, 1000);
setInterval(poll, 2000);

$("#aboutButton").onclick = () => $("#about").showModal();
const modal = $("#setup").closest("dialog");
const form = $("#setup");
const feedback = $("#feedback");
const password = form.elements.password;
let ticket = null;
let sending = false;

function invalidate() {
  ticket = null;
  $("#verified").checked = false;
  $("#save").disabled = true;
  $("#result").hidden = true;
  $("#result img").removeAttribute("src");
  feedback.className = "";
  feedback.textContent = "Teste a conexão e confira a imagem antes de salvar.";
}

function changeFormat() {
  const manual = $("#format").value === "manual";
  $("#custom").hidden = !manual;
  form.elements.path.required = manual;
}

const connection = form.elements.connection;
const address = form.elements.ip;
let addresses, previousConnection;
function showAddress() {
  const remote = connection.value === "ddns";
  previousConnection = connection.value;
  $("#hostLabel").textContent = remote ? "Domínio DDNS" : "Endereço IP";
  $("#ddnsHint").hidden = !remote;
  address.placeholder = remote ? "dvr.exemplo.com" : "IPv4 da rede local";
  address.maxLength = remote ? 253 : 15;
  address.value = addresses[connection.value];
}
connection.onchange = () => {
  addresses[previousConnection] = address.value;
  showAddress();
  invalidate();
  address.focus();
};

let settingsRequest;
async function openSettings() {
  if (modal.open) return;
  invalidate();
  changeFormat();
  modal.showModal();
  const request = settingsRequest = new AbortController();
  const fields = form.querySelector("fieldset");
  fields.disabled = $("#test").disabled = true;
  feedback.textContent = "Carregando configuração local…";
  const timeout = setTimeout(() => request.abort(), 6000);
  try {
    const response = await fetch("/api/dvr/configuracao", {
      method:"POST", headers:{"X-Painel":"1","Content-Type":"application/json"},
      body:"{}", signal:request.signal
    });
    if (!response.ok) throw Error();
    const saved = await response.json();
    if (settingsRequest !== request || !modal.open) return;
    connection.value = saved.connection || "local";
    addresses = {local:"", ddns:""};
    addresses[connection.value] = saved.ip;
    showAddress();
    for (const key of ["port", "dvrip"]) form.elements[key].value = saved[key];
    invalidate();
  } catch {
    if (settingsRequest !== request || !modal.open) return;
    feedback.className = "error";
    feedback.textContent = "Não foi possível consultar a configuração. Confira o servidor e reabra esta janela.";
    return;
  } finally {
    clearTimeout(timeout);
  }
  fields.disabled = $("#test").disabled = false;
  form.elements[form.elements.ip.value ? "user" : "ip"].focus();
}
$("#settings").onclick = openSettings;
function followLink() {
  if (location.hash === "#configurar") {
    history.replaceState(null, "", location.pathname);
    openSettings();
  }
}
window.addEventListener("hashchange", followLink);
followLink();
$("#format").onchange = changeFormat;
$("fieldset").oninput = invalidate;
$("#verified").onchange = () => {
  $("#save").disabled = !ticket || !$("#verified").checked;
};
$("#reveal").onclick = () => {
  password.type = password.type === "password" ? "text" : "password";
  $("#reveal").textContent = password.type === "password" ? "Mostrar" : "Ocultar";
};
$("#cancel").onclick = () => modal.close();
modal.oncancel = event => { if (sending) event.preventDefault(); };
modal.onclose = () => {
  settingsRequest?.abort();
  settingsRequest = null;
  form.reset();
  password.type = "password";
  $("#reveal").textContent = "Mostrar";
  invalidate();
};

async function configure(action, data) {
  sending = true;
  for (const el of form.querySelectorAll("fieldset,button,#verified")) el.disabled = true;
  feedback.className = "";
  feedback.textContent = action === "testar" ? "Buscando imagem… Aguarde até 15 segundos." : "Salvando…";
  try {
    const response = await fetch("/api/dvr/" + action, {
      method:"POST", headers:{"X-Painel":"1","Content-Type":"application/json"},
      body:JSON.stringify(data), signal:AbortSignal.timeout(22000)
    });
    const result = await response.json();
    if (!response.ok) {
      feedback.className = "error";
      feedback.textContent = result.detail;
      return;
    }
    if (action === "testar") {
      ticket = result.teste;
      $("#result img").src = "data:image/jpeg;base64," + result.imagem;
      $("#result").hidden = false;
      feedback.textContent = "Imagem recebida. Confirme o canal em até 3 minutos.";
      $("#verified").scrollIntoView({block:"nearest"});
      $(".actions").scrollIntoView({block:"nearest"});
    } else {
      modal.close();
      for (const camera of cameras) camera.reset();
      layout(0);
    }
  } catch {
    feedback.className = "error";
    feedback.textContent = "Servidor indisponível. Verifique se o painel foi reiniciado.";
  } finally {
    sending = false;
    for (const el of form.querySelectorAll("fieldset,button,#verified")) el.disabled = false;
    $("#save").disabled = !ticket || !$("#verified").checked;
  }
}

form.onsubmit = event => {
  event.preventDefault();
  if (sending) return;
  invalidate();
  const data = Object.fromEntries(new FormData(form));
  if (data.connection === "ddns" && (!data.ip.includes(".") || /[^a-z0-9.-]/i.test(data.ip.trim()))) {
    feedback.className = "error";
    feedback.textContent = "Digite apenas o domínio DDNS, por exemplo dvr.exemplo.com.";
    address.focus();
    return;
  }
  if ($("#format").value === "xm") data.path = "xm";
  configure("testar", data);
};
$("#save").onclick = () => {
  if (ticket && $("#verified").checked && !sending) configure("salvar", {teste:ticket});
};
