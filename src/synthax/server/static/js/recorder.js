// Screenshots (PNG) and WebM recordings of the demo canvas. Browser objects are passed
// in (`win`, `doc`, the canvas), so everything here runs against fakes in tests.

export const WEBM_TYPES = ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm"];
export const FPS = 30;
export const UNSUPPORTED = "Recording is not supported in this browser: it needs MediaRecorder with WebM video (recent Chrome, Edge or Firefox). Screenshots still work.";

// { ok, mime, message }: whether this browser can record the canvas as WebM.
export function recordingSupport(win, canvas) {
  const MR = win && win.MediaRecorder;
  if (typeof MR !== "function" || !canvas || typeof canvas.captureStream !== "function") return { ok: false, mime: null, message: UNSUPPORTED };
  const mime = WEBM_TYPES.find((t) => typeof MR.isTypeSupported !== "function" || MR.isTypeSupported(t));
  return mime ? { ok: true, mime, message: "" } : { ok: false, mime: null, message: UNSUPPORTED };
}

export function fileName(prefix, date, ext) {
  const p = (n) => String(n).padStart(2, "0");
  return `${prefix}-${date.getFullYear()}${p(date.getMonth() + 1)}${p(date.getDate())}-${p(date.getHours())}${p(date.getMinutes())}${p(date.getSeconds())}.${ext}`;
}

export function downloadBlob(doc, win, blob, name) {
  const url = win.URL.createObjectURL(blob);
  const a = doc.createElement("a");
  a.href = url;
  a.download = name;
  doc.body.appendChild(a);
  a.click();
  a.remove();
  win.setTimeout(() => win.URL.revokeObjectURL(url), 1000);
}

export function screenshot(canvas, doc, win, name) {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (!blob) return reject(new Error("the canvas could not be saved as PNG"));
      downloadBlob(doc, win, blob, name);
      resolve(blob);
    }, "image/png");
  });
}

// A recorder of the canvas; `onDone(blob)` gets the WebM when it stops. Throws with
// UNSUPPORTED when the browser cannot record.
export function makeRecorder(canvas, win, onDone) {
  const support = recordingSupport(win, canvas);
  if (!support.ok) throw new Error(support.message);
  let media = null, chunks = [];
  return {
    get recording() { return media !== null; },
    start() {
      if (media) return;
      chunks = [];
      media = new win.MediaRecorder(canvas.captureStream(FPS), { mimeType: support.mime });
      media.ondataavailable = (ev) => { if (ev.data && ev.data.size) chunks.push(ev.data); };
      media.onstop = () => onDone(new win.Blob(chunks, { type: "video/webm" }));
      media.start(1000);
    },
    stop() {
      if (!media) return;
      const m = media;
      media = null;
      m.stop();
    },
  };
}
