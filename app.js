"use strict";
// Schück digital: static reader for the TEI volumes in data/ (built by scripts/build_site.py).
const TEI = "http://www.tei-c.org/ns/1.0";
const $ = (id) => document.getElementById(id);
const S = { vols: [], cache: {}, tokens: {}, cur: null, osd: null, page: -1, view: "read", reg: { persons: [], places: [], lit: [] }, entry: {}, mss: {}, src: { rows: {}, cites: {} } };

// ---------------------------------------------------------------- helpers
function h(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
const kids = (n) => Array.from(n.childNodes).filter((c) => c.nodeType === 1);
const tei = (doc, name) => Array.from(doc.getElementsByTagNameNS(TEI, name));
const norm = (s) => s.replace(/\s+/g, " ").trim();
const titleCase = (s) => (s === s.toUpperCase() ? s[0] + s.slice(1).toLowerCase() : s).replace(/\.$/, "");
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } },
};
function partLabel(m) { return `Del ${m.part} (${m.year})`; }

// TEI text without notes, running heads and printed readings (for search and lists)
function plain(node, noQuotes = false) {
  let s = "";
  for (const c of node.childNodes) {
    if (c.nodeType === 3) s += c.nodeValue;
    else if (c.nodeType === 1 && noQuotes && c.localName === "quote") s += " ";
    else if (c.nodeType === 1 && !["note", "fw", "sic", "pb", "rdg"].includes(c.localName)) s += plain(c, noQuotes);
  }
  return s;
}

// ---------------------------------------------------------------- loading + rendering
async function loadVol(vol) {
  if (S.cache[vol]) return S.cache[vol];
  const meta = S.vols.find((v) => v.vol === vol);
  const xml = await (await fetch(meta.file)).text();
  const doc = new DOMParser().parseFromString(xml, "application/xml");
  const V = { meta, doc, surfaces: {}, pages: [], quotes: [], sources: [], paras: [], notes: [], names: {}, nameN: 0 };
  for (const s of tei(doc, "surface")) {
    const g = s.getElementsByTagNameNS(TEI, "graphic")[0];
    V.surfaces[s.getAttribute("xml:id")] = { url: g.getAttribute("url"), n: s.getAttribute("n"),
      w: parseInt(g.getAttribute("width"), 10), h: parseInt(g.getAttribute("height"), 10) };   // size: for the IIIF canvas
  }
  // source citations numbered in document order, as scripts/build_site.py numbers them in sources.json
  V.bibln = new Map(tei(doc, "bibl").filter((b) => b.getAttribute("type") === "source").map((b, i) => [b, i]));
  V.root = h("div", "volume");
  const ctx = { V, page: null, chapter: "", p: 0 };
  const text = tei(doc, "text")[0];
  for (const part of kids(text)) {
    const sec = h("section", part.localName === "back" ? "backmatter" : part.localName);
    renderKids(part, sec, ctx);
    V.root.appendChild(sec);
  }
  // quotations: one entry per chain (first part), with the whole chain's text
  const byId = {};
  for (const q of tei(doc, "quote")) byId[q.getAttribute("xml:id")] = q;
  for (const q of V.quotes) {
    let n = byId[q.id], t = "";
    while (n) { t += " " + plain(n); const nx = n.getAttribute("next"); n = nx ? byId[nx.slice(1)] : null; }
    q.text = norm(t);
  }
  S.cache[vol] = V;
  return V;
}

function renderKids(node, parent, ctx) { for (const c of node.childNodes) render(c, parent, ctx); }

