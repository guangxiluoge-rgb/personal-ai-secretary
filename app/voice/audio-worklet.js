class PersonalAIInputProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.phase = 0;
    this.step = 16000 / sampleRate;
    this.buffer = new Float32Array(1600);
    this.offset = 0;
  }

  process(inputs, outputs) {
    const input = inputs[0] && inputs[0][0];
    if (input) {
      for (let i = 0; i < input.length; i += 1) {
        this.phase += this.step;
        if (this.phase >= 1) {
          this.phase -= 1;
          this.buffer[this.offset++] = input[i];
          if (this.offset === this.buffer.length) {
            const chunk = this.buffer;
            this.buffer = new Float32Array(1600);
            this.offset = 0;
            this.port.postMessage(chunk.buffer, [chunk.buffer]);
          }
        }
      }
    }
    for (const output of outputs) {
      for (const channel of output) channel.fill(0);
    }
    return true;
  }
}

registerProcessor('personal-ai-input', PersonalAIInputProcessor);
