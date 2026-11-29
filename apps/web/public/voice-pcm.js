/* global AudioWorkletProcessor, registerProcessor */
class VoicePcm extends AudioWorkletProcessor {
  constructor() {
    super();
    this.frame = new DataView(new ArrayBuffer(1024));
    this.samples = 0;
  }

  process(inputs) {
    for (const value of inputs[0]?.[0] ?? []) {
      const sample = Math.min(1, Math.max(-1, value));
      this.frame.setInt16(this.samples * 2, sample < 0 ? sample * 32768 : sample * 32767, true);
      this.samples += 1;
      if (this.samples === 512) {
        this.port.postMessage(this.frame.buffer, [this.frame.buffer]);
        this.frame = new DataView(new ArrayBuffer(1024));
        this.samples = 0;
      }
    }
    return true;
  }
}

registerProcessor("voice-pcm", VoicePcm);