function render(node, parent, ctx) {
  if (node.nodeType === 3) { parent.appendChild(document.createTextNode(node.nodeValue)); return; }
  if (node.nodeType !== 1) return;
  const a = (k) => node.getAttribute(k);
  const V = ctx.V;
  let e;
  switch (node.localName) {
    case "div": {
      const t = a("type");
      e = h("section", t === "chapter" ? "chapter" : t || "div");
      if (t === "chapter") e.id = `ch${a("n")}`;
      // div type="corrigenda" is the colophon page; the "Rättelser" target is the printed RÄTTELSER heading
      // (below the colophon in vol. I, below the table of contents in vol. II, absent in vols III-VIII)
      if (t === "contents") e.id = "contents";
      renderKids(node, e, ctx);
      break;
    }
    case "head": {
      if (parent.tagName === "FIGURE") { e = h("figcaption"); renderKids(node, e, ctx); break; }
      e = h("h2");
      renderKids(node, e, ctx);
      // headings printed in capitals: use the table-of-contents title (proper case)
      const div = node.parentNode, ch = div.getAttribute("type") === "chapter" ? V.meta.chapters.find((c) => c.n === div.getAttribute("n")) : null;
      ctx.chapter = ch ? ch.title : titleCase(norm(e.textContent));
      if (e.textContent === e.textContent.toUpperCase()) e.textContent = ctx.chapter;
      break;
    }
    case "titlePage": e = h("div", "titlepage"); renderKids(node, e, ctx); break;
    case "titlePart": e = h("div", "titlepart"); renderKids(node, e, ctx); break;
    case "p": case "ab": {
      const t = a("type");
      if (t === "heading") e = h("h3");
      else if (node.localName === "ab" && !ctx.errata && norm(node.textContent) === "RÄTTELSER") {
        e = h("h3");
        e.id = "corrigenda";
        ctx.errata = true;
      } else if (t === "figText" || t === "plateText") e = h("div", "figtext");
      else e = h("p", node.localName === "ab" ? "ab" : "");
      if (node.localName === "p") {
        e.id = `p${ctx.p++}`;
        V.paras.push({ id: e.id, page: ctx.page, chapter: ctx.chapter, text: norm(plain(node)),
          textNQ: norm(plain(node, true)) });   // without quotations, for "utanför citat"
      }
      renderKids(node, e, ctx);
      break;
    }
    case "pb": {
      const facs = (a("facs") || "").slice(1);
      const n = a("n");
      const resp = (a("resp") || "").slice(1);
      ctx.page = n;
      e = h("span", `pb ${resp}${a("break") === "no" ? " nobreak" : ""}`, n ? `s. ${n}` : "bild");
      e.dataset.i = V.pages.length;
      e.title = { gt: "Granskad text", dots: "OCR (dots.mocr), ej korrekturläst", textlayer: "PDF-textlager, ej korrekturläst", edit: "Rättad mot faksimilet och uppmärkt med AI-assistans, inte korrekturläst" }[resp] || "";
      V.pages.push({ facs, n, resp, el: e });
      break;
    }
    case "fw": case "sic": case "rdg": return;
    case "app": {   // old-spelling rule: lem = text layer + Kraken, rdg = dots.mocr
      const rdg = node.getElementsByTagNameNS(TEI, "rdg")[0];
      e = h("span", "app");
      e.title = `Gammal stavning enligt PDF-textlagret och Kraken; OCR (dots.mocr) läste: ${rdg ? norm(rdg.textContent) : ""}`;
      renderKids(node, e, ctx);
      break;
    }
    case "note": {
      if (a("place") === "margin") {
        e = h("span", "sidenote");
        e.id = a("xml:id") || `snx${V.paras.length}`;   // sn<k>, the target of a topic in the TOC panel
        renderKids(node, e, ctx);
        // searchable on its own, in document order after the paragraph it stands beside
        V.paras.push({ id: e.id, page: ctx.page, chapter: ctx.chapter, kind: "marginalrubrik",
          text: norm(plain(node)), textNQ: norm(plain(node, true)) });
        break;
      }
      const body = h("div"), k = V.notes.length;
      V.notes.push({ n: a("n"), body, page: ctx.page, low: a("cert") === "low" });
      ctx.note = k;
      renderKids(node, body, ctx);
      ctx.note = undefined;
      V.paras.push({ id: `fnref${k}`, page: ctx.page, chapter: ctx.chapter, kind: `fotnot ${a("n") || ""}`.trim(),
        text: norm(plain(node)), textNQ: norm(plain(node, true)) });
      e = h("button", `fnref${a("cert") === "low" ? " low" : ""}`, a("n") || "*");
      e.dataset.note = k;
      e.id = `fnref${k}`;
      e.title = "Fotnot";
      break;
    }
    case "quote": {
      e = h("span", "quote");
      const id = a("xml:id");
      if (id) e.id = id;
      if (id && !a("prev")) V.quotes.push({ id, page: ctx.page, chapter: ctx.chapter, note: ctx.note });
      renderKids(node, e, ctx);
      break;
    }
    case "hi": e = h(a("rend") === "italic" ? "em" : "span", a("rend") === "spaced" ? "spaced" : ""); renderKids(node, e, ctx); break;
    case "ref": {
      // a reference within the work ("se förut sid. 40", "I sid. 224"): @target is the page's surface, in this
      // volume ("#f1935-0023") or another ("schuck-1932.xml#f1932-0071"); the link goes to that image (#<vol>/b<n>)
      const m = a("type") === "page" && (a("target") || "").match(/#f([\w]+)-(\d+)$/);
      if (m) {
        e = h("a", "pageref");
        e.href = `#${m[1]}/b${+m[2]}`;
        const other = m[1] !== V.meta.vol && S.vols.find((x) => x.vol === m[1]);
        e.title = other ? `Gå till sidan i ${partLabel(other)}` : "Gå till sidan";
      } else e = h("span");
      renderKids(node, e, ctx);
      break;
    }
    case "bibl": {
      if (a("type") === "literature") {
        // a printed work cited: @corresp is its entry in literature.xml. Its places are kept with the names'
        // (V.names, by the work's id), so Litteratur lists them as Personer lists a person's
        const id = (a("corresp") || "").split("#").pop();
        e = h("span", "lit");
        e.id = `lt${V.nameN++}`;
        e.dataset.lit = id;
        e.title = "Tryckt verk: klicka för uppgifter";
        (V.names[id] = V.names[id] || []).push({ id: e.id, page: ctx.page, chapter: ctx.chapter, note: ctx.note });
        renderKids(node, e, ctx);
        break;
      }
      e = h("span", "source");
      e.id = `src${V.sources.length}`;
      renderKids(node, e, ctx);
      const org = node.getElementsByTagNameNS(TEI, "orgName")[0];
      const ms = [node, ...node.getElementsByTagNameNS(TEI, "idno")].filter((x) => x.getAttribute("corresp"))
        .map((x) => ({ url: x.getAttribute("corresp"), facs: x.getAttribute("facs") || "" }));
      if (a("corresp")) {
        // a cited volume without shelfmark: the academy's minutes or royal letters, a De la Gardie volume.
        // The citation opens the volume's card (msCard)
        e.classList.add("mscite");
        e.dataset.ms = a("corresp");
        if (a("facs")) e.dataset.facs = a("facs");
      }
      const [repo, rows] = (S.src.cites[V.meta.vol] || [])[V.bibln.get(node)] || [org ? norm(org.textContent) : "Övriga", []];
      V.sources.push({ id: e.id, repo, rows, text: norm(plain(node)), page: ctx.page, chapter: ctx.chapter, note: ctx.note, ms });
      e.title = a("corresp") ? "Källhänvisning: klicka för uppgifter om volymen" : "Källhänvisning";
      break;
    }
    case "idno": {
      // a shelfmark linked to manuscripta.se (scripts/manuscripta.py) or a Riksarkivet volume (scripts/riksarkivet.py):
      // @corresp = the catalogue record, @facs = IIIF manifest where digitised.
      // A linked shelfmark opens the manuscript's card (msCard), with the viewer and the record
      if (a("corresp")) {
        e = h("a", `shelfmark ms${a("facs") ? " iiif" : ""}`);
        e.href = a("corresp"); e.target = "_blank"; e.rel = "noopener";
        e.dataset.ms = a("corresp");
        if (a("facs")) e.dataset.facs = a("facs");
        e.title = "Uppgifter om handskriften";
      } else e = h("span", "shelfmark");
      renderKids(node, e, ctx);
      break;
    }
    case "persName": case "placeName": {
      const ref = (a("ref") || "").split("#").pop();
      e = h("span", `name ${node.localName === "persName" ? "per" : "plc"}${a("cert") === "low" ? " low" : ""}`);
      e.id = `nm${V.nameN++}`;
      if (ref) {
        e.dataset.ref = ref;
        (V.names[ref] = V.names[ref] || []).push({ id: e.id, page: ctx.page, chapter: ctx.chapter, low: a("cert") === "low",
          note: ctx.note });
      }
      renderKids(node, e, ctx);
      break;
    }
    case "choice": {
      const sic = node.getElementsByTagNameNS(TEI, "sic")[0];
      e = h("span", "choice");
      const corr = node.getElementsByTagNameNS(TEI, "corr")[0];
      const by = corr && corr.getAttribute("resp") === "#editor" ? "av utgivaren" : "enligt Rättelser";
      e.title = `Rättat ${by}. Trycket har: ${sic ? norm(sic.textContent) : ""}`;
      renderKids(node, e, ctx);
      break;
    }
    case "figure": {
      e = h("figure", a("type") === "plate" ? "plate" : "fig");
      renderKids(node, e, ctx);
      if (!e.textContent.trim()) e.appendChild(h("div", "muted", a("type") === "plate" ? "Plansch" : "Bild"));
      const facs = (a("facs") || "").slice(1);
      if (facs) {
        const b = h("button", "ghost", "Visa i faksimil");
        b.dataset.facs = facs;
        e.appendChild(b);
      }
      break;
    }
    case "table": e = h("table"); renderKids(node, e, ctx); break;
    case "row": e = h("tr"); renderKids(node, e, ctx); break;
    case "cell": e = h("td"); renderKids(node, e, ctx); break;
    case "lb": e = h("br"); break;
    case "label": {   // an inventory entry's number; the year beside it stands in the outer margin
      e = h("span", a("place") === "margin" ? "sidenote year" : a("type") === "year" ? "label year" : "label");
      renderKids(node, e, ctx);
      break;
    }
    case "add": {   // a later addition to a quoted document, printed in smaller type (vol. V, Berch's inventory)
      e = h("span", a("place") === "margin" ? "sidenote addition" : "add");
      e.title = "Senare tillägg (mindre stil i trycket)";
      renderKids(node, e, ctx);
      break;
    }
    default: renderKids(node, parent, ctx); return;
  }
  parent.appendChild(e);
}

// ---------------------------------------------------------------- reading view
async function openVol(vol) {
  if (S.cur && S.cur.meta.vol === vol) return S.cur;
  closeMirador();                                   // its Schück window belongs to the volume being left
  $("text").innerHTML = '<p class="loading">Laddar…</p>';
  const V = await loadVol(vol);
  S.cur = V;
  S.page = -1;
  $("volsel").value = vol;
  const text = $("text");
  text.innerHTML = "";
  text.appendChild(V.root);
  const toc = $("toc");
  toc.innerHTML = '<option value="">Innehåll…</option>';
  const add = (label, val) => { const o = h("option", "", label); o.value = val; toc.appendChild(o); };
  if (V.root.querySelector(".titlepage")) add("Titelblad", `${vol}/top`);
  for (const c of V.meta.chapters) add(`${c.n}. ${c.title}${c.page ? ` (s. ${c.page})` : ""}`, `${vol}/ch${c.n}`);
  if (V.root.querySelector("#contents")) add("Innehållsförteckning", `${vol}/contents`);
  if (V.root.querySelector("#corrigenda")) add("Rättelser", `${vol}/corrigenda`);
  buildTocPanel(V);
  S.qRendered = S.sRendered = false;
  const ep = $("epublink");
  ep.hidden = !V.meta.epub;
  if (V.meta.epub) { ep.href = V.meta.epub; ep.title = `Ladda ner ${partLabel(V.meta)} som e-bok (EPUB, ${V.meta.epub_mb} MB)`; }
  onScroll();
  return V;
}

function goTo(target, flash = true) {
  const V = S.cur;
  let el = null;
  if (target === "top") el = $("text").firstElementChild;
  else if (/^s\d+$/.test(target)) el = (V.pages.find((p) => p.n === target.slice(1)) || {}).el;
  else if (/^b\d+$/.test(target)) el = (V.pages.find((p) => imageNo(p) === +target.slice(1)) || {}).el;   // an image: pages without a number
  else el = document.getElementById(target);
  if (!el) return;
  setView("read");
  // pages, chapters, front/back sections and sidenotes (a topic in the TOC panel) open at their start,
  // which also makes the scrollspy in onScroll pick them; a paragraph or quotation is centred
  const big = el.classList.contains("pb") || el.classList.contains("sidenote") || ["SECTION", "DIV", "H2", "H3"].includes(el.tagName);
  el.scrollIntoView({ block: big ? "start" : "center" });
  if (el.classList.contains("pb")) showPage(+el.dataset.i);
  else if (big && $("follow").checked) {   // a section or heading: the page it opens with, else the last before it
    const first = el.firstElementChild;
    showPage(first && first.classList.contains("pb") ? +first.dataset.i
      : Math.max(0, V.pages.findLastIndex((p) => p.el.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)));
  }
  const fl = el.tagName === "SECTION" ? el.querySelector("h2") || null : el.classList.contains("pb") ? null : el;
  if (flash && fl) { fl.classList.remove("flash"); void fl.offsetWidth; fl.classList.add("flash"); }
  if (el.classList.contains("fnref")) setTimeout(() => el.click(), 300);   // a mention in a footnote: open the note
}

// the printed table of contents beside the text: chapters with their marginal topics, each linked to
// its sidenote (sn<k>, matched by scripts/toc.py) or, where OCR lost the sidenote, to its page.
// V.spy holds the targets in document order for the scrollspy in onScroll.
function buildTocPanel(V) {
  const vol = V.meta.vol, nav = $("tocpanel"), spy = [];
  nav.innerHTML = "";
  S.spyCur = null;
  const link = (label, target, page, cls) => {
    const a = h("a", cls, label);
    a.href = `#${vol}/${target}`;
    if (page) a.appendChild(h("span", "pg", page));
    a.onclick = (e) => { if (location.hash === a.hash) { e.preventDefault(); goTo(target); } };   // same hash: no hashchange
    return a;
  };
  const ol = h("ol");
  const row = (label, target, page, el, topics) => {
    const item = h("li", "chapter"), r = h("div", "chrow"), a = link(label, target, page, "ch");
    if (topics && topics.length) {
      const sub = h("ol", "topics"), tg = h("button", "tg");
      tg.title = "Visa/dölj marginalrubriker";
      tg.onclick = () => { item.dataset.fold = getComputedStyle(sub).display === "none" ? "open" : "closed"; };
      r.append(tg, a);
      item.appendChild(r);
      for (const t of topics) {
        const has = t.note !== undefined;
        const ta = link(t.topic, has ? `sn${t.note}` : `s${t.page}`, String(t.page), has ? "" : "nonote");
        if (!has) ta.title = "Marginalrubriken saknas i texten (OCR); länken går till sidan";
        const ti = h("li");
        ti.appendChild(ta);
        sub.appendChild(ti);
        const tel = has ? V.root.querySelector(`#sn${t.note}`) : (V.pages.find((p) => p.n === String(t.page)) || {}).el;
        if (tel) spy.push({ el: tel, link: ta, item });
      }
      item.appendChild(sub);
    } else {
      r.append(h("span", "tg"), a);
      item.appendChild(r);
    }
    if (el) spy.push({ el, link: a, item });
    ol.appendChild(item);
  };
  if (V.root.querySelector(".titlepage")) row("Titelblad", "top", "", V.root);
  for (const c of V.meta.chapters) row(`${c.n}. ${c.title}`, `ch${c.n}`, c.page, V.root.querySelector(`#ch${c.n}`), c.topics);
  for (const [label, id] of [["Innehållsförteckning", "contents"], ["Rättelser", "corrigenda"]]) {
    const el = V.root.querySelector(`#${id}`);
    if (el) row(label, id, "", el);
  }
  nav.appendChild(ol);
  // document order (a chapter precedes its sidenotes; topics sharing a page keep the TOC's order)
  spy.sort((x, y) => (x.el === y.el ? 0 : x.el.compareDocumentPosition(y.el) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1));
  V.spy = spy;
}

// highlight the TOC entry the reader is in, open its chapter and keep it in view in the panel
function spyTo(cur) {
  if (S.spyCur === cur) return;
  if (S.spyCur) { S.spyCur.link.classList.remove("current"); S.spyCur.item.classList.remove("current"); }
  S.spyCur = cur;
  if (!cur) return;
  cur.link.classList.add("current");
  cur.item.classList.add("current");
  const nav = $("tocpanel");
  if (!nav.offsetParent) return;
  const r = cur.link.getBoundingClientRect(), nr = nav.getBoundingClientRect();
  if (r.top < nr.top + 24 || r.bottom > nr.bottom - 24) nav.scrollTop += r.top - nr.top - nr.height / 3;
}

// current page = last page marker above the top of the reading pane; the same for the TOC entry
let scrollTimer;
function onScroll() {
  clearTimeout(scrollTimer);
  scrollTimer = setTimeout(() => {
    const V = S.cur;
    if (!V || !$("view-read").classList.contains("on")) return;   // hidden: every element is at top 0
    const top = document.querySelector(".reader").getBoundingClientRect().top + 90;
    const last = (arr) => {
      let lo = 0, hi = arr.length - 1, best = -1;
      while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (arr[mid].el.getBoundingClientRect().top <= top) { best = mid; lo = mid + 1; } else hi = mid - 1;
      }
      return best;
    };
    if (V.pages.length && $("follow").checked) showPage(Math.max(0, last(V.pages)));
    const spy = V.spy || [];
    spyTo(spy[Math.max(0, last(spy))]);
  }, 80);
}

