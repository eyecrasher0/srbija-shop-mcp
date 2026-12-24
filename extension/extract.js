// Reads products from any shop page: finds prices, then the product link nearest to each price.
const PRICE = /(\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{2})?\s*(?:RSD|din\b|дин)/i;
const BARE_PRICE = /^\s*(\d{1,3}(?:\.\d{3})+)(?:,\d{2})?\s*$/;
const NOT_PRICE = /\brat[aeiu]\b|ušted|mesečn|popust|poštarin|dostav/i;
const NOT_TITLE = /korp|uporedi|poređenj|želja|detaljnije|^(u|od) \d+ prodavnic|^u [A-Z]/i;
const NOT_PRODUCT = /redirect|deeplink|\/(korpa|cart|login)\b/i;
const clean = (text) => (text ?? "").replace(/\s+/g, " ").trim();

function priceOf(element) {
  const text = element.textContent;
  if (text.length > 60 || NOT_PRICE.test(text)) return null;
  const match = PRICE.exec(text) ??
    (/price|cena/i.test(element.getAttribute("class") ?? "") ? BARE_PRICE.exec(text) : null);
  return match ? Number(match[1].replaceAll(".", "")) : null;
}

function isStruck(element) {
  for (let node = element, i = 0; node && i < 4; node = node.parentElement, i++) {
    if (["S", "DEL"].includes(node.tagName) || getComputedStyle(node).textDecorationLine.includes("line-through")) return true;
  }
  return false;
}

// The one product a card links to; "many" when the element already holds several products.
function productLink(card) {
  const links = new Map();
  for (const link of card.querySelectorAll("a[href]")) {
    const url = new URL(link.href, location.href);
    if (url.host !== location.host || url.pathname.length < 4 || NOT_PRODUCT.test(url.pathname)) continue;
    const heading = link.querySelector("h1,h2,h3,h4") ?? link.closest("h1,h2,h3,h4");
    const texts = [heading?.textContent, link.title, link.querySelector("img[alt]")?.alt, link.textContent]
      .map(clean).filter((t) => t.length >= 6 && !PRICE.test(t) && !NOT_TITLE.test(t));
    if (!texts.length) continue;
    const key = url.origin + url.pathname;
    const old = links.get(key);
    if (!old || (heading && !old.heading)) links.set(key, { url: key, title: texts[0], heading });
  }
  if (!links.size) return null;
  const headed = [...links.values()].filter((l) => l.heading);
  if (headed.length > 1) return "many";
  if (headed.length === 1) return headed[0];
  return links.size > 3 ? "many" : [...links.values()].sort((a, b) => b.title.length - a.title.length)[0];
}

// Address of a photo that the page has not loaded yet.
function lazy(img) {
  const value = img.dataset.src ?? img.dataset.original ?? img.dataset.lazy ?? img.dataset.lazySrc;
  try { return value ? new URL(value, location.href).href : null; } catch { return null; }
}

function imageOf(card) {
  const images = [...card.querySelectorAll("img")]
    .map((img) => ({ url: lazy(img) ?? (img.currentSrc || img.src), size: img.offsetWidth * img.offsetHeight }))
    .filter((i) => i.url.startsWith("https://") && !/\.svg(\?|$)|icon|logo/i.test(i.url));
  return images.sort((a, b) => b.size - a.size)[0]?.url ?? null;
}

// The photo is often outside the block with the price, so look wider while it is still the same product.
function photoNear(card, url) {
  for (let node = card, i = 0; node && node !== document.body && i < 8; node = node.parentElement, i++) {
    const link = productLink(node);
    if (link && link.url !== url) return null;
    const image = imageOf(node);
    if (image) return image;
  }
  return null;
}

function extractItems() {
  const found = new Map();
  for (const element of document.body.querySelectorAll("*")) {
    if (["SCRIPT", "STYLE", "OPTION"].includes(element.tagName)) continue;
    const price = priceOf(element);
    if (!price || [...element.children].some((child) => priceOf(child))) continue;
    if (element.closest("header,footer,nav,aside,[hidden]") || isStruck(element)) continue;
    let card = element, link = null;
    for (let i = 0; i < 12 && card && card !== document.body; i++, card = card.parentElement) {
      link = (card.matches("a[href]") && card.parentElement && productLink(card.parentElement)) || productLink(card);
      if (link) break;
    }
    if (!link || link === "many") continue;
    // The real price is the most prominent one: delivery, savings and instalments are printed smaller.
    const size = parseFloat(getComputedStyle(element).fontSize) || 0;
    const old = found.get(link.url);
    if (old && (size < old.size || (size === old.size && price >= old.price))) continue;
    found.set(link.url, { title: link.title.slice(0, 300), url: link.url, price, size, image: photoNear(card, link.url) ?? old?.image ?? null });
  }
  return [...found.values()].slice(0, 100).map(({ size, ...item }) => item);
}

// The shop itself says that the search gave nothing.
const saysNothingFound = () =>
  /(nema|0|nula) (pronađenih |traženih )?(rezultata|proizvoda|artikala)\b|(nije|nisu|nismo) (pronađen|našli|pronašli)|nema proizvoda/i
    .test(clean((document.querySelector("main") ?? document.body).innerText).slice(0, 20000));

// Link or button that leads to the given page of results.
function nextPage(number) {
  const usable = (e) => !e.disabled && e.getAttribute("aria-disabled") !== "true" && !/\bdisabled\b/.test(e.className) && e.offsetWidth > 0
    && !e.closest('dialog, [role="dialog"], [class*="cookie" i], [class*="consent" i], [class*="cky-" i]');
  const controls = [...document.querySelectorAll('a[href], button, [role="button"]')].filter(usable);
  const label = (e) => clean([e.getAttribute("aria-label"), e.title, e.textContent].filter(Boolean).join(" "));
  const inPager = (e) => !!e.closest('[class*="pagin" i], [class*="pager" i], [aria-label*="pagin" i], [aria-label*="stran" i], nav ul');
  return controls.find((e) => e.rel === "next")
    ?? controls.find((e) => inPager(e) && clean(e.textContent) === String(number))
    ?? controls.find((e) => inPager(e) && /sledeć|naredn|next|^[›»>]$/i.test(label(e)))
    ?? controls.find((e) => /^((prikaži|učitaj) još|(prikaži|učitaj|vidi) (još|više) (proizvoda|artikala|rezultata)|učitaj više)$/i.test(clean(e.textContent)))
    ?? null;
}

function structured(match) {
  for (const script of document.querySelectorAll('script[type="application/ld+json"]')) {
    let data;
    try { data = JSON.parse(script.textContent); } catch { continue; }
    for (const node of [data, data?.["@graph"]].flat()) if (node && match(node)) return node;
  }
  return null;
}
const extractProduct = () => structured((n) => [n["@type"]].flat().includes("Product"));
