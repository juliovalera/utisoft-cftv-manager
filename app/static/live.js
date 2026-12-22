function cameraName(number) {
  return "CAM" + String(number).padStart(2, "0");
}

class Camera {
  constructor(card, number) {
    this.card = card;
    this.number = number;
    this.video = card.querySelector("video");
    this.video.setAttribute("aria-label", "Transmissão da " + cameraName(number));
    this.retryAt = 0;
    this.active = false;
    // O primeiro quadro pode chegar entre duas consultas de estado ao servidor.
    this.video.onplaying = this.video.ontimeupdate = () => this.checkPlayback();
    card.querySelector(".retry").onclick = () => {
      this.retryAt = 0;
      this.fallback = false;
      poll(number);
    };
  }

  checkPlayback() {
    const video = this.video;
    if (!this.active || video.paused || video.seeking || video.readyState < 2) return;
    if (this.lastTime === video.currentTime) return;
    this.lastTime = video.currentTime;
    this.progressAt = performance.now();
    if (this.card.dataset.state !== "online") {
      show(this.card, "online");
      updateSummary();
    }
  }

  resume(options) {
    if (!this.active) return;
    if (options.protect) {
      this.progressAt = performance.now();
      if (this.card.dataset.state === "pausada") show(this.card, "parado");
    }
    const video = this.video;
    if (options.live && video.buffered.length) {
      const last = video.buffered.length - 1;
      const end = video.buffered.end(last);
      const target = this.fast ? end - 0.25 : this.player?.liveSyncPosition ?? end - 1;
      if (Number.isFinite(target) && target > video.currentTime + 0.25) {
        video.currentTime = Math.max(video.buffered.start(last), Math.min(target, end - 0.1));
      }
    }
    if (video.paused && (options.protect || options.live)) video.play().catch(() => {});
  }

  reset() {
    this.active = false;
    this.fast = false;
    this.video.onerror = null;
    this.player?.destroy();
    this.player = null;
    this.video.removeAttribute("src");
    this.video.load();
    this.video.hidden = true;
  }

  fail() {
    if (!this.active) return;
    const fast = this.fast;
    this.reset();
    if (fast) {
      this.fallback = true;
      this.play();
      return;
    }
    this.retryAt = Date.now() + 4000;
    show(this.card, "video");
  }

  play() {
    const url = "/hls/" + this.number + "/live.m3u8";
    this.active = true;
    this.video.muted = true;
    this.video.hidden = false;
    this.lastTime = -1;
    this.progressAt = performance.now();
    show(this.card, "conectando");
    updateSummary();
    this.video.onerror = () => this.fail();
    if (mode.value === "fast" && this.available && !this.fallback && window.MediaSource && window.WebSocket) {
      this.fast = true;
      try {
        this.player = new RealtimePlayer(this.video, this.number, () => this.fail());
      } catch { this.fail(); }
    } else if (window.Hls?.isSupported()) {
      const player = new Hls({
        liveSyncDurationCount: 1.25, liveMaxLatencyDurationCount: 2.5,
        maxLiveSyncPlaybackRate: 1.08, backBufferLength: 3, maxBufferLength: 6,
        maxMaxBufferLength: 10, enableWorker: false
      });
      this.player = player;
      player.on(Hls.Events.ERROR, (_, data) => {
        if (this.player === player && data.fatal) this.fail();
      });
      player.loadSource(url);
      player.attachMedia(this.video);
    } else if (this.video.canPlayType("application/vnd.apple.mpegurl")) {
      this.video.src = url;
    } else this.fail();
  }

  update({estado, versao, rapido}) {
    if (this.version !== versao) this.fallback = false;
    this.available = rapido;
    if (this.active && (estado !== "online" || versao !== this.version)) this.reset();
    this.version = versao;
    if (estado !== "online") {
      show(this.card, estado === "pendente" && this.number !== 1 ? "inativa" : estado);
      return;
    }
    if (!this.active && Date.now() >= this.retryAt) this.play();
    if (!this.active) return show(this.card, "video");
    this.checkPlayback();
    const stoppedFor = performance.now() - this.progressAt;
    if (monitoring.protected && (this.video.paused || stoppedFor > 3000)) {
      show(this.card, "pausada");
      return;
    }
    if (stoppedFor > 12000) return this.fail();
    if (this.lastTime >= 0 && stoppedFor > 3000) show(this.card, "parado");
    if (this.video.paused && this.video.readyState >= 2) this.video.play().catch(() => {});
  }
}