// the page a reader asks for: a printed page number ("145", "s. 145", "xii") or an image number ("b 160",
// "bild 160"); the index in V.pages, or -1
const imageNo = (p) => +p.facs.split("-").pop();
function findPage(q) {
  const V = S.cur;
  if (!V) return -1;
  q = q.trim().toLowerCase().replace(/^s(id(an?)?)?\.?\s*/, "");
  const img = q.match(/^b(ild)?\.?\s*(\d+)$/);
  if (img) return V.pages.findIndex((p) => imageNo(p) === +img[2]);
  return q ? V.pages.findIndex((p) => (p.n || "").toLowerCase() === q) : -1;
}
function showPage(i) {
  const V = S.cur;
  if (!V || i < 0 || i >= V.pages.length) return;
  if (S.page >= 0 && V.pages[S.page]) V.pages[S.page].el.classList.remove("current");
  S.page = i;
  const p = V.pages[i];
  p.el.classList.add("current");
  const surf = V.surfaces[p.facs];
  const img = p.facs.split("-").pop().replace(/^0+/, "");
  $("pglabel").textContent = `${p.n ? "s. " + p.n : "opaginerad"} · bild ${img}`;
  $("pgsource").textContent = { gt: "Texten på denna sida är granskad mot faksimilet.",
    dots: "Texten på denna sida är okorrigerad OCR.",
    textlayer: "Texten på denna sida kommer från PDF-filens textlager (okorrigerad).",
    edit: "Texten på denna sida är rättad mot faksimilet och uppmärkt med AI-assistans, inte korrekturläst." }[p.resp] || "";
  if (!surf || document.body.classList.contains("nofacs")) return;
  if (S.mir) { miradorFollow(p); return; }      // the IIIF viewer is open: its Schück window follows instead
  if (!S.osd && window.OpenSeadragon) {
    S.osd = OpenSeadragon({
      element: $("osd"), prefixUrl: "https://cdnjs.cloudflare.com/ajax/libs/openseadragon/4.1.0/images/",
      showNavigator: false, gestureSettingsMouse: { clickToZoom: false }, visibilityRatio: 0.9, minZoomImageRatio: 0.8,
      showFullPageControl: false,
    });
  }
  if (S.osd && S.osdUrl !== surf.url) {
    S.osdUrl = surf.url;
    S.osd.open({ type: "image", url: surf.url });
  }
}

// ---------------------------------------------------------------- IIIF viewer (Mirador), loaded on demand
// A digitised source (@facs: a IIIF manifest on manuscripta.se or Riksarkivet) opens in Mirador in the facsimile
// pane, beside a window with Schück's own pages, which keeps following the text. OpenSeadragon stays the default
// viewer; "Enkel vy", or closing every manuscript window, goes back to it. Pattern from the NordicLaw database
// (js/render/mirador.js, js/render/iiif-pane.js). Below 760 px (no facsimile pane) the record opens instead.
const MIRADOR_SRC = "https://cdn.jsdelivr.net/npm/mirador@4.3.0/dist/mirador.min.js";   // ~2 MB, loaded once
let miradorLoad = null, miradorQueue = Promise.resolve();
function getMirador() {
  if (window.Mirador) return Promise.resolve(window.Mirador);
  if (!miradorLoad) {
    miradorLoad = new Promise((ok, fail) => {
      const s = document.createElement("script");
      s.src = MIRADOR_SRC;
      s.async = true;
      s.onload = () => (window.Mirador ? ok(window.Mirador) : fail(new Error("Mirador did not load")));
      s.onerror = () => { s.remove(); fail(new Error("Mirador did not load")); };
      document.head.appendChild(s);
    }).catch((err) => { miradorLoad = null; throw err; });   // a later click tries again
  }
  return miradorLoad;
}
const canView = () => innerWidth >= 760;
const recordTitle = (url) => (url.includes("riksarkivet") ? "Volymen i Riksarkivets arkivkatalog" : "Posten på manuscripta.se");

// Schück's volume as a IIIF Presentation 3 manifest, built from the TEI's surfaces (plain images, no image service)
const schuckId = (V) => new URL(`iiif/${V.meta.vol}/manifest`, document.baseURI).href;
const schuckCanvas = (V, facs) => `${schuckId(V)}/canvas/${facs}`;
function schuckManifest(V) {
  const items = [], seen = new Set();
  for (const p of V.pages) {
    const s = V.surfaces[p.facs];
    if (!s || seen.has(p.facs)) continue;
    seen.add(p.facs);
    const id = schuckCanvas(V, p.facs);
    const label = p.n ? `s. ${p.n}` : `bild ${p.facs.split("-").pop().replace(/^0+/, "")}`;
    items.push({ id, type: "Canvas", label: { sv: [label] }, width: s.w, height: s.h,
      items: [{ id: `${id}/page`, type: "AnnotationPage", items: [{ id: `${id}/image`, type: "Annotation", motivation: "painting",
        target: id, body: { id: new URL(s.url, document.baseURI).href, type: "Image", format: "image/webp", width: s.w, height: s.h } }] }] });
  }
  return { "@context": "http://iiif.io/api/presentation/3/context.json", id: schuckId(V), type: "Manifest",
    label: { sv: [`Schück, ${partLabel(V.meta)}`] }, items };
}

// Mirador's type scaled to 0.85 (NordicLaw, js/render/mirador.js), so its windows sit with the reader's 15px text
const MIRADOR_TYPE = { body1: 1, body2: 0.875, button: 0.875, caption: 0.75, h1: 2.75, h2: 1.75, h3: 1.6, h4: 1.25, h5: 1, h6: 1,
  subtitle1: 0.875, subtitle2: 0.75, overline: 0.75 };
const miradorTheme = () => ({ typography: Object.fromEntries(Object.entries(MIRADOR_TYPE).map(([k, v]) => [k, { fontSize: `${(v * 0.85).toFixed(3)}rem` }])) });
const isDark = () => (document.documentElement.dataset.theme
  ? document.documentElement.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches);
const miradorWindow = (manifestId, canvasId) => ({ manifestId, ...(canvasId ? { canvasId } : {}), view: "single", thumbnailNavigationPosition: "off" });

