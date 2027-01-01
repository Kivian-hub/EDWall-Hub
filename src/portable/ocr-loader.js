// The offline engine is large. Share one in-flight load and allow a retry after failure.
(() => {
  const source = new URL("offline-ocr.js",document.currentScript.src);
  let pending;
  function load() {
    return new Promise((resolve,reject)=>{
      const script = document.createElement("script");
      script.src = source.href;
      script.onload = () => {
        script.remove();
        const engine = globalThis.EDWallOCR;
        if (typeof engine==="function" && engine!==recognize) resolve(engine);
        else reject(new Error("OCR unavailable"));
      };
      script.onerror = () => { script.remove(); reject(new Error("OCR unavailable")); };
      document.head.append(script);
    });
  }
  async function recognize(...args) {
    pending ??= load().catch(error=>{pending=undefined;throw error;});
    const engine = await pending;
    return engine(...args);
  }
  globalThis.EDWallOCR = recognize;
})();
