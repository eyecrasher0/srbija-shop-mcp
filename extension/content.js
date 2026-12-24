// Runs only in tabs opened by srbija-shop-mcp. A captcha is always left to the person.
(async () => {
  const api = globalThis.browser ?? chrome;
  const send = (message) => api.runtime.sendMessage(message);
  const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

  const start = /^#srbija-shop=(\d{2,5})\.([\w-]{20,})$/.exec(location.hash);
  if (start) history.replaceState(history.state, "", location.pathname + location.search);
  const job = await send(start ? { type: "start", port: Number(start[1]), token: start[2] } : { type: "get" });
  if (!job) return;
  while (document.readyState === "loading") await sleep(100);

  const isCheck = () => !!document.querySelector('#challenge-form, #challenge-error-text, #challenge-running, script[src*="/cdn-cgi/challenge-platform/h/"][src*="orchestrate"]')
    || /^(just a moment|samo trenutak|један тренутак|attention required)/i.test(document.title);

  let banner;
  const say = (text) => {
    if (!banner?.isConnected) {
      banner = document.createElement("div");
      banner.style.cssText = "position:fixed;z-index:2147483647;right:16px;bottom:16px;max-width:320px;padding:12px 16px;" +
        "background:#14213d;color:#fff;font:14px/1.4 sans-serif;border-radius:8px;box-shadow:0 4px 16px #0006";
      document.body.append(banner);
    }
    banner.textContent = `AI asistent: ${text}`;
  };

  function openSearch() {
    const input = [...document.querySelectorAll('input[type="search"], input[name="q"], input[name*="search" i], input[placeholder*="pretra" i], input[placeholder*="traž" i]')]
      .sort((a, b) => (b.offsetWidth > 0) - (a.offsetWidth > 0))[0];
    const site = structured((n) => n["@type"] === "WebSite" && n.potentialAction);
    const target = [site?.potentialAction].flat()[0]?.target;
    const template = [target?.urlTemplate ?? target].flat()[0];
    if (typeof template === "string" && /\{[^}]+\}/.test(template)) {
      const url = new URL(template.replace(/\{[^}]+\}/, encodeURIComponent(job.query)), location.href);
      if (url.host === location.host && url.protocol === location.protocol) { location.assign(url); return true; }
    }
    if (!input) return false;
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(input, job.query);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    if (input.form) input.form.requestSubmit();
    else for (const type of ["keydown", "keypress", "keyup"]) {
      input.dispatchEvent(new KeyboardEvent(type, { key: "Enter", code: "Enter", keyCode: 13, bubbles: true }));
    }
    return true;
  }

  // For fixing recognition: SRBIJA_SHOP_DEBUG saves the page on this computer.
  function pageCopy() {
    const copy = document.body.cloneNode(true);
    copy.querySelectorAll("script:not([type='application/ld+json']), style, svg, iframe, input[type=hidden]").forEach((e) => e.remove());
    return copy.innerHTML.slice(0, 3000000);
  }

  // Shops show offers on every page, so nothing is read until this is surely the search page.
  const words = (job.query ?? "").toLowerCase().split(/\s+/).filter(Boolean);
  function isResults() {
    if (job.read) return true;
    if (location.href === job.from) return false;
    let address = location.pathname + location.search;
    try { address = decodeURIComponent(address.replaceAll("+", " ")); } catch { /* keep as is */ }
    return words.every((word) => address.toLowerCase().includes(word));
  }

  let previous = null, waited = 0;
  while (document.visibilityState !== undefined) {
    if (isCheck()) { say("potvrdite da ste čovek, ostalo ide samo."); await sleep(1000); continue; }
    if (job.mode === "search" && job.stage === "open") {
      job.stage = "results";
      job.from = location.href;
      await send({ type: "save", changes: { stage: "results", from: job.from } });
      say(openSearch() ? `tražim „${job.query}“…` : `ukucajte „${job.query}“ u pretragu sajta.`);
      await sleep(1500);
      continue;
    }
    let data = null;
    if (job.mode === "item") {
      const product = extractProduct();
      if (product || waited >= 15) data = { product };
    } else if (isResults()) {
      const items = extractItems();
      const signature = items.map((i) => i.url).join("\n");
      const settled = items.length && signature === previous && signature !== job.signature;
      previous = signature;
      // An empty page is believed only when the shop says so or after a long wait.
      const nothing = !items.length && waited >= 5 && saysNothingFound();
      if (settled || nothing || waited >= (job.read ? 20 : 60)) {
        const all = new Map([...(job.items ?? []), ...(settled ? items : [])].map((i) => [i.url, i]));
        job.items = [...all.values()];
        job.read = (job.read ?? 0) + (settled ? 1 : 0);
        const next = settled ? nextPage(job.read + 1) : null;
        if (next && job.read < job.pages) {
          job.signature = signature;
          await send({ type: "save", changes: { items: job.items, read: job.read, signature } });
          say(`čitam stranu ${job.read + 1} od najviše ${job.pages}…`);
          await sleep(1500);
          next.click();
          waited = 0;
          await sleep(1500);
          continue;
        }
        data = { items: job.items, read: job.read, more: !!next, nothing };
        if (job.debug) data.html = pageCopy();
      }
    } else if (waited === 8) say(`ukucajte „${job.query}“ u pretragu sajta.`);
    else if (waited >= 60) data = { items: [], lost: true };
    if (data) {
      const ok = await send({ type: "result", data });
      say(ok ? "gotovo, podaci su poslati. Karticu možete zatvoriti." : "asistent više ne čeka odgovor.");
      return;
    }
    if (waited > 170) return;
    // Browsers slow down hidden tabs, so waiting there does not count.
    if (!document.hidden) waited += 1;
    else if (!job.read) say("otvorite ovu karticu da bi se stranica učitala.");
    await sleep(1000);
  }
})();