// calls run one after another, so two quick clicks never mount two viewers
function openManuscript(manifest, record) {
  miradorQueue = miradorQueue.then(() => openManuscriptNow(manifest)).catch((err) => {
    console.error(err);
    closeMirador();
    window.open(record, "_blank", "noopener");     // the viewer failed: the record, as before
  });
  return miradorQueue;
}
async function openManuscriptNow(manifest) {
  const M = await getMirador();
  const V = S.cur;
  document.body.classList.remove("nofacs");
  let fresh = false;
  if (!S.mir || S.mir.vol !== V.meta.vol) {
    closeMirador();
    document.body.classList.add("mirador");
    const host = h("div");
    host.id = "mirador-viewer";
    $("mirador").appendChild(host);
    const viewer = M.viewer({
      id: "mirador-viewer", selectedTheme: isDark() ? "dark" : "light", theme: miradorTheme(),
      // OpenSeadragon 5 tries WebGL first; on some GPUs it swapped red and blue on Schück's WebP pages after a
      // page change (the user saw blue-toned images). The canvas drawer is what the reader's own viewer uses.
      osdConfig: { drawer: "canvas" },
      windows: [],
      window: { allowClose: true, allowMaximize: true, allowFullscreen: true, sideBarOpen: false, defaultView: "single" },
      workspace: { showZoomControls: true },
      workspaceControlPanel: { enabled: false },
    });
    const sid = schuckId(V), page = V.pages[Math.max(0, S.page)];
    viewer.store.dispatch(M.receiveManifest(sid, schuckManifest(V)));   // built here: Mirador never fetches it
    viewer.store.dispatch(M.addWindow(miradorWindow(sid, page ? schuckCanvas(V, page.facs) : null)));
    S.mir = { M, viewer, vol: V.meta.vol, sid };
    fresh = true;
  }
  const { viewer, sid } = S.mir;
  const wins = Object.values(viewer.store.getState().windows || {});
  const open = wins.find((w) => w.manifestId === manifest);
  if (open) viewer.store.dispatch(M.focusWindow(open.id, true));
  else viewer.store.dispatch(M.addWindow(miradorWindow(manifest)));
  if (fresh) {
    // back to the simple view when the last manuscript window is closed (deferred: not inside a dispatch)
    S.mir.unsub = viewer.store.subscribe(() => {
      const ws = Object.values(viewer.store.getState().windows || {});
      if (!ws.some((w) => w.manifestId !== sid)) setTimeout(() => { if (S.mir && S.mir.viewer === viewer) closeMirador(); }, 0);
    });
  }
}
function miradorFollow(p) {
  const { M, viewer, sid } = S.mir;
  if (S.mir.vol !== S.cur.meta.vol) return;
  const win = Object.values(viewer.store.getState().windows || {}).find((w) => w.manifestId === sid);
  const canvas = schuckCanvas(S.cur, p.facs);
  if (win && win.canvasId !== canvas) viewer.store.dispatch(M.setCanvas(win.id, canvas));
}
function closeMirador() {
  if (!S.mir) return;
  const { viewer, unsub } = S.mir;
  S.mir = null;
  if (unsub) unsub();
  try { viewer.unmount(); } catch { /* already gone */ }
  $("mirador").innerHTML = "";
  document.body.classList.remove("mirador");
  S.osdUrl = null;
  if (S.cur && S.page >= 0) showPage(S.page);
}

// ---------------------------------------------------------------- popovers (footnotes)
// text size and column width (the Aa button): CSS --tscale and --measure, kept in the store.
// Changing them keeps the paragraph at the top of the text where it is
const TSCALE = [0.8, 0.9, 1, 1.1, 1.2, 1.3, 1.4, 1.6];
const MEASURE = [["smal", "24rem"], ["normal", "29rem"], ["bred", "36rem"], ["bredast", "46rem"]];
function textSettings() {
  const sc = +store.get("tscale"), me = store.get("measure");
  return { scale: TSCALE.includes(sc) ? sc : 1, measure: MEASURE.some(([k]) => k === me) ? me : "normal" };
}
function applyTextSettings(next) {
  const reader = $("text").closest(".reader"), top = reader.getBoundingClientRect().top;
  const box = $("text").getBoundingClientRect();
  const at = document.elementFromPoint(box.left + box.width / 3, top + 8);
  const anchor = at && $("text").contains(at) ? at.closest("p, h2, h3, figure, table, .sidenote") || at : null;
  const before = anchor && anchor.getBoundingClientRect().top;
  if (next) for (const [k, v] of Object.entries(next)) store.set(k === "scale" ? "tscale" : k, String(v));
  const t = textSettings(), root = document.documentElement.style;
  root.setProperty("--tscale", t.scale);
  root.setProperty("--measure", MEASURE.find(([k]) => k === t.measure)[1]);
  if (anchor && reader.offsetParent) reader.scrollTop += anchor.getBoundingClientRect().top - before;
}
function textPanel() {
  const box = h("div", "textset");
  const draw = () => {
    box.innerHTML = "";
    const t = textSettings(), i = TSCALE.indexOf(t.scale);
    const size = h("div", "row");
    const btn = (label, title, fn, on) => {
      const b = h("button", `ghost${on ? " on" : ""}`, label);
      b.title = title; b.onclick = (ev) => { ev.stopPropagation(); fn(); draw(); };   // (redrawn: no outside click)
      return b;
    };
    const smaller = btn("A−", "Mindre text", () => applyTextSettings({ scale: TSCALE[i - 1] }));
    const larger = btn("A+", "Större text", () => applyTextSettings({ scale: TSCALE[i + 1] }));
    smaller.disabled = i === 0; larger.disabled = i === TSCALE.length - 1;
    size.append(h("span", "lbl", "Textstorlek"), smaller, h("span", "val", `${Math.round(t.scale * 100)} %`), larger,
      btn("återställ", "Normal textstorlek", () => applyTextSettings({ scale: 1 })));
    const width = h("div", "row");
    width.appendChild(h("span", "lbl", "Spaltbredd"));
    for (const [k] of MEASURE) width.appendChild(btn(k, `Spaltbredd: ${k}`, () => applyTextSettings({ measure: k }), k === t.measure));
    box.append(size, width);
    if (!document.body.classList.contains("nofacs"))
      box.appendChild(h("div", "muted small", "Med faksimilet framme sätter textrutan gränsen: dra i avgränsaren för att ge texten mer plats."));
  };
  draw();
  return box;
}
function showPopover(anchor, content, foot) {
  const pop = $("popover");
  pop.innerHTML = "";
  pop.appendChild(content);
  if (foot) pop.appendChild(h("div", "muted", foot));
  pop.hidden = false;
  const r = anchor.getBoundingClientRect(), w = Math.min(420, innerWidth * 0.9);
  pop.style.left = `${Math.max(8, Math.min(innerWidth - w - 8, r.left - 40))}px`;
  pop.style.top = `${r.bottom + 8 + 200 > innerHeight ? Math.max(8, r.top - 8 - pop.offsetHeight) : r.bottom + 8}px`;
}
document.addEventListener("click", (e) => {
  const fn = e.target.closest(".fnref");
  if (fn) {
    const n = S.cur.notes[+fn.dataset.note];
    showPopover(fn, n.body.cloneNode(true), `Fotnot ${n.n || ""}${n.page ? " · s. " + n.page : ""}${n.low ? " · placeringen osäker" : ""}`);
    e.stopPropagation();
    return;
  }
  const nm = e.target.closest(".name[data-ref]");
  if (nm && !e.target.closest(".fnref")) {
    showPopover(nm, entryCard(nm.dataset.ref, nm.classList.contains("low")));
    e.stopPropagation();
    return;
  }
  const lt = e.target.closest(".lit[data-lit]");
  if (lt) {
    showPopover(lt, litCard(lt.dataset.lit));
    e.stopPropagation();
    return;
  }
  const ms = e.target.closest("#text [data-ms]");
  if (ms) {
    e.preventDefault();
    showPopover(ms, msCard(ms.dataset.ms, ms.dataset.facs, ms.textContent));
    e.stopPropagation();
    return;
  }
  const pb = e.target.closest(".pb");
  if (pb && S.cur) { document.body.classList.remove("nofacs"); showPage(+pb.dataset.i); return; }
  const fb = e.target.closest("figure button[data-facs]");
  if (fb) { const i = S.cur.pages.findIndex((p) => p.facs === fb.dataset.facs); if (i >= 0) { document.body.classList.remove("nofacs"); showPage(i); } return; }
  if (!e.target.closest("#popover")) $("popover").hidden = true;
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("popover").hidden = true; });

// ---------------------------------------------------------------- views
function setView(v) {
  S.view = v;
  for (const b of document.querySelectorAll(".tabs button")) b.classList.toggle("on", b.dataset.view === v);
  for (const s of document.querySelectorAll(".view")) s.classList.toggle("on", s.id === `view-${v}`);
  if (v === "quotes" && !S.qRendered) renderQuotes();
  if (v === "sources" && !S.sRendered) renderSources();
  if (v === "about") renderAbout();
  if (v === "persons") renderEntries("persons");
  if (v === "places") renderEntries("places");
  if (v === "lit") renderEntries("lit");
  if (v === "read") onScroll();
}

