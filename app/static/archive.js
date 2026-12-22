(() => {
  const get = id => document.getElementById(id);
  const dialog = get("archive"), form = get("searchFiles"), video = get("recorded");
  const link = get("export"), notice = get("notice");
  const count = 10;
  let preview = null;
  const screen = get("screen"), full = get("fullscreen");
  full.onclick = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else if (screen.requestFullscreen) await screen.requestFullscreen();
      else video.webkitEnterFullscreen();
    } catch { message("Use o controle de tela cheia do vídeo.", true); }
  };
  document.addEventListener("fullscreenchange", () => {
    full.textContent = document.fullscreenElement ? "Sair da tela cheia" : "Tela cheia";
  });
  let page = 0, rows = [], pending = false, job = null, url = null, revision = 0;
  const now = new Date();
  get("day").value = new Date(now - now.getTimezoneOffset()*60000).toISOString().slice(0,10);
  get("history").onclick = () => dialog.showModal();
  get("closeArchive").onclick = () => dialog.close();

  async function api(action, data) {
    const response = await fetch("/api/gravacoes/" + action, {
      method:"POST", headers:{"Content-Type":"application/json","X-Painel":"1"},
      body:JSON.stringify(data), signal:AbortSignal.timeout(90000)
    });
    if (!response.ok) throw Error((await response.json()).detail);
    if (action === "trecho") return response.arrayBuffer();
    return action === "video" ? response.blob() : response.json();
  }

  function message(text, error = false) {
    notice.textContent = text;
    notice.className = error ? "error" : "";
  }

  // Cada busca fornece identificadores próprios. A seleção independe da página.
  const selected = new Set();
  const results = new Map();
  const currentPage = () => rows.slice(page * count, (page + 1) * count);
  let queue = null;

  function controls() {
    const locked = pending || !!queue;
    for (const field of form.elements) field.disabled = locked;
    const visible = currentPage();
    const checked = visible.filter(row => selected.has(row.id)).length;
    get("batch").hidden = !rows.length;
    get("selectPage").checked = checked > 0 && checked === visible.length;
    get("selectPage").indeterminate = checked > 0 && checked < visible.length;
    get("selectPage").disabled = locked;
    get("clearSelection").disabled = locked || !selected.size;
    get("downloadSelected").disabled = locked || !selected.size;
    get("selectedCount").textContent = selected.size === 1 ? "1 selecionado" : selected.size + " selecionados";
    get("downloadHint").hidden = selected.size < 2 && !queue;
    for (const box of dialog.querySelectorAll(".record input")) {
      box.disabled = locked;
      box.checked = selected.has(box.value);
    }
    for (const button of dialog.querySelectorAll(".record button")) {
      button.disabled = pending || (!!queue && queue.mode !== "paused");
    }
    if (!queue) return;
    const {items, index, errors, mode} = queue;
    const state = mode === "paused" ? "Pausada" : mode === "pausing" ? "Pausa solicitada" : "Em andamento";
    get("queueStatus").textContent = state + " · " + index + " de " + items.length +
      " processados · " + errors + " com erro";
    get("queueProgress").max = items.length;
    get("queueProgress").value = index;
    get("pauseQueue").textContent = mode === "paused" ? "Retomar fila" :
      mode === "pausing" ? "Desfazer pausa" : "Pausar após este arquivo";
    get("pauseQueue").disabled = mode === "paused" ? pending : index + 1 >= items.length;
  }

  function markPage(on) {
    for (const row of currentPage()) {
      if (on) selected.add(row.id);
      else selected.delete(row.id);
    }
    controls();
  }
  get("selectPage").onchange = event => markPage(event.target.checked);
  get("clearSelection").onclick = () => { selected.clear(); controls(); };

  function finishQueue(stopped) {
    const {index, items, errors} = queue;
    queue = null;
    get("queueStatus").textContent = (stopped ? "Fila cancelada" : "Fila finalizada") +
      " · " + (index - errors) + " enviados ao navegador · " + errors + " com erro" +
      (stopped ? " · " + (items.length - index) + " restantes" : "");
    get("queueProgress").value = index;
    get("queue").querySelector(".queueActions").hidden = true;
    render();
  }

  function stopQueue() {
    if (!queue) return;
    const running = queue.mode !== "paused";
    finishQueue(true);
    if (running) cancel();
  }
  get("stopQueue").onclick = stopQueue;

  async function runQueue(batch) {
    while (queue === batch && batch.index < batch.items.length) {
      const row = batch.items[batch.index];
      render();
      const error = await recover(row, false, true);
      if (queue !== batch) return;
      results.set(row.id, error || "");
      if (error) batch.errors++;
      else selected.delete(row.id);
      batch.index++;
      if (batch.index < batch.items.length && batch.mode === "pausing") {
        batch.mode = "paused";
        message("Fila pausada. Você pode assistir a outra gravação antes de retomar.");
        render();
        return;
      }
    }
    if (queue === batch) finishQueue(false);
  }

  get("downloadSelected").onclick = () => {
    if (pending || queue || !selected.size) return;
    const items = rows.filter(row => selected.has(row.id));
    results.clear();
    queue = {items, index:0, errors:0, mode:"running"};
    get("queue").hidden = false;
    get("queue").querySelector(".queueActions").hidden = false;
    runQueue(queue);
  };
  get("pauseQueue").onclick = () => {
    if (!queue) return;
    if (queue.mode === "paused") {
      if (pending) return;
      queue.mode = "running";
      runQueue(queue);
    } else {
      queue.mode = queue.mode === "running" ? "pausing" : "running";
      controls();
    }
  };

  function resetSearch() {
    selected.clear();
    results.clear();
    get("queue").hidden = true;
    rows = [];
    page = 0;
    render();
    release();
  }

  function busy(value) {
    pending = value;
    controls();
  }

  function release() {
    preview?.dispose();
    preview = null;
    screen.hidden = full.hidden = get("transfer").hidden = true;
    video.pause();
    video.hidden = link.hidden = true;
    video.removeAttribute("src");
    video.load();
    link.removeAttribute("href");
    if (url) URL.revokeObjectURL(url);
    url = null;
  }

  function cancel() {
    revision++;
    if (job) api("cancelar", {id:job}).catch(() => {});
    job = null;
    get("abort").hidden = true;
    release();
    busy(false);
    message("Escolha uma gravação ou faça uma nova busca.");
  }
  dialog.onclose = () => {
    if (queue) finishQueue(true);
    cancel();
  };
  get("abort").onclick = cancel;
  video.onerror = () => {
    if (url) message("O navegador não conseguiu reproduzir este MP4.", true);
  };

  const mib = bytes => (bytes/1048576).toLocaleString("pt-BR", {minimumFractionDigits:2, maximumFractionDigits:2});
  function progress(status) {
    const bar = get("progress");
    const complete = status.estado === "pronto";
    const percent = complete ? 100 : status.total ? Math.min(99, Math.floor(status.bytes*100/status.total)) : null;
    if (percent === null) bar.removeAttribute("value");
    else bar.value = percent;
    const fraction = status.total ? " de " + mib(status.total) : "";
    get("rate").textContent = (percent === null ? "" : percent + "% · ") +
      mib(status.bytes) + fraction + " MiB · " + mib(status.velocidade) + " MiB/s";
  }

  function showComplete() {
    const position = video.currentTime || 0;
    const resume = !preview?.started || !video.paused;
    preview?.dispose();
    preview = null;
    video.src = url;
    video.hidden = screen.hidden = full.hidden = false;
    if (position) video.currentTime = position;
    if (resume) video.play().catch(() => {});
  }

  async function recover(row, watch, queued = false) {
    if (pending) return;
    const version = ++revision;
    release();
    busy(true);
    get("abort").hidden = queued;
    get("transfer").hidden = false;
    progress({bytes:0, velocidade:0});
    dialog.scrollTop = 0;
    const label = cameraName(row.camera) + " · " + row.inicio + " até " + row.fim.slice(11);
    message(label + " · Aguardando o DVR…");
    if (watch) preview = new ArchivePreview(video);
    try {
      const {id} = await api("recuperar", {id:row.id});
      if (version !== revision) return void api("cancelar", {id}).catch(() => {});
      job = id;
      while (version === revision) {
        const status = await api("status", {id});
        if (version !== revision) return;
        if (status.estado === "erro") throw Error(status.mensagem);
        progress(status);
        if (preview && !preview.fallback) {
          while (preview.offset < status.disponivel) {
            const data = await api("trecho", {id, offset:preview.offset});
            if (version !== revision) return;
            screen.hidden = false;
            await preview.append(data);
            if (version !== revision) return;
            full.hidden = !preview.started;
            if (preview.fallback) break;
          }
        }
        if (status.estado === "pronto") break;
        if (status.bytes) message(label + (preview?.fallback ? " · Aguarde o MP4 completo." :
          preview?.started ? " · Reproduzindo durante a transferência" : " · Recebendo…"));
        await new Promise(resolve => setTimeout(resolve, preview && !preview.started ? 300 : 750));
      }
      if (version !== revision) return;
      const blob = preview && !preview.fallback ? preview.finish() : await api("video", {id});
      if (version !== revision) return;
      url = URL.createObjectURL(blob);
      link.href = url;
      link.download = cameraName(row.camera) + "_" + row.inicio.replace(/:/g,"-").replace(" ","_") + ".mp4";
      link.hidden = queued;
      message(label + " · MP4 pronto, sem áudio");
      if (!watch) {
        link.click();
        if (queued) {
          // Dê tempo para o navegador iniciar o download antes de liberar o arquivo.
          const sent = url;
          url = null;
          link.removeAttribute("href");
          setTimeout(() => URL.revokeObjectURL(sent), 5000);
          message(label + " · MP4 enviado ao navegador");
        }
      }
      else if (preview.fallback || !preview.started || video.error || !video.buffered.length || video.buffered.start(0) > 0.2) showComplete();
    } catch (error) {
      if (version === revision) {
        release();
        const reason = error.message || "Falha na recuperação.";
        message(reason, true);
        return reason;
      }
    } finally {
      if (version === revision) {
        if (job) await api("cancelar", {id:job}).catch(() => {});
      }
      if (version === revision) {
        job = null;
        get("abort").hidden = true;
        busy(false);
      }
    }
  }

  function render() {
    get("matches").replaceChildren();
    for (const row of currentPage()) {
      const line = document.createElement("div");
      line.className = "record";
      const type = document.createElement("span");
      type.textContent = row.tipo;
      const actions = document.createElement("div");
      for (const watch of [true, false]) {
        const button = document.createElement("button");
        button.textContent = watch ? "Assistir" : "Baixar";
        button.disabled = pending;
        button.onclick = () => recover(row, watch);
        actions.append(button);
      }
      const end = row.fim.slice(0,10) === row.inicio.slice(0,10) ? row.fim.slice(11) : row.fim;
      const label = document.createElement("label");
      const box = document.createElement("input");
      box.type = "checkbox";
      box.value = row.id;
      box.onchange = () => {
        if (box.checked) selected.add(row.id);
        else selected.delete(row.id);
        controls();
      };
      label.append(box, cameraName(row.camera) + " · " + row.inicio + " — " + end);
      if (results.has(row.id)) {
        const error = results.get(row.id);
        type.textContent = error ? "Erro · " + error : "Enviado ao navegador";
        type.className = error ? "failed" : "sent";
      } else if (queue?.items[queue.index] === row && queue.mode !== "paused") {
        type.textContent = "Transferindo…";
      } else if (queue && selected.has(row.id)) type.textContent = "Na fila";
      line.append(label, type, actions);
      get("matches").append(line);
    }
    controls();
    get("pagination").hidden = rows.length <= count;
    get("position").textContent = (page+1) + " / " + Math.ceil(rows.length/count);
    get("back").disabled = !page;
    get("forward").disabled = (page+1)*count >= rows.length;
  }
  get("back").onclick = () => { page--; render(); };
  get("forward").onclick = () => { page++; render(); };
  form.oninput = () => { resetSearch(); message("Clique em Buscar."); };
  form.onsubmit = async event => {
    event.preventDefault();
    if (pending || queue) return;
    const version = ++revision;
    resetSearch();
    busy(true);
    message("Consultando o índice de gravações…");
    const day = get("day").value + " ";
    try {
      const result = await api("buscar", {
        camera:get("channel").value, inicio:day + get("from").value + ":00",
        fim:day + get("until").value + ":59"
      });
      if (version !== revision) return;
      rows = result;
      message(rows.length ? "Arquivos encontrados: " + rows.length : "Nenhuma gravação nesse período.");
      render();
    } catch (error) {
      if (version === revision) message(error.message || "Falha na busca.", true);
    } finally {
      if (version === revision) busy(false);
    }
  };
})();
