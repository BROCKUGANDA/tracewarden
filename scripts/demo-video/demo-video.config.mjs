/**
 * TRACEWARDEN submission demo.
 *
 * Pipeline:
 *   tts      narration.md -> mp3 + sentence-level VTT + audio/durations.json
 *   record   one browser instance per scene, 1920x1080
 *   compose  audio is the timeline; video is padded/trimmed to it
 *   frames   extract stills for acceptance
 */
export default {
  name: 'TRACEWARDEN demo',
  narration: 'narration.md',
  finalVideo: 'tracewarden-demo.mp4',
  viewport: { width: 1920, height: 1080 },
  fps: 30,

  tts: {
    // English narration; a natural conversational voice, slightly slowed.
    voice: 'en-US-AndrewNeural',
    rate: '-2%',
    proxy: process.env.DV_TTS_PROXY ? process.env.DV_TTS_PROXY.split(',') : [],
    concurrency: 1,
    defaultFixes: true,
  },

  compose: { crf: 18, preset: 'medium', audioBitrate: '192k', sampleRate: 44100, padSeconds: 5 },

  scenes: [
    { id: 'm00', title: 'Title', overlay: 'overlay/m00.html' },
    { id: 'm01', title: 'The problem', overlay: 'overlay/m01.html' },
    { id: 'm02', title: 'The trace', overlay: 'overlay/m02.html' },
    { id: 'm03', title: 'Competing miners', overlay: 'overlay/m03.html' },
    { id: 'm04', title: 'Evidence verification', overlay: 'overlay/m04.html' },
    { id: 'm05', title: 'Weights', overlay: 'overlay/m05.html' },
    { id: 'm06', title: 'The product', overlay: 'overlay/m06.html' },
    { id: 'm07', title: 'Close', overlay: 'overlay/m07.html' },
  ],
};