function li(where, html, target) {
  const e = h("li");
  e.appendChild(h("span", "where", where));
  const t = h("span");
  t.innerHTML = html;
  e.appendChild(t);
  e.onclick = () => { location.hash = target; };
  return e;
}
const esc = (s) => s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]);
// the link target of an item in a list: a footnote's content is only in the DOM while the note is open,
// so an item inside one goes to its footnote marker, which goTo then opens
const at = (V, x) => `${V.meta.vol}/${x.note !== undefined ? `fnref${x.note}` : x.id}`;
const where = (x) => `${x.page ? "s. " + x.page : ""}${x.chapter ? " · " + x.chapter : ""}`;

// the volumes a list covers: the one being read, or (checkbox "alla delar") every volume, loaded as needed.
// Returns null when a newer render started while loading (typing in the filter), so the stale one stops.
async function listVols(allBox, countEl, key) {
  const token = (S.tokens[key] = (S.tokens[key] || 0) + 1);
  if (!$(allBox).checked) return [S.cur];
  const out = [];
  for (const m of S.vols) {
    if (!S.cache[m.vol]) $(countEl).textContent = `Laddar ${partLabel(m)} …`;
    out.push(await loadVol(m.vol));
    if (S.tokens[key] !== token) return null;
  }
  return out;
}
const scopeLabel = (vs) => (vs.length > 1 ? "alla delar" : partLabel(vs[0].meta));
const whereIn = (vs, V, x) => (vs.length > 1 ? `${partLabel(V.meta)} · ` : "") + where(x);

const QUOTE_MAX = 1000;
async function renderQuotes() {
  S.qRendered = true;
  const vs = await listVols("qallvols", "qcount", "q");
  if (!vs) return;
  const f = fold($("qfilter").value), list = $("qlist");
  list.innerHTML = "";
  const all = vs.flatMap((V) => V.quotes.map((q) => [V, q]));
  const hits = all.filter(([, q]) => !f || fold(q.text).includes(f));
  $("qcount").textContent = `${hits.length} av ${all.length} citat i ${scopeLabel(vs)}` +
    (hits.length > QUOTE_MAX ? ` (de ${QUOTE_MAX} första visas; filtrera för att se fler)` : "");
  for (const [V, q] of hits.slice(0, QUOTE_MAX)) {
    const t = q.text.length > 320 ? q.text.slice(0, 320) + " …" : q.text;
    list.appendChild(li(whereIn(vs, V, q), esc(t), at(V, q)));
  }
}

// Källor: the citations by repository and shelfmark, or (Konkordans) one row per shelfmark with Schück's
// references beside today's holder, shelfmark and record. Both come from data/sources.json, which
// scripts/build_site.py makes from the editor's data/sources/concordance.tsv (scripts/concordance.py)
const NO_MARK = "Utan signum";
const natural = (a, b) => a.localeCompare(b, "sv", { numeric: true });
function sourceRows(hits) {
  // repository -> rows (a citation naming several shelfmarks is under each; one naming none under NO_MARK)
  const repos = {};
  for (const [V, s] of hits) {
    const ids = s.rows.length ? s.rows : [`${s.repo}|`];
    for (const id of ids) {
      const r = S.src.rows[id] || { repository: s.repo, shelfmark: NO_MARK };
      const g = (repos[r.repository] = repos[r.repository] || { n: new Set(), rows: {} });
      g.n.add(s);
      (g.rows[id] = g.rows[id] || { id, ...r, items: [] }).items.push([V, s]);
    }
  }
  return Object.entries(repos).sort((a, b) => b[1].n.size - a[1].n.size).map(([repo, g]) => ({ repo, n: g.n.size,
    rows: Object.values(g.rows).sort((a, b) => (a.shelfmark === NO_MARK) - (b.shelfmark === NO_MARK) || natural(a.shelfmark, b.shelfmark)) }));
}
const recordLink = (url) => {
  const ln = h("a", "mslink", `${url.includes("manuscripta.se") ? "manuscripta.se" : url.includes("riksarkivet") ? "Riksarkivet" : new URL(url).hostname} ↗`);
  ln.href = url; ln.target = "_blank"; ln.rel = "noopener";
  ln.title = url.includes("manuscripta.se") || url.includes("riksarkivet") ? recordTitle(url) : url;
  ln.onclick = (ev) => ev.stopPropagation();       // follow the link without opening or closing a group
  return ln;
};
const clip = (t, n) => (t && t.length > n ? t.slice(0, n) + " …" : t || "");
const volCounts = (items) => {
  const c = {};
  for (const [V] of items) c[V.meta.part] = (c[V.meta.part] || 0) + 1;
  return Object.entries(c).map(([p, n]) => `${p} ${n}`).join(" · ");
};

async function renderSources() {
  S.sRendered = true;
  const conc = $("smode").value === "conc";
  const vs = await listVols("sallvols", "scount", "s");
  if (!vs) return;
  const f = fold($("sfilter").value), box = $("slist");
  box.innerHTML = "";
  $("sdownload").hidden = $("sinst").hidden = !conc;
  const all = vs.flatMap((V) => V.sources.map((s) => [V, s]));
  if (conc) return renderConcordance(vs, all, f, box);
  const pick = S.sPick;                            // from the concordance: the citations of one row
  const hits = all.filter(([V, s]) => (!f || fold(s.text).includes(f)) &&
    (!S.sUrl || s.ms.some((x) => x.url === S.sUrl)) && (!pick || pick.has(`${V.meta.vol}/${s.id}`)));
  $("scount").textContent = `${hits.length} av ${all.length} källhänvisningar i ${scopeLabel(vs)}`;
  if (S.sUrl || pick) {                            // from a manuscript card or the concordance: one record or row
    const clear = h("a", "", "visa alla");
    clear.href = "#";
    clear.onclick = (ev) => { ev.preventDefault(); S.sUrl = S.sPick = null; renderSources(); };
    $("scount").append(` som hänvisar till ${S.sLabel} · `, clear);
  }
  const groups = sourceRows(hits), many = groups.length >= 4;
  for (const g of groups) {
    const d = h("details");
    d.open = !!f || !!S.sUrl || !!pick || !many;
    const sum = h("summary", "", g.repo + " ");
    sum.appendChild(h("span", "muted", `(${g.n})`));
    d.appendChild(sum);
    for (const r of g.rows) {
      const sd = h("details", "mark");
      sd.open = !!f || !!S.sUrl || !!pick || g.rows.length < 4;
      const ss = h("summary", "", r.shelfmark + " ");
      if (r.title && !r.title.startsWith(r.shelfmark)) ss.appendChild(h("span", "muted", `${clip(r.title, 70)} `));
      ss.appendChild(h("span", "muted", `(${r.items.length})`));
      if (r.url) ss.append(" ", recordLink(r.url));
      sd.appendChild(ss);
      sd.appendChild(sourceItems(vs, r.items));
      d.appendChild(sd);
    }
    box.appendChild(d);
  }
}

