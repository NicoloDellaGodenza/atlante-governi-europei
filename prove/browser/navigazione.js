// Navigazione: mappa, schede, confronto, analisi, tastiera, tocco e larghezze di schermo.
// Uso: node navigazione.js CARTELLA (di norma la lancia esegui.js)
const { chromium } = require("playwright");
const servi = require("./server");

(async () => {
  const dir = process.argv[2];
  const s = await servi(dir);
  const U = `http://localhost:${s.address().port}/`;
  const b = await chromium.launch();
  let ko = 0;
  const ok = (n, c, x = "") => {
    if (!c) ko++;
    console.log((c ? "ok  " : "KO  ") + n + (x !== "" ? " → " + x : ""));
  };
  await Promise.all(
    [
      [1366, 900, "light"],
      [1366, 900, "dark"],
      [390, 844, "light"],
      [390, 844, "dark"],
      [360, 780, "light"],
      [820, 1100, "light"],
    ].map(async ([w, h, t]) => {
      const N = `${w}/${t} `;
      const cx = await b.newContext({
        viewport: { width: w, height: h },
        colorScheme: t,
        hasTouch: w < 900,
        permissions: ["clipboard-read", "clipboard-write"],
      });
      const p = await cx.newPage();
      p.setDefaultTimeout(4000);
      const E = [];
      await p.addInitScript(() => {
        navigator.clipboard.writeText = async (t) => {
          window.__c = t;
        };
      });
      p.on("console", (m) => ["error", "warning"].includes(m.type()) && E.push(m.text()));
      p.on("pageerror", (e) => E.push(e.message));
      const over = () => p.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      const T = (q) => p.evaluate(q);
      try {
        await p.goto(U + "#IT", { waitUntil: "networkidle" });
        const md = () =>
            T(`['ep','party','eco'].find(m=>document.getElementById('mode-'+m).getAttribute('aria-pressed')==='true')`),
          tit = () => T(`document.querySelector('#panel h2').innerText`);
        ok(
          N + "si apre sui gruppi europei",
          (await md()) === "ep",
          await T(`document.querySelectorAll('#maplegend .it').length+' voci in legenda'`),
        );
        await p.click("[data-tab=eco]");
        const e1 = await md();
        await p.click("[data-tab=pol]");
        const e2 = await md();
        await p.click("#mode-party");
        await p.click("[data-tab=vita]");
        await p.click("[data-tab=pol]");
        ok(N + "la mappa torna alla vista politica scelta", e1 === "eco" && e2 === "ep" && (await md()) === "party");
        await p.click("#mode-ep");
        ok(
          N + "scheda senza scorrimento interno",
          await T(
            `(()=>{const e=document.getElementById('panel');return e.scrollHeight<=e.clientHeight+1&&getComputedStyle(e).overflowY==='visible'})()`,
          ),
        );
        await T(`window.scrollTo(0,document.getElementById('panel').getBoundingClientRect().bottom+scrollY-600)`);
        await p.waitForTimeout(80);
        await p.click("[data-tab=eco]");
        await p.waitForTimeout(80);
        const st = await T(
          `(()=>{const l=document.querySelector('#panel .tabs');return Math.round(l.nextElementSibling.getBoundingClientRect().top-l.getBoundingClientRect().bottom)})()`,
        );
        ok(N + "nuova sezione dall'inizio", st >= -1, st);
        await p.click("[data-tab=pol]");
        await T(`window.scrollTo(0,document.getElementById('panel').getBoundingClientRect().bottom+scrollY-600)`);
        await p.waitForTimeout(80);
        if (w > 980) {
          const v = await T(
            `(()=>{const r=document.getElementById('mapcard').getBoundingClientRect();return Math.round(r.bottom)-innerHeight})()`,
          );
          await p.locator("#map path.country[data-code=PL]").click();
          await p.waitForTimeout(150);
          const y = await T(`Math.round(document.getElementById('panel').getBoundingClientRect().top)`);
          ok(
            N + "mappa sempre visibile, scheda dall'inizio",
            (await tit()) === "Polonia" && y >= 0 && y < 700,
            "fondo mappa " + v + ", scheda a " + y,
          );
        } else {
          await T(`window.scrollTo(0,0)`);
          await p.selectOption("#country-select", "PL");
          await p.waitForTimeout(900);
          const y = await T(`Math.round(document.getElementById('panel').getBoundingClientRect().top)`);
          ok(N + "dal menù alla scheda", (await tit()) === "Polonia" && Math.abs(y) < 40, y);
          await p.emulateMedia({ reducedMotion: "reduce", colorScheme: t });
          for (const [c, q] of [
            ["MT", "Malta"],
            ["LU", "Lussemburgo"],
            ["CY", "Cipro"],
            ["BE", "Belgio"],
            ["SI", "Slovenia"],
            ["DE", "Germania"],
          ]) {
            await T(`document.getElementById('map').scrollIntoView({behavior:'instant',block:'center'})`);
            await p.waitForTimeout(60);
            const z = await T(
              `(()=>{const m=document.getElementById('map'),k=m.getScreenCTM(),[x,y]=GEO.centroids['${c}'];return [x*k.a+k.e,y*k.d+k.f]})()`,
            );
            const d = "MT CY".includes(c) ? 8 : 0;
            await p.touchscreen.tap(z[0] + d, z[1]);
            await p.waitForTimeout(120);
            ok(N + "tocco su " + q, (await tit()) === q, await tit());
          }
          await p.emulateMedia({ reducedMotion: "no-preference", colorScheme: t });
        }
        await p.goto(U + "#IT");
        await p.waitForTimeout(100);
        for (const k of ["eco", "vita", "pol", "vita"]) {
          await p.click(`[data-tab=${k}]`);
          ok(
            N + "scheda " + k,
            (await T(`document.querySelector('[data-tab=${k}]').getAttribute('aria-selected')==='true'`)) && (await over()) <= 0,
          );
        }
        for (const c of ["UK", "IS", "CH", "NO", "BG", "LU", "CY"]) {
          await p.goto(U + "#" + c);
          await p.waitForTimeout(80);
          const x = await T(`document.getElementById('panel').innerText`);
          if (/undefined|NaN|null/.test(x)) ok(N + c + " testo", false, x.match(/.{30}(undefined|NaN|null).{20}/s));
        }
        ok(N + "schede 7 paesi", true);
        await p.click("#mode-eco");
        const sel = await T(`[...document.querySelectorAll('select')].map(s=>[s.id,s.options.length])`);
        const ind = await T(
          `(()=>{const s=[...document.querySelectorAll('select')].find(s=>s.querySelector('optgroup'));const o=[];for(const x of s.options){s.value=x.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(/undefined|NaN/.test(document.body.innerText))o.push(x.value)}return [s.options.length,o]})()`,
        );
        ok(N + "indicatori mappa", ind[1].length === 0, JSON.stringify(ind));
        await p.click("#vai-confronto").catch(() => {});
        ok(N + "vai al confronto", await T(`/^#confronto(-[A-Z]{2}){1,4}$/.test(location.hash)`), await T("location.hash"));
        await p.waitForTimeout(150);
        ok(N + "overflow confronto", (await over()) <= 0);
        {
          const st = () =>
              T(
                `[...document.querySelectorAll('.piega')].map(b=>{const c=document.getElementById(b.getAttribute('aria-controls'));return (b.getAttribute('aria-expanded')==='true')+'/'+(c.getBoundingClientRect().height>40&&!c.hidden)}).join()`,
              ),
            alt = () => T("document.documentElement.scrollHeight");
          const tel = w <= 600,
            x4 = (v) =>
              Array(4)
                .fill(v + "/" + v)
                .join();
          ok(N + "sezioni all'apertura", (await st()) === x4(!tel), (tel ? "chiuse " : "aperte ") + (await alt()) + " px");
          if (tel) {
            ok(
              N + "titoli leggibili da chiuse",
              await T(`[...document.querySelectorAll('.piega span')].every(s=>s.innerText.length>15)`),
            );
            await p.locator(".lk[data-vai=s-carrello]").click();
            await p.waitForTimeout(900);
            ok(N + "il rimando apre la sezione", (await st()) === "false/false,false/false,true/true,false/false", await st());
            const y = await T(
              `document.getElementById('s-carrello').getBoundingClientRect().top-document.querySelector('.pick').getBoundingClientRect().bottom`,
            );
            ok(N + "il rimando porta al titolo", y >= -1 && y < 60, y.toFixed(0));
          }
          await p.locator("[data-piega=s-dati]").focus();
          const p0 = await st();
          await p.keyboard.press("Enter");
          const p1 = await st();
          await p.keyboard.press("Space");
          ok(
            N + "apre e chiude da tastiera",
            p0 !== p1 && p0 === (await st()) && (await T(`document.activeElement.dataset.piega==='s-dati'`)),
          );
          while ((await st()) !== x4(true)) {
            await p.click("#piega-tutte");
            if (!(await T(`[...document.querySelectorAll('.piega')].some(b=>b.getAttribute('aria-expanded')==='true')`)))
              await p.click("#piega-tutte");
          }
          ok(
            N + "apri tutte",
            (await T(`document.getElementById('piega-tutte').innerText`)) === "Chiudi tutte le sezioni",
            (await alt()) + " px",
          );
          await p.click("#piega-tutte");
          ok(N + "chiudi tutte", (await st()) === x4(false), (await alt()) + " px");
          // chiudendo una sezione lunga da metà, il titolo resta in vista
          await p.click("[data-piega=s-carrello]");
          await p.reload({ waitUntil: "networkidle" });
          ok(N + "sezioni ricordate", (await st()) === "false/false,false/false,true/true,false/false", await st());
          await T(`document.getElementById('s-carrello').scrollIntoView();scrollBy(0,400)`);
          await T(`document.querySelector('[data-piega=s-carrello]').click()`);
          await p.waitForTimeout(80);
          const q = await T(
            `(()=>{const r=document.querySelector('[data-piega=s-carrello]').getBoundingClientRect();return [r.top,innerHeight-r.bottom]})()`,
          );
          ok(N + "titolo in vista dopo la chiusura", q[0] >= 40 && q[1] >= 0, q.map(Math.round).join("/"));
          ok(
            N + "pulsanti nascosti fuori dal tab",
            await T(
              `(()=>{const b=document.querySelector('#s-carrello [data-car]');b.focus();return document.activeElement!==b})()`,
            ),
          );
          await T(`document.getElementById('c-s-carrello').dispatchEvent(new Event('beforematch',{bubbles:true}))`);
          ok(N + "la ricerca apre la sezione", (await st()).split(",")[2] === "true/true");
          await p.click("#piega-tutte");
          ok(N + "aperte e nel bordo", (await st()) === x4(true) && (await over()) <= 0);
          ok(N + "titoli h2 delle sezioni", (await T(`[...document.querySelectorAll('#vista-confronto h2')].length`)) === 5);
        }
        const ch = await T(`document.querySelectorAll('.pc').length`);
        while ((await T(`document.querySelectorAll('.pc').length`)) > 1) await p.locator(".pc").last().click();
        ok(N + "togli paesi", (await T(`document.querySelectorAll('.pc').length`)) === 1, "da " + ch);
        ok(N + "testo con 1 paese", !(await T(`/undefined|NaN/.test(document.body.innerText)`)) && (await over()) <= 0);
        for (const c of ["UK", "IS", "CH", "PL"])
          await T(
            `(()=>{const s=document.getElementById('add-select');if(s.hidden)return;s.value='${c}';s.dispatchEvent(new Event('change',{bubbles:true}))})()`,
          );
        const n4 = await T(`document.querySelectorAll('.pc').length`);
        ok(N + "massimo 4", n4 === 4 && (await T(`document.getElementById('add-select').hidden`)), n4);
        ok(N + "testo con UK/IS", !(await T(`/undefined|NaN/.test(document.body.innerText)`)) && (await over()) <= 0);
        const prima = await T(`document.getElementById('idx-r').innerText.slice(0,400)`);
        if (!(await T(`document.getElementById('pesi-d').open`))) await p.click("#pesi-d > summary");
        await T(
          `(()=>{const r=document.querySelectorAll('.pesi input[type=range]');r.forEach((x,i)=>{x.value=i==3?3:0;x.dispatchEvent(new Event('input',{bubbles:true}));x.dispatchEvent(new Event('change',{bubbles:true}))})})()`,
        );
        const dopo = await T(`document.getElementById('idx-r').innerText.slice(0,400)`);
        ok(N + "cursori cambiano la classifica", prima !== dopo);
        await T(
          `document.querySelectorAll('.pesi input[type=range]').forEach(x=>{x.value=0;x.dispatchEvent(new Event('input',{bubbles:true}));x.dispatchEvent(new Event('change',{bubbles:true}))})`,
        );
        ok(
          N + "pesi tutti a zero",
          !(await T(`/undefined|NaN|Infinity/.test(document.body.innerText)`)),
          await T(`document.querySelector('#s-indice h2').innerText`),
        );
        await p.locator("#s-indice button", { hasText: "Pesi uguali" }).click();
        ok(N + "ritorno a pesi uguali", prima === (await T(`document.getElementById('idx-r').innerText.slice(0,400)`)));
        for (const x of ["Reddito mediano", "Salario minimo lordo", "Stipendio netto medio"]) {
          await p.locator("#s-stipendi button", { hasText: x }).first().click();
          ok(
            N + "stipendi: " + x,
            (await over()) <= 0 && !(await T(`/undefined|NaN/.test(document.getElementById('s-stipendi').innerText)`)),
            await T(`document.querySelector('#s-stipendi h2').innerText.replace(/\\s+/g,' ')`),
          );
        }
        for (const x of ["Costo in euro", "Peso sul reddito"])
          await p.locator("#s-carrello button", { hasText: x }).first().click();
        const th = p.locator("#s-dati .th");
        const nt = await th.count();
        const r1 = async () => T(`document.querySelectorAll('#s-dati tbody tr')[1].innerText.split('\\t')[0]`);
        await th.nth(2).click();
        const a = await r1();
        await th.nth(2).click();
        const c = await r1();
        ok(N + "ordina tabella", a !== c, `${nt} colonne, ${a}/${c}`);
        await p.locator("button", { hasText: "Copia i dati in CSV" }).click();
        await p.waitForTimeout(80);
        const cs = await T(`window.__c`);
        const L = cs.trim().split("\n");
        ok(
          N + "CSV",
          L.length >= 33 && new Set(L.map((l) => (l.match(/,(?=(?:[^"]*"[^"]*")*[^"]*$)/g) || []).length)).size === 1,
          L.length + " righe; " + L[0].slice(0, 90),
        );
        await T(`window.scrollTo(0,1800)`);
        await p.waitForTimeout(60);
        const y = await T(`document.querySelector('.pick').getBoundingClientRect().top`);
        ok(N + "selettore fisso", Math.abs(y) < 2, y);
        const pc = await T(`[...document.querySelectorAll('.pc')].at(-1).getBoundingClientRect().right-innerWidth`);
        ok(N + "quarto paese visibile", pc <= 0, pc.toFixed(0));
        await p.reload({ waitUntil: "networkidle" });
        ok(N + "scelta ricordata", (await T(`document.querySelectorAll('.pc').length`)) === 4);
        const BAD = `/undefined|NaN|Infinity|null/.test(document.getElementById('banco').innerText)`;
        await p.click("#v-analisi");
        await p.waitForSelector("#s-voto:not([hidden])");
        await p.waitForTimeout(150);
        ok(
          N + "analisi: si apre",
          (await T(`/^#analisi(-[A-Z]{2}){0,4}$/.test(location.hash)`)) && (await over()) <= 0 && !(await T(BAD)),
        );
        for (const x of ["gdp", "pli", "aic"]) {
          await p.click(`[data-serie=${x}]`);
          ok(
            N + "serie " + x,
            (await over()) <= 0 && !(await T(BAD)),
            await T(`document.querySelector('#te-t').innerText.replace(/\\s+/g,' ')`),
          );
        }
        await p.locator("#te-g svg").scrollIntoViewIfNeeded();
        await p.waitForTimeout(200);
        const bx = await p.locator("#te-g svg").boundingBox();
        if (w > 900) {
          await p.mouse.move(bx.x + bx.width / 2, bx.y + 100);
          ok(
            N + "cursore sul grafico",
            await T(`!document.getElementById('tipv').hidden&&/20\\d\\d/.test(document.getElementById('tipv').innerText)`),
            (await T(`document.getElementById('tipv').innerText`)).replace(/\n/g, " | "),
          );
        }
        for (const x of ["pil", "pov", "dis", "vit", "red"]) {
          await p.click(`[data-reg=${x}]`);
          ok(
            N + "regioni " + x,
            (await over()) <= 0 && !(await T(BAD)),
            await T(`document.querySelector('#re-t').innerText.replace(/\\s+/g,' ')`),
          );
        }
        for (const x of ["DE", "RO", "SI", "IT"]) {
          await p.click(`#re-r [data-paese=${x}]`);
          ok(
            N + "regioni di " + x,
            (await T(`document.getElementById('re-dt').innerText.length>5`)) && (await over()) <= 0,
            await T(
              `document.getElementById('re-dt').innerText+' righe '+document.querySelectorAll('#re-d .rg').length+' tasto '+!document.getElementById('re-tutte').hidden`,
            ),
          );
        }
        if (w < 900) {
          await p.locator("#re-g svg").scrollIntoViewIfNeeded();
          const m = await p.locator("#re-g svg").boundingBox();
          await p.touchscreen.tap(m.x + m.width * 0.5, m.y + m.height * 0.62);
          await p.waitForTimeout(80);
          ok(
            N + "tocco su una regione",
            await T(`!document.getElementById('tipv').hidden`),
            (await T(`document.getElementById('tipv').innerText`)).split("\n")[0],
          );
          await p.click("#re-r [data-paese=IT]");
        }
        for (const y of ["gov", "vari", "destra", "sinistra"])
          for (const x of await T(`Object.keys(VX)`)) {
            await T(`(()=>{vx='${x}';vy='${y}';disegnaVoto()})()`);
            const nm = await T(
              `(()=>{const q=new Set(coppie('${x}','${y}').map(z=>z[2]));return cmp.filter(c=>q.has(c)).length===document.querySelectorAll('#vo-g text.nome').length})()`,
            );
            if ((await T(BAD)) || (await over()) > 0 || !nm)
              ok(N + "voto " + x + "×" + y + (nm ? "" : " (nome mancante)"), false);
          }
        ok(N + "52 coppie disegnate", true);
        ok(
          N + "numeri dentro le celle",
          await T(
            `[...document.querySelectorAll('.mat button')].every(b=>{const g=document.createRange();g.selectNodeContents(b);const r=g.getBoundingClientRect(),q=b.getBoundingClientRect();return r.left>=q.left-.5&&r.right<=q.right+.5})`,
          ),
        );
        await p.selectOption("#vo-x", "aic");
        await p.selectOption("#vo-y", "sinistra");
        ok(
          N + "voto da menù",
          await T(`document.querySelectorAll('#vo-g .pt').length===27`),
          await T(`document.querySelector('#vo-t').innerText.replace(/\\s+/g,' ')`),
        );
        await p.click("[data-vx=lex][data-vy=sinistra]");
        ok(
          N + "voto da tabella",
          await T(
            `document.getElementById('vo-x').value==='lex'&&document.querySelector('[data-vx=lex][data-vy=sinistra]').getAttribute('aria-pressed')==='true'`,
          ),
        );
        for (const [q, min] of [
          ["serie", 352],
          ["regioni", 255],
          ["voto", 31],
        ]) {
          await p.click(`[data-csv=${q}]`);
          await p.waitForTimeout(60);
          const z = (await T(`window.__c`)).split("\n");
          ok(
            N + "CSV " + q,
            z.length - 1 >= min &&
              new Set(z.map((l) => (l.match(/,(?=(?:[^"]*"[^"]*")*[^"]*$)/g) || []).length)).size === 1 &&
              !/undefined|NaN/.test(z.join()),
            z.length - 1 + " righe",
          );
        }
        await p.locator(".pc").first().click();
        ok(N + "analisi con 3 paesi", (await over()) <= 0 && !(await T(BAD)));
        while ((await T(`document.querySelectorAll('.pc').length`)) > 0) await p.locator(".pc").last().click();
        ok(N + "analisi senza paesi", (await over()) <= 0 && !(await T(BAD)));
        await T(
          `(()=>{const s=document.getElementById('add-select');s.value='IT';s.dispatchEvent(new Event('change',{bubbles:true}))})()`,
        );
        await p.goto(U + "#FR");
        await p.waitForTimeout(100);
        ok(
          N + "dal confronto a #FR",
          await T(
            `document.getElementById('panel').innerText.includes('Francia')&&document.getElementById('panel').offsetHeight>0`,
          ),
        );
      } catch (e) {
        ko++;
        console.log("KO  " + N + e.message.split("\n").slice(0, 3).join(" "));
      }
      ok(N + "console", E.length === 0, E.slice(0, 2).join("|"));
      await cx.close();
    }),
  );
  console.log("ERRORI", ko);
  await b.close();
  s.close();
})();
