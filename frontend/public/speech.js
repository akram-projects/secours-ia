// Détection locale de fin de parole par niveau sonore. Les échantillons
// ne quittent jamais l'analyseur et ne sont pas sauvegardés.
export function speechGate() {
  let loudFrames = 0;
  let lastSpeech = null;
  return (level, elapsed) => {
    loudFrames = level >= 0.018 ? loudFrames + 1 : 0;
    if (loudFrames >= 2) lastSpeech = elapsed;
    if (lastSpeech === null) return elapsed >= 6000 ? 'silent' : null;
    return elapsed - lastSpeech >= 1100 ? 'done' : null;
  };
}

export function watchSpeech(stream, finish) {
  const Context = window.AudioContext || window.webkitAudioContext;
  if (!Context) return;
  let context, source, timer;
  function dispose() {
    clearInterval(timer);
    source?.disconnect();
    source = null;
    if (context && context.state !== 'closed') context.close().catch(() => {});
    context = null;
  }
  try {
    context = new Context();
    const analyser = context.createAnalyser();
    analyser.fftSize = 2048;
    source = context.createMediaStreamSource(stream);
    source.connect(analyser);
    const samples = new Float32Array(analyser.fftSize);
    const gate = speechGate();
    const start = performance.now();
    if (context.state === 'suspended') context.resume().catch(dispose);
    timer = setInterval(() => {
      if (context?.state !== 'running') return;
      analyser.getFloatTimeDomainData(samples);
      let sum = 0;
      for (const sample of samples) sum += sample * sample;
      const result = gate(Math.sqrt(sum / samples.length), performance.now() - start);
      if (result) finish(result);
    }, 80);
    return dispose;
  } catch {
    // La capture et l'arrêt manuel restent disponibles sans Web Audio.
    dispose();
  }
}