// one row per shelfmark: Schück's references | shelfmark | today's holder | modern shelfmark | record | citations
function renderConcordance(vs, all, f, box) {
  const rows = sourceRows(all).flatMap((g) => g.rows.filter((r) => r.shelfmark !== NO_MARK).map((r) => ({ ...r, repo: g.repo })));
  const cells = (r) => [r.printed, r.shelfmark, r.holder, r.modern_shelfmark, r.title, r.note, r.repo].filter(Boolean).join(" ");
  // institution: today's holder ("Riksarkivet, De la Gardieska samlingen" → Riksarkivet), else the repository
  // Schück names ("Kungl. biblioteket (K. B.)" → Kungl. biblioteket)
  const inst = (r) => (r.holder || "").split(",")[0].trim() || r.repo.replace(/ \(.*\)$/, "");
  const sel = $("sinst"), cur = sel.value, n = {};
  for (const r of rows) n[inst(r)] = (n[inst(r)] || 0) + 1;
  sel.innerHTML = "";
  sel.appendChild(new Option(`alla institutioner (${rows.length})`, ""));
  for (const [k, c] of Object.entries(n).sort((a, b) => b[1] - a[1] || natural(a[0], b[0]))) sel.appendChild(new Option(`${k} (${c})`, k));
  sel.value = n[cur] ? cur : "";
  const hits = rows.filter((r) => (!f || fold(cells(r)).includes(f)) && (!sel.value || inst(r) === sel.value));
  const without = all.filter(([, s]) => !s.rows.length).length;
  $("scount").textContent = `${hits.length} av ${rows.length} signum i ${scopeLabel(vs)}` +
    ` (${hits.reduce((n, r) => n + r.items.length, 0)} hänvisningar; ${without} källhänvisningar utan signum ingår inte)`;
  S.concRows = hits;
  const wrap = h("div", "conc-wrap"), t = h("table", "conc");
  t.innerHTML = "<thead><tr><th>Schück</th><th>Signum</th><th>Förvaring i dag</th><th>Signum i dag</th><th>Post</th><th>Hänvisningar</th></tr></thead>";
  const tb = h("tbody");
  let repo = null;
  for (const r of hits) {
    if (r.repo !== repo) {
      repo = r.repo;
      const tr = h("tr", "conc-repo"), th = h("th", "", repo);
      th.colSpan = 6;
      tr.appendChild(th);
      tb.appendChild(tr);
    }
    const tr = h("tr");
    const sch = h("td", "conc-printed");
    for (const p of (r.printed || "").split(" | ").slice(0, 4)) {
      const [before, after] = p.split(" [sic]"), d = h("div", "", before);
      if (after !== undefined) {                     // a misprint, grouped under the corrected shelfmark
        d.className = "sic";
        d.title = "Feltryck; rättat till signumet i nästa kolumn";
        d.append(" ", h("span", "muted", "[sic]"), after);
      }
      sch.appendChild(d);
    }
    const more = (r.printed || "").split(" | ").length - 4;
    if (more > 0) sch.appendChild(h("div", "muted", `+ ${more} till`));
    tr.appendChild(sch);
    tr.appendChild(h("td", "conc-mark", r.shelfmark));
    const hold = h("td", "", r.holder || "");
    if (r.title) hold.appendChild(h("div", "muted", clip(r.title, 90)));
    tr.appendChild(hold);
    tr.appendChild(h("td", "conc-modern", r.modern_shelfmark || ""));
    const rec = h("td");
    if (r.url) rec.appendChild(recordLink(r.url));
    if (r.note) rec.appendChild(h("div", "muted", r.note));
    tr.appendChild(rec);
    const n = h("td", "conc-n"), a = h("a", "", String(r.items.length));
    a.href = "#";
    a.title = "Visa hänvisningarna";
    a.onclick = (ev) => {
      ev.preventDefault();
      S.sPick = new Set(r.items.map(([V, s]) => `${V.meta.vol}/${s.id}`));
      S.sLabel = `${r.shelfmark} (${r.repo})`;
      S.sUrl = null;
      $("sfilter").value = "";
      $("smode").value = "list";
      renderSources();
    };
    n.append(a);
    if (vs.length > 1) n.appendChild(h("div", "muted", volCounts(r.items)));
    tr.appendChild(n);
    tb.appendChild(tr);
  }
  t.appendChild(tb);
  wrap.appendChild(t);
  box.appendChild(wrap);
}
// the concordance as shown (scope and filter), as a tab-separated file
function downloadConcordance() {
  const cols = ["repository", "printed", "shelfmark", "holder", "modern_shelfmark", "title", "url", "citations", "volumes", "note"];
  const cell = (x) => String(x ?? "").replace(/[\t\n]+/g, " ");
  const lines = [cols.join("\t"), ...(S.concRows || []).map((r) => [r.repo, r.printed, r.shelfmark, r.holder, r.modern_shelfmark,
    r.title, r.url, r.items.length, volCounts(r.items), r.note].map(cell).join("\t"))];
  const a = h("a");
  a.href = URL.createObjectURL(new Blob([lines.join("\n") + "\n"], { type: "text/tab-separated-values" }));
  a.download = "schuck-konkordans.tsv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function sourceItems(vs, items) {
  const ol = h("ol", "items");
  for (const [V, s] of items) {
    const item = li(whereIn(vs, V, s), esc(s.text), at(V, s));
    for (const x of s.ms) {                // manuscripta.se or Riksarkivet
      const m = h("a", "mslink", extLabel(x.url));
      m.href = x.url; m.target = "_blank"; m.rel = "noopener";
      m.title = extTitle(x.url, x.facs);
      m.onclick = (ev) => ev.stopPropagation();
      item.lastChild.append(" ", m);
      if (x.facs && canView()) {           // digitised: go to the citation and open the manuscript beside the page
        const v = h("a", "mslink", "visa");
        v.href = `#${at(V, s)}`;
        v.title = "Visa handskriften bredvid Schücks sida";
        v.onclick = (ev) => {
          ev.stopPropagation();
          ev.preventDefault();
          S.pendingIIIF = x;
          if (location.hash === v.getAttribute("href")) route(); else location.hash = v.getAttribute("href");
        };
        item.lastChild.append(" ", v);
      }
    }
    ol.appendChild(item);
  }
  return ol;
}

// search fold: one character for one, so match positions stay valid.
// Always case- and accent-insensitive (é = e, ü = u), but å, ä, ö stay letters of their own;
// with old = true also the historical-spelling fold (w = v, æ = ä, ...)
const OLD = { w: "v", j: "i", æ: "ä", œ: "ö", ø: "ö", ſ: "s", ÿ: "y", q: "k", z: "s" };
const bare = (c) => (/[åäö]/.test(c) ? c : c.normalize("NFD")[0]);
function fold(s, old) {
  s = s.replace(/[^\x00-\x7f]|[A-Z]/g, (c) => {
    const l = c.toLowerCase();
    return bare(l.length === c.length ? l : bare(c).toLowerCase());
  });
  return old ? s.replace(/[wjæœøſÿqz]/g, (c) => OLD[c]) : s;
}
async function runSearch(ev) {
  if (ev) ev.preventDefault();
  const q = $("q").value.trim(), old = $("qold").checked, list = $("results");
  list.innerHTML = "";
  if (!q) { $("rcount").textContent = ""; return; }
  const pat = fold(q, old).replace(/[.+?^${}()|[\]\\]/g, "\\$&").replace(/\*/g, "[^\\s]*");
  const re = new RegExp(pat, "g");
  const vols = $("qall").checked ? S.vols.map((v) => v.vol) : [S.cur.meta.vol];
  const scope = $("qscope").value;       // all | quotes | noquotes
  let n = 0, shown = 0;
  const qn = fold(q.replace(/\*/g, ""));
  for (const kind of scope === "all" ? ["persons", "places"] : []) {
    const tot = (e) => Object.values(e.counts).reduce((x, y) => x + y, 0);
    const hits = S.reg[kind].filter((e) => qn.length > 2 && fold(e.name).includes(qn)).sort((a, b) => tot(b) - tot(a));
    for (const e of hits.slice(0, 5)) {
      const total = tot(e);
      const it = li(`${kind === "persons" ? "Person" : "Ort"} i registret`, `<b>${esc(e.name)}</b> ${esc(lifespan(e))} · ${total} omnämnanden`,
        `${kind === "persons" ? "person" : "place"}/${e.id}`);
      it.classList.add("result-entry");
      list.appendChild(it);
    }
  }
  for (const vol of vols) {
    const V = await loadVol(vol);
    // quotations: one item per quotation chain; otherwise paragraphs (with or without their quotations)
    const items = scope === "quotes" ? V.quotes
      : V.paras.map((p) => (scope === "noquotes" ? { ...p, text: p.textNQ } : p));
    for (const p of items) {
      const hay = fold(p.text, old);
      const ms = [...hay.matchAll(re)];
      if (!ms.length) continue;
      n += ms.length;
      if (shown >= 500) continue;
      shown++;
      const m = ms[0], a = Math.max(0, m.index - 90), b = Math.min(p.text.length, m.index + m[0].length + 140);
      const snip = (a ? "… " : "") + esc(p.text.slice(a, m.index)) + "<mark>" + esc(p.text.slice(m.index, m.index + m[0].length)) +
        "</mark>" + esc(p.text.slice(m.index + m[0].length, b)) + (b < p.text.length ? " …" : "");
      list.appendChild(li(`${vols.length > 1 ? partLabel(V.meta) + " · " : ""}${where(p)}${p.kind ? " · " + p.kind : ""}${ms.length > 1 ? ` · ${ms.length} träffar` : ""}`,
        snip, `${vol}/${p.id}`));
    }
  }
  $("rcount").textContent = `${n} träffar i ${shown}${shown >= 500 ? "+" : ""} ${scope === "quotes" ? "citat" : "stycken"}`;
}

function renderAbout() {
  const ul = $("epubs");
  ul.innerHTML = "";
  for (const v of S.vols.filter((v) => v.epub)) {
    const li = h("li"), a = h("a", "", `${partLabel(v)}`);
    a.href = v.epub;
    a.setAttribute("download", "");
    li.appendChild(a);
    li.appendChild(document.createTextNode(` (EPUB, ${v.epub_mb} MB)`));
    ul.appendChild(li);
  }
  const r = S.release, rel = $("release");     // data/release.json: the version this site is (scripts/release.py)
  if (r && r.version) {
    const months = ["januari", "februari", "mars", "april", "maj", "juni", "juli", "augusti", "september", "oktober", "november", "december"];
    const [y, mo, d] = r.date.split("-").map(Number);
    rel.innerHTML = "";
    rel.append(`Version ${r.version}, ${d} ${months[mo - 1]} ${y}. Hänvisa till versionen: `,
      h("i", "", `Schück digital, version ${r.version} (${r.date})`), `, ${r.site}. `);
    const dl = h("a", "", "TEI, e-böcker och källtabeller");
    dl.href = r.url;
    const ch = h("a", "", "ändringar");
    ch.href = r.changelog;
    rel.append(dl, " för versionen finns på GitHub, liksom en förteckning över ", ch, ".");
    rel.hidden = false;
  }
  $("volstats").textContent = S.vols.map((v) => `${partLabel(v)}: ${v.pages} sidor, ${v.verified_pages} granskade`).join(" · ");
}


// ---------------------------------------------------------------- register (persons, places)
function lifespan(e) {
  return e.birth || e.death ? `(${e.birth ? +e.birth : "?"}–${e.death ? +e.death : "?"})` : "";
}
// links from a shelfmark: label and tooltip by host; facs = digitised (a IIIF manifest)
const extLabel = (url) => (url.includes("riksarkivet") ? "Riksarkivet" : "manuscripta.se");
const extTitle = (url, facs) => (url.includes("riksarkivet")
  ? (facs ? "Volymen i Riksarkivet, digitaliserad" : "Volymen i Riksarkivets arkivkatalog (ej digitaliserad)")
  : "Digitaliserad på manuscripta.se");
