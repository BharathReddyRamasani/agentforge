(() => {
  "use strict";
  window.__AGENTFORGE_PREVIEW__ = true;
  // The opaque frame cannot read the platform account or storage.
  function storage() {
    const items = new Map();
    return {
      getItem: key => items.get(String(key)) ?? null,
      setItem: (key, value) => items.set(String(key), String(value)),
      removeItem: key => items.delete(String(key)),
      clear: () => items.clear(),
      key: i => Array.from(items.keys())[i] ?? null,
      get length() { return items.size; }
    };
  }
  for (const key of ["localStorage", "sessionStorage"])
    Object.defineProperty(window, key, {value: storage()});
  const initial = "AF_PREVIEW_APP_TOKEN";
  if (initial) localStorage.setItem("app_token", atob(initial));
  const remove = localStorage.removeItem;
  const clear = localStorage.clear;
  function loggedOut() {
    const logout = localStorage.getItem("app_token");
    if (logout) parent.postMessage({logout}, "*");
  }
  localStorage.removeItem = key => { if (key === "app_token") loggedOut(); remove(key); };
  localStorage.clear = () => { loggedOut(); clear(); };
  const pending = new Map();
  let serial = 0;
  window.addEventListener("message", event => {
    if (event.source !== parent) return;
    if (event.data?.offline) {
      for (const {reject, timer} of pending.values()) {
        clearTimeout(timer);
        reject(Error("Preview connection interrupted. Check the result before retrying."));
      }
      pending.clear();
      return;
    }
    if (!pending.has(event.data?.id)) return;
    const {id, status, type, body} = event.data;
    const {resolve, reject, timer} = pending.get(id);
    clearTimeout(timer);
    pending.delete(id);
    try {
      const bytes = Uint8Array.from(atob(body), c => c.charCodeAt(0));
      resolve(new Response([204, 205, 304].includes(status) ? null : bytes,
                           {status, headers: {"content-type": type}}));
    } catch (error) { reject(error); }
  });
  window.fetch = async (url, options) => {
    const request = new Request(url instanceof Request ? url : new URL(url, "https://app.invalid"), options);
    const path = new URL(request.url);
    if (!path.pathname.startsWith("/api/")) throw Error("Only generated application APIs are available");
    const bytes = new Uint8Array(await request.arrayBuffer());
    if (bytes.length > 1500000) throw Error("Preview request too large");
    let body = "";
    for (let i=0; i<bytes.length; i+=8192) body += String.fromCharCode(...bytes.subarray(i,i+8192));
    const id = ++serial;
    return new Promise((resolve,reject) => {
      const timer = setTimeout(() => { pending.delete(id); reject(Error("Preview session unavailable")); }, 30000);
      pending.set(id, {resolve, reject, timer});
      parent.postMessage({id, method: request.method, path: path.pathname + path.search,
                          headers: Object.fromEntries(request.headers), body: btoa(body)}, "*");
    });
  };
})();