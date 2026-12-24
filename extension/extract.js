// Reads products from any shop page: finds prices, then the product link nearest to each price.
const PRICE = /(\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{2})?\s*(?:RSD|din\b)/i;
const BARE_PRICE = /^\s*(\d{1,3}(?:\.\d{3})+)(?:,\d{2})?\s*$/;
const NOT_PRICE = /\brat[aeiu]\b|ušted|mesečn|popust|poštarin|dostav/i;
const NOT_TITLE = /korp|uporedi|poređenj|želja|detaljnije/i;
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

function productLink(card) {
  let best = null;
  for (const link of card.querySelectorAll("a[href]")) {
    const url = new URL(link.href, location.href);
    if (url.host !== location.host || url.pathname.length < 4) continue;
    const heading = link.querySelector("h1,h2,h3,h4") ?? link.closest("h1,h2,h3,h4");
    const text = [heading?.textContent, link.title, link.querySelector("img[alt]")?.alt, link.textContent]
      .map(clean).find((t) => t.length >= 6 && !PRICE.test(t) && !NOT_TITLE.test(t));
    if (text && (!best || (heading && !best.heading))) best = { url: url.origin + url.pathname, title: text, heading };
  }
  return best;
}

function extractItems() {
  const found = new Map();
  for (const element of document.body.querySelectorAll("*")) {
    if (["SCRIPT", "STYLE", "OPTION"].includes(element.tagName)) continue;
    const price = priceOf(element);
    if (!price || [...element.children].some((child) => priceOf(child))) continue;
    if (element.closest("header,footer,nav,form,[hidden]") || isStruck(element)) continue;
    let card = element, link = null;
    for (let i = 0; i < 12 && card && card !== document.body && !link; i++, card = card.parentElement) {
      link = (card.matches("a[href]") && card.parentElement && productLink(card.parentElement)) || productLink(card);
      if (link) break;
    }
    if (!link) continue;
    const old = found.get(link.url);
    if (old) { old.price = Math.min(old.price, price); continue; }
    const image = card.querySelector("img")?.currentSrc || card.querySelector("img")?.src || null;
    found.set(link.url, { title: link.title.slice(0, 300), url: link.url, price, image: image?.startsWith("https://") ? image : null });
  }
  return [...found.values()].slice(0, 60);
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