const ID_LABEL = { wikidata: "Wikidata", SBL: "SBL", VIAF: "VIAF", Libris: "Libris", manuscripta: "manuscripta.se" };
function idLinks(e) {
  const box = h("div", "links");
  for (const [k, url] of Object.entries(e.ids || {})) {
    const a = h("a", "", ID_LABEL[k] || k);
    a.href = url; a.target = "_blank"; a.rel = "noopener";
    box.appendChild(a);
  }
  return box;
}
// a cited manuscript or archive volume (data/manuscripts.json, from scripts/build_site.py)
function msCard(url, facs, printed) {
  const m = S.mss[url] || {}, box = h("div");
  box.appendChild(h("h4", "", m.holder ? `${m.holder}, ${m.shelfmark}` : norm(printed)));
  if (m.title) box.appendChild(h("div", "", m.title));
  if (m.date && !(m.title || "").includes(m.date)) box.appendChild(h("div", "", m.date));
  box.appendChild(h("div", "muted", facs ? `Digitaliserad${m.images ? `, ${m.images} bilder` : ""}.` : "Inte digitaliserad."));
  const c = m.counts || {}, here = c[S.cur.meta.vol] || 0, total = Object.values(c).reduce((x, y) => x + y, 0);
  const nh = (n) => `${n} ${n === 1 ? "hänvisning" : "hänvisningar"}`;
  if (total) box.appendChild(h("div", "muted", `${nh(here)} i ${partLabel(S.cur.meta)}${total > here ? `, ${nh(total)} i alla delar` : ""}`));
  const links = h("div", "links"), rec = h("a", "", `${extLabel(url)} ↗`);
  rec.href = url; rec.target = "_blank"; rec.rel = "noopener";
  rec.title = recordTitle(url);
  links.appendChild(rec);
  box.appendChild(links);
  const act = h("div", "actions");
  if (facs && canView()) {
    const v = h("button", "ghost", "Visa bredvid Schücks sida");
    v.onclick = () => { $("popover").hidden = true; openManuscript(facs, url); };
    act.appendChild(v);
  }
  const all = h("button", "ghost", "Alla hänvisningar");
  all.onclick = () => {
    $("popover").hidden = true;
    S.sUrl = url;
    S.sLabel = m.holder ? m.shelfmark : norm(printed);
    $("sfilter").value = "";
    $("sallvols").checked = true;
    $("smode").value = "list";
    S.sPick = null;
    setView("sources");
    renderSources();
  };
  act.appendChild(all);
  box.appendChild(act);
  return box;
}
function entryCard(id, low) {
  const e = S.entry[id], box = h("div");
  if (!e) { box.appendChild(h("div", "muted", "Ej identifierad i registret.")); return box; }
  box.appendChild(h("h4", "", `${e.name} ${lifespan(e)}`));
  if (e.desc) box.appendChild(h("div", "", e.desc));
  const here = (S.cur.names[id] || []).length, total = Object.values(e.counts).reduce((x, y) => x + y, 0);
  box.appendChild(h("div", "muted", `${here} omnämnanden i ${partLabel(S.cur.meta)}${S.vols.length > 1 ? `, ${total} i alla delar` : ""}`));
  if (low) box.appendChild(h("div", "muted", "Osäker identifiering: automatisk gissning, ännu inte granskad."));
  if (!e.ids) box.appendChild(h("div", "muted", "Ännu inte kopplad till Wikidata."));
  box.appendChild(idLinks(e));
  const act = h("div", "actions"), b = h("button", "ghost", "Alla omnämnanden");
  b.onclick = () => { $("popover").hidden = true; location.hash = `${e.kind === "persons" ? "person" : "place"}/${id}`; };
  act.appendChild(b);
  box.appendChild(act);
  return box;
}
// a printed work cited (data/literature.json, from scripts/build_site.py)
function litCard(id) {
  const w = S.entry[id], box = h("div");
  if (!w) { box.appendChild(h("div", "muted", "Verket saknas i litteraturlistan.")); return box; }
  box.appendChild(h("h4", "", w.name));
  if (w.desc) box.appendChild(h("div", "", w.desc));
  if (w.note) box.appendChild(h("div", "", w.note));
  const here = (S.cur.names[id] || []).length, total = Object.values(w.counts).reduce((x, y) => x + y, 0);
  const nh = (n) => `${n} ${n === 1 ? "hänvisning" : "hänvisningar"}`;
  box.appendChild(h("div", "muted", `${nh(here)} i ${partLabel(S.cur.meta)}${total > here ? `, ${nh(total)} i alla delar` : ""}`));
  if (w.low) box.appendChild(h("div", "muted", "Ännu inte identifierat: författare och titel som Schück anger dem. Vilket verk hänvisningen gäller är bestämt automatiskt."));
  box.appendChild(idLinks(w));
  const act = h("div", "actions"), b = h("button", "ghost", "Alla hänvisningar");
  b.onclick = () => { $("popover").hidden = true; location.hash = `lit/${id}`; };
  act.appendChild(b);
  box.appendChild(act);
  return box;
}
// a work's heading: "Gödel: Fornnorsk-isländsk litteratur", "Bref af Olof Rudbeck D. Ä (utg. Annerstedt)", "Dals biografi"
function litName(w) {
  const a = w.author || "", t = w.title || "";
  if (!t) return a;
  if (!a || fold(t).includes(fold(a.split(" ").pop()))) return t;
  return a.startsWith("utg.") ? `${t} (${a})` : `${a}: ${t}`;
}
// Personer, Orter and Litteratur: their filter, sort, list and count elements, and what they count
const ENTRY_UI = { persons: ["pfilter", "psort", "plist", "pcount", "personer"], places: ["lfilter", "lsort", "llist", "lcount", "orter"],
  lit: ["wfilter", "wsort", "wlist", "wcount", "verk"] };
function renderEntries(kind) {
  const [fid, sid, lid, cid, noun] = ENTRY_UI[kind];
  const f = fold($(fid).value), sort = $(sid).value;
  const list = $(lid);
  const total = (e) => Object.values(e.counts).reduce((x, y) => x + y, 0);
  let items = S.reg[kind].filter((e) => !f || fold(e.name).includes(f) || fold(e.desc || "").includes(f));
  items.sort(sort === "name" ? (a, b) => a.name.localeCompare(b.name, "sv") : (a, b) => total(b) - total(a));
  $(cid).textContent = `${items.length} av ${S.reg[kind].length} ${noun}`;
  list.innerHTML = "";
  let target = null;
  for (const e of items.slice(0, 400)) {
    const it = h("li"), head = h("div", "ent-head");
    head.appendChild(h("span", "ent-name", e.name));
    head.appendChild(h("span", "ent-meta", [lifespan(e), e.desc].filter(Boolean).join(" · ")));
    // in volume order (a JavaScript object lists keys like "1932" first, "1933a" after)
    head.appendChild(h("span", "ent-count", S.vols.filter((m) => e.counts[m.vol]).map((m) => `Del ${m.part}: ${e.counts[m.vol]}`).join(" · ")));
    it.appendChild(head);
    it.appendChild(idLinks(e));
    it.onclick = (ev) => { if (!ev.target.closest("a, .mentions")) toggleMentions(it, e); };
    list.appendChild(it);
    if (S.open === e.id) { toggleMentions(it, e); target = it; S.open = null; }
  }
  // scroll once the whole list is in place: while it is still being built the entry is the last item
  // and can only reach the bottom of the viewport
  if (target) {
    const view = list.closest(".view"), bar = view.querySelector(".list-head");   // sticky; taller when it wraps on phones
    target.scrollIntoView({ block: "start" });
    if (bar) view.scrollTop += target.getBoundingClientRect().top - bar.getBoundingClientRect().bottom - 8;
  }
}
// excerpt around one name mention: the name's own position in its paragraph (or sidenote / footnote),
// without the paragraph's sidenotes and footnote numbers
function snippetFor(V, m) {
  const root = m.note !== undefined ? V.notes[m.note].body : V.root;
  const el = root.querySelector(`#${m.id}`);
  if (!el) return { html: "", where: "" };
  let box = el.closest(".sidenote"), where = box ? "marginalrubrik" : m.note !== undefined ? "fotnot" : "";
  if (!box) box = el.closest("p, h3, td, .figtext, figcaption") || (m.note !== undefined ? root : el.parentNode);
  const clone = box.cloneNode(true);
  const target = clone.querySelector(`#${m.id}`);
  for (const x of clone.querySelectorAll(".sidenote, .fnref")) if (!x.contains(target)) x.remove();
  let pos = 0;
  const walk = document.createTreeWalker(clone, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    if (target.contains(n)) break;
    pos += n.nodeValue.length;
  }
  const t = clone.textContent, name = target.textContent;
  const a = Math.max(0, pos - 80), b = Math.min(t.length, pos + name.length + 100);
  const html = (a ? "… " : "") + esc(t.slice(a, pos)) + "<mark>" + esc(name) + "</mark>" +
    esc(t.slice(pos + name.length, b)) + (b < t.length ? " …" : "");
  return { html, where };
}
async function toggleMentions(it, e) {
  const old = it.querySelector(".mentions");
  if (old) { old.remove(); return; }
  const ol = h("ol", "mentions");
  it.appendChild(ol);
  for (const vol of S.vols.map((m) => m.vol).filter((v) => e.counts[v])) {
    const V = await loadVol(vol);
    for (const m of V.names[e.id] || []) {
      const sn = snippetFor(V, m);
      const row = h("li");
      row.innerHTML = `<span class="where">${esc(partLabel(V.meta))}${m.page ? " · s. " + m.page : ""}${sn.where ? " · " + sn.where : ""}` +
        `${m.low ? " · osäker" : ""}</span>${sn.html}`;
      row.onclick = () => { location.hash = m.note !== undefined ? `${vol}/fnref${m.note}` : `${vol}/${m.id}`; };
      ol.appendChild(row);
    }
  }
}

