// Recebe a inicialização MP4 seguida de um fragmento por quadro H.264.
class RealtimePlayer {
  constructor(video, number, fallback) {
    this.video = video;
    this.fail = () => { if (!this.closed) fallback(); };
    this.pending = [];
    this.media = new MediaSource();
    this.url = URL.createObjectURL(this.media);
    this.media.onsourceopen = () => {
      if (this.closed || this.socket) return;
      const socket = this.socket = new WebSocket("ws://" + location.host + "/ao-vivo/" + number);
      socket.binaryType = "arraybuffer";
      socket.onclose = socket.onerror = this.fail;
      socket.onmessage = event => this.receive(event.data);
    };
    video.src = this.url;
    this.timeout = setTimeout(this.fail, 7000);
  }

  receive(data) {
    if (this.closed) return;
    try {
      if (!this.buffer) {
        const codec = archiveCodec(new Uint8Array(data));
        if (!codec || !MediaSource.isTypeSupported(codec)) return this.fail();
        this.buffer = this.media.addSourceBuffer(codec);
        this.buffer.onerror = this.fail;
        this.buffer.onupdateend = () => this.pump();
      }
      if (this.pending.length >= 24) return this.fail();
      this.pending.push(data);
      this.pump();
    } catch { this.fail(); }
  }

  pump() {
    if (this.closed || this.buffer.updating) return;
    try {
      const ranges = this.buffer.buffered;
      const video = this.video;
      if (ranges.length) {
        const last = ranges.length - 1;
        const end = ranges.end(last);
        const lag = end - video.currentTime;
        if (!this.started && end - ranges.start(last) >= 0.25) {
          this.started = true;
          clearTimeout(this.timeout);
          video.currentTime = Math.max(ranges.start(last), end - 0.25);
          video.play().catch(() => {});
        } else if (this.started && !video.seeking) {
          if (lag > 0.85 || video.currentTime < ranges.start(last) - 0.1) {
            video.currentTime = Math.max(ranges.start(last), end - 0.25);
          }
          const rate = lag > 0.5 ? 1.06 : 1;
          if (video.playbackRate !== rate) video.playbackRate = rate;
        }
        if (video.currentTime - ranges.start(0) > 12) {
          this.buffer.remove(0, video.currentTime - 5);
          return;
        }
      }
      if (this.pending.length) this.buffer.appendBuffer(this.pending.shift());
    } catch { this.fail(); }
  }

  destroy() {
    this.closed = true;
    clearTimeout(this.timeout);
    this.socket?.close();
    this.media.onsourceopen = null;
    if (this.buffer) this.buffer.onupdateend = this.buffer.onerror = null;
    this.pending.length = 0;
    this.video.playbackRate = 1;
    URL.revokeObjectURL(this.url);
  }
}
