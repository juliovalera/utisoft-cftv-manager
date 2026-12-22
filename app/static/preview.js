// O MP4 fragmentado começa com o perfil H.264 do canal, na caixa avcC.
function archiveCodec(bytes) {
  for (let i = 0; i + 7 < bytes.length; i++) {
    if (bytes[i] === 97 && bytes[i+1] === 118 && bytes[i+2] === 99 && bytes[i+3] === 67) {
      const profile = Array.from(bytes.slice(i+5, i+8), n => n.toString(16).padStart(2,"0")).join("");
      return 'video/mp4; codecs="avc1.' + profile + '"';
    }
  }
  return null;
}

function mediaEvent(target, event, signal) {
  return new Promise((resolve, reject) => {
    const cleanup = () => {
      target.removeEventListener(event, done);
      target.removeEventListener("error", fail);
      signal.removeEventListener("abort", fail);
      clearTimeout(timeout);
    };
    const done = () => { cleanup(); resolve(); };
    const fail = () => { cleanup(); reject(Error("Prévia indisponível")); };
    const timeout = setTimeout(fail, 5000);
    target.addEventListener(event, done);
    target.addEventListener("error", fail);
    signal.addEventListener("abort", fail);
    if (signal.aborted) fail();
  });
}

class ArchivePreview {
  constructor(video) {
    this.video = video;
    this.controller = new AbortController();
    this.offset = 0;
    this.parts = [];
    this.prefix = new Uint8Array();
    this.fallback = !window.MediaSource;
  }

  async append(data) {
    this.parts.push(new Blob([data]));
    this.offset += data.byteLength;
    if (this.fallback) return;
    const signal = this.controller.signal;
    try {
      if (!this.buffer) {
        const init = new Uint8Array(this.prefix.length + data.byteLength);
        init.set(this.prefix);
        init.set(new Uint8Array(data), this.prefix.length);
        const codec = archiveCodec(init);
        if (!codec && init.length < 65536) { this.prefix = init; return; }
        if (!codec || !MediaSource.isTypeSupported(codec)) throw Error();
        this.media = new MediaSource();
        this.url = URL.createObjectURL(this.media);
        this.video.src = this.url;
        this.video.hidden = false;
        await mediaEvent(this.media, "sourceopen", signal);
        this.buffer = this.media.addSourceBuffer(codec);
        data = init;
      }
      // O navegador pode descartar quadros antigos sob pressão de memória.
      this.buffer.appendBuffer(data);
      await mediaEvent(this.buffer, "updateend", signal);
      if (!this.started && this.buffer.buffered.length) {
        this.started = true;
        this.video.play().catch(() => {});
      }
    } catch {
      this.fallback = true;
    }
  }

  finish() {
    if (!this.fallback && this.started && this.media.readyState === "open") {
      try { this.media.endOfStream(); } catch { this.fallback = true; }
    }
    return new Blob(this.parts, {type:"video/mp4"});
  }

  dispose() {
    this.controller.abort();
    if (this.url) URL.revokeObjectURL(this.url);
    this.parts = [];
  }
}