// ---------------------------------------------------------------- routing + UI
async function route() {
  $("popover").hidden = true;                      // a link in a footnote or card leads away from it
  const em = location.hash.slice(1).match(/^(person|place|lit)\/(.+)$/);
  if (em) {
    if (!S.cur) await openVol(S.vols[0].vol);
    const kind = { person: "persons", place: "places", lit: "lit" }[em[1]];
    S.open = decodeURIComponent(em[2]);
    $(ENTRY_UI[kind][0]).value = "";
    setView(kind);
    return;
  }
  const m = location.hash.slice(1).match(/^(\w+)(?:\/(.+))?$/);
  if (!m || !S.vols.some((v) => v.vol === m[1])) {
    if (!S.cur) await openVol(S.vols[0].vol);
    if (location.hash === "" || location.hash === "#") setView(S.cur && S.view !== "about" ? S.view : "read");
    return;
  }
  await openVol(m[1]);
  if (m[2]) goTo(decodeURIComponent(m[2]));
  else setView("read");
  if (S.pendingIIIF) {                             // "visa" in Källor: the manuscript beside the citation's page
    const x = S.pendingIIIF;
    S.pendingIIIF = null;
    openManuscript(x.facs, x.url);
  }
}

function initUI() {
  const vs = $("volsel");
  for (const v of S.vols) { const o = h("option", "", partLabel(v)); o.value = v.vol; vs.appendChild(o); }
  vs.onchange = () => { location.hash = vs.value; };
  $("toc").onchange = (e) => { if (e.target.value) location.hash = e.target.value; e.target.value = ""; };
  for (const b of document.querySelectorAll(".tabs button")) b.onclick = () => setView(b.dataset.view);
  $("qfilter").oninput = () => renderQuotes();
  $("sfilter").oninput = () => { S.sUrl = S.sPick = null; renderSources(); };
  $("smode").value = store.get("smode") === "conc" ? "conc" : "list";
  $("smode").onchange = () => { store.set("smode", $("smode").value); S.sUrl = S.sPick = null; renderSources(); };
  $("sdownload").onclick = downloadConcordance;
  $("sinst").onchange = renderSources;
  for (const [box, fn] of [["qallvols", renderQuotes], ["sallvols", renderSources]]) {   // remembered per viewer
    $(box).checked = store.get(box) === "1";
    $(box).onchange = () => { store.set(box, $(box).checked ? "1" : "0"); fn(); };
  }
  $("searchform").onsubmit = runSearch;
  $("qscope").onchange = () => { if ($("q").value.trim()) runSearch(); };
  $("pfilter").oninput = () => renderEntries("persons");
  $("lfilter").oninput = () => renderEntries("places");
  $("psort").onchange = () => renderEntries("persons");
  $("lsort").onchange = () => renderEntries("places");
  $("wfilter").oninput = () => renderEntries("lit");
  $("wsort").onchange = () => renderEntries("lit");
  $("namesbtn").onclick = () => {
    const on = !document.body.classList.contains("marknames");
    document.body.classList.toggle("marknames", on);
    $("namesbtn").setAttribute("aria-pressed", on);
    store.set("marknames", on ? "1" : "");
  };
  if (store.get("marknames") === "1") { document.body.classList.add("marknames"); $("namesbtn").setAttribute("aria-pressed", "true"); }
  document.querySelector(".brand").onclick = (e) => { e.preventDefault(); setView("about"); };
  document.querySelector(".reader").addEventListener("scroll", onScroll, { passive: true });
  $("pgprev").onclick = () => { $("follow").checked = false; showPage(S.page - 1); };
  $("pgnext").onclick = () => { $("follow").checked = false; showPage(S.page + 1); };
  $("follow").onchange = () => { if ($("follow").checked) onScroll(); };
  $("pgform").onsubmit = (ev) => {                   // a page in the facsimile only: the text stays where it is
    ev.preventDefault();
    const i = findPage($("pggo").value);
    $("pggo").classList.toggle("bad", i < 0);
    if (i < 0) return;
    $("follow").checked = false;
    document.body.classList.remove("nofacs");
    showPage(i);
    $("pggo").value = "";
  };
  $("pggo").oninput = () => $("pggo").classList.remove("bad");
  $("goform").onsubmit = (ev) => {                   // a page in the text, and with it the facsimile
    ev.preventDefault();
    const i = findPage($("gopage").value), p = S.cur && S.cur.pages[i];
    $("gopage").classList.toggle("bad", !p);
    if (!p) return;
    const target = p.n ? `s${p.n}` : `b${imageNo(p)}`, hash = `#${S.cur.meta.vol}/${target}`;
    if (location.hash === hash) goTo(target); else location.hash = hash;
    $("gopage").value = "";
    $("gopage").blur();
  };
  $("gopage").oninput = () => $("gopage").classList.remove("bad");
  $("facsbtn").onclick = () => {
    document.body.classList.toggle("nofacs");
    store.set("nofacs", document.body.classList.contains("nofacs") ? "1" : "");
    if (!document.body.classList.contains("nofacs")) { S.osdUrl = null; showPage(Math.max(0, S.page)); }
  };
  if (store.get("nofacs") === "1" || innerWidth < 760) document.body.classList.add("nofacs");
  // TOC panel: open by default where text, sidenote margin and facsimile still fit beside it
  const tocOpen = (on) => {
    document.body.classList.toggle("tocopen", on);
    $("tocbtn").setAttribute("aria-pressed", on);
  };
  tocOpen(store.get("tocpanel") ? store.get("tocpanel") === "1" : innerWidth >= 1400);
  $("tocbtn").onclick = () => {
    const on = !document.body.classList.contains("tocopen");
    tocOpen(on);
    store.set("tocpanel", on ? "1" : "0");
    if (on) { S.spyCur = null; for (const x of document.querySelectorAll("#tocpanel .current")) x.classList.remove("current"); onScroll(); }
  };
  const theme = store.get("theme");
  if (theme) document.documentElement.dataset.theme = theme;
  $("themebtn").onclick = () => {
    const dark = document.documentElement.dataset.theme
      ? document.documentElement.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "light" : "dark";
    store.set("theme", document.documentElement.dataset.theme);
    if (S.mir) S.mir.viewer.store.dispatch(S.mir.M.updateConfig({ selectedTheme: dark ? "light" : "dark" }));
  };
  applyTextSettings();
  $("textbtn").onclick = (ev) => { ev.stopPropagation(); showPopover($("textbtn"), textPanel()); };
  $("mirclose").onclick = () => closeMirador();
  // resizable facsimile pane
  const div = $("divider"), view = $("view-read");
  const w = store.get("facsw");
  if (w) view.style.setProperty("--facs-w", w);
  div.onpointerdown = (e) => {
    div.setPointerCapture(e.pointerId);
    div.onpointermove = (ev) => {
      const r = view.getBoundingClientRect();
      const pct = Math.min(70, Math.max(20, ((r.right - ev.clientX) / r.width) * 100));
      view.style.setProperty("--facs-w", pct + "%");
    };
    div.onpointerup = () => { div.onpointermove = null; store.set("facsw", view.style.getPropertyValue("--facs-w")); };
  };
}

(async () => {
  try {
    S.vols = await (await fetch("data/volumes.json")).json();
  } catch {
    $("text").innerHTML = '<p class="loading">Kunde inte läsa data/volumes.json.</p>';
    return;
  }
  try {
    S.reg = await (await fetch("data/register.json")).json();
    for (const k of ["persons", "places"]) for (const e of S.reg[k]) S.entry[e.id] = { ...e, kind: k };
  } catch { /* no register yet: the name views stay empty */ }
  S.reg.lit = [];
  try {
    S.reg.lit = (await (await fetch("data/literature.json")).json()).map((w) => ({ ...w, name: litName(w),
      desc: [w.place, w.year].filter(Boolean).join(" ") }));
    for (const w of S.reg.lit) S.entry[w.id] = { ...w, kind: "lit" };
  } catch { /* no list of works yet: Litteratur stays empty, the citations open no card */ }
  try {
    S.release = await (await fetch("data/release.json")).json();
  } catch { /* a build without a release: no version on the Om page */ }
  try {
    S.mss = await (await fetch("data/manuscripts.json")).json();
  } catch { /* the manuscript cards show only what the TEI has */ }
  try {
    S.src = await (await fetch("data/sources.json")).json();
  } catch { /* Källor lists every citation under its repository, without shelfmarks */ }
  initUI();
  addEventListener("hashchange", route);
  await route();
})();
