// Grafici dei sondaggi, congiuntura, indirizzi delle viste e stampa.
// Uso: node contenuti.js CARTELLA (di norma la lancia esegui.js)
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");
const servi = require("./server");

(async () => {
  const dir = process.argv[2];
  const s = await servi(dir);
  const U = `http://localhost:${s.address().port}/`;
  const b = await chromium.launch();
  let ko = 0,
    n = 0;
  const ok = (m, c, x = "") => {
    n++;
    if (!c) ko++;
    if (!c || process.env.V) console.log((c ? "ok  " : "KO  ") + m + (x !== "" ? " → " + x : ""));
  };
  const H = JSON.parse(fs.readFileSync(path.join(dir, "dati/storico.json"))),
    P = JSON.parse(fs.readFileSync(path.join(dir, "dati/paesi.json"))),
    CG = JSON.parse(fs.readFileSync(path.join(dir, "dati/congiuntura.json")));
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
      const cx = await b.newContext({ viewport: { width: w, height: h }, colorScheme: t, hasTouch: w < 900 });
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
      const T = (q) => p.evaluate(q),
        H1 = () => T("location.hash"),
        over = () => T("document.documentElement.scrollWidth-innerWidth");
      const vista = () =>
        T(
          `['atlante','confronto','analisi'].find(v=>document.getElementById('v-'+v).getAttribute('aria-selected')==='true'||document.getElementById('v-'+v).getAttribute('aria-current')==='page'||document.getElementById('v-'+v).getAttribute('aria-pressed')==='true')`,
        );
      const chi = () => T(`[...document.querySelectorAll('.pc')].map(e=>e.innerText.trim()).join()`),
        paese = () => T(`document.getElementById('country-select').value`);
      try {
        await p.goto(U + "#IT", { waitUntil: "networkidle" });
        ok(N + "lingua", (await T("document.documentElement.lang")) === "it");
        for (const c of P) {
          await p.selectOption("#country-select", c.id);
          const x = H.find((y) => y.id === c.id);
          const r =
            await T(`(()=>{const b=document.getElementById('st-sec'),g=b.querySelector('#st-g svg');if(!g)return{t:b.innerText};const R=g.getBoundingClientRect(),e=[...g.querySelectorAll('text')].map(q=>[q.textContent,q.getBoundingClientRect()]),L=e.filter(q=>q[1].left>R.left+R.width*.4&&/\\d,\\d$/.test(q[0])).sort((a,b)=>a[1].top-b[1].top),A=e.filter(q=>q[1].top>R.bottom-28).sort((a,b)=>a[1].left-b[1].left);
  return{t:b.innerText,html:g.outerHTML.length,cattivi:/NaN|undefined|null|Infinity/.test(b.innerHTML),fuori:e.filter(q=>q[1].right>R.right+1||q[1].left<R.left-1||q[1].bottom>R.bottom+1).map(q=>q[0]),sopra:L.some((q,i)=>i&&q[1].top-L[i-1][1].top<13),assi:A.some((q,i)=>i&&q[1].left<A[i-1][1].right+3)&&A.map(q=>q[0]).join(),nl:L.length,et:L.map(q=>q[0].match(/[\\d]+,\\d$/)[0]),capi:[...b.querySelectorAll('#st-t thead th')].length-2,oggi:[...b.querySelector('#st-t tbody tr').querySelectorAll('td')].slice(1).map(q=>q.textContent),righe:b.querySelectorAll('#st-t tbody tr').length,linee:g.querySelectorAll('path.linea').length}})()`);
          const card = await T(`document.getElementById('panel').innerText`);
          ok(N + c.id + " nota dei sondaggi", card.includes("Sondaggi: " + c.pollNote) && !/PolitPro/i.test(card));
          if (!x) {
            ok(N + c.id + " senza andamento", /Non ancora disponibile/.test(r.t), r.t.slice(0, 80));
            continue;
          }
          ok(
            N + c.id + " andamento",
            !r.cattivi &&
              !r.fuori.length &&
              !r.sopra &&
              !r.assi &&
              r.nl === Math.min(7, Object.keys(x.v).length) &&
              r.righe === x.t.length + 1 &&
              r.linee >= 2,
            JSON.stringify({ ...r, t: 0 }),
          );
          const q = c.parties.filter((y) => x.v[y.n]),
            f = (v) => v.toFixed(1).replace(".", ","); // ogni partito con dati c'è, e l'ultimo punto è il valore della tabella
          ok(
            N + c.id + " andamento = tabella",
            r.capi === Object.keys(x.v).length &&
              q.length === r.capi &&
              r.oggi.join() === q.map((y) => f(y.s)).join() &&
              r.et.join() ===
                q
                  .map((y) => y.s)
                  .sort((a, b) => b - a)
                  .slice(0, 7)
                  .map(f)
                  .join(),
            JSON.stringify([r.capi, r.oggi, r.et, q.map((y) => y.s)]),
          );
          if ((await over()) > 0) ok(N + c.id + " largo", false, await over());
        }
        await p.selectOption("#country-select", "IT");
        await p.locator("#st-g").scrollIntoViewIfNeeded();
        await p.waitForTimeout(150);
        const bb = await p.locator("#st-g svg").boundingBox();
        await p.mouse.move(bb.x + bb.width * 0.4, bb.y + 100);
        await p.waitForTimeout(60);
        ok(
          N + "andamento: valori sotto il puntatore",
          await T(
            `[...document.querySelectorAll('#tipv')].some(e=>/sondaggi/.test(e.innerText)&&e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden')`,
          ),
          await T(`document.getElementById('tipv').innerText.slice(0,60)`),
        );
        await p.mouse.move(2, 2);
        ok(
          N + "nomi con apostrofo",
          await T(
            `(()=>{const g=document.getElementById('st-g'),s=document.getElementById('st-sec'),t=document.getElementById('tipv').innerText;return g.querySelector('svg').getAttribute('aria-label').includes("Fratelli d'Italia")&&t.includes("Fratelli d'Italia")&&!/&#|#39|&\\w/.test(s.innerText+t+s.querySelector('#st-t').textContent)&&[...g.querySelectorAll('text.nome')].some(e=>/^Fratelli d'I(talia|…) 27,6$/.test(e.textContent))})()`,
          ),
          await T(
            `JSON.stringify([document.getElementById('tipv').innerText.slice(0,90),[...document.querySelectorAll('#st-g text.nome')].map(e=>e.textContent)[0],document.querySelector('#st-g svg').getAttribute('aria-label').slice(0,110)])`,
          ),
        );
        // congiuntura nella scheda
        await p.click("[data-tab=eco]");
        const sb = p.locator("#panel button", { hasText: /^Congiuntura$/ });
        await sb.click();
        const it = CG.inf.v.IT.at(-1);
        ok(
          N + "scheda congiuntura",
          (await T(`document.getElementById('panel').innerText`)).includes(String(it).replace(".", ",")) &&
            !/NaN|undefined/.test(await T(`document.getElementById('panel').innerHTML`)) &&
            (await over()) <= 0,
        );
        for (const c of ["IS", "UK", "NO", "CH", "MT"]) {
          await p.selectOption("#country-select", c);
          const z = await T(`document.getElementById('panel').innerText`);
          ok(N + "scheda congiuntura " + c, !/NaN|undefined/.test(z) && /nflazione/.test(z));
        }
        for (const k of ["inf", "cre", "ren", "spr"]) {
          const se = await T(
            `(()=>{const s=[...document.querySelectorAll('select')].find(s=>[...s.options].some(o=>o.value==='${k}'));return s&&s.id})()`,
          );
          await p.selectOption("#" + se, k);
          const z = await T(`document.getElementById('maplegend').innerText`);
          ok(
            N + "mappa " + k,
            z.length > 5 && !/NaN|undefined/.test(z) && (await over()) <= 0,
            z.replace(/\\s+/g, " ").slice(0, 60),
          );
        }
        await p.selectOption("#country-select", "PL");
        await p.click("#vai-cong");
        await p.waitForTimeout(200);
        ok(N + "vai alla congiuntura", (await vista()) === "analisi" && /PL|Polonia/.test(await chi()), await H1());
        for (const k of ["cre", "ren", "spr", "inf"]) {
          await p.click(`[data-cong=${k}]`);
          const z = await T(`document.getElementById('s-cong').innerText`);
          const f = await T(
            `(()=>{const g=document.querySelector('#cg-g svg'),R=g.getBoundingClientRect();return[...g.querySelectorAll('text')].filter(q=>{const r=q.getBoundingClientRect();return r.right>R.right+1||r.left<R.left-1}).map(q=>q.textContent)})()`,
          );
          ok(
            N + "congiuntura " + k,
            !/NaN|undefined/.test(z) &&
              !f.length &&
              (await over()) <= 0 &&
              (await T(`document.querySelectorAll('#cg-r > *').length`)) >= 30,
            z.split("\n")[0] + " " + f,
          );
        }
        // indirizzi
        for (const [a, v, c] of [
          ["#confronto-IT-PL", "confronto", "IT|PL"],
          ["#analisi-FR-zz-PL-PL", "analisi", "FR|PL"],
          ["#confronto", "confronto", ""],
          ["#analisi", "analisi", ""],
          ["#de", "atlante", "DE"],
          ["#boh", "atlante", ""],
        ]) {
          const q = await cx.newPage();
          await q.goto(U + a, { waitUntil: "networkidle" });
          const r = await q.evaluate(
            `({v:document.getElementById('vista-confronto')&&!document.getElementById('vista-confronto').hidden?'confronto':!document.getElementById('vista-analisi').hidden?'analisi':'atlante',c:[...document.querySelectorAll('.pc')].map(e=>e.innerText.replace(/[×\\s]+/g,' ').trim()),s:document.getElementById('country-select').value})`,
          );
          const nomi = c ? c.split("|").map((k) => P.find((x) => x.id === k).name) : null;
          ok(
            N + "indirizzo " + a,
            r.v === v &&
              (v === "atlante"
                ? !c || r.s === c
                : !c || (r.c.length === 2 && nomi.every((m, i) => r.c[i].includes(m) || r.c[i].includes(c.split("|")[i])))),
            JSON.stringify(r),
          );
          await q.close();
        }
        // tasto indietro
        const z = await cx.newPage();
        await z.goto(U, { waitUntil: "networkidle" });
        const V = () =>
          z.evaluate(
            `[location.hash,document.getElementById('vista-confronto').hidden?(document.getElementById('vista-analisi').hidden?'atlante':'analisi'):'confronto',document.getElementById('country-select').value].join(' ')`,
          );
        const p0 = await V();
        await z.selectOption("#country-select", "DE");
        const p1 = await V();
        await z.click("#v-confronto");
        const p2 = await V();
        await z.click("#v-analisi");
        const p3 = await V();
        const g = [];
        for (let i = 0; i < 3; i++) {
          await z.goBack();
          await z.waitForTimeout(80);
          g.push(await V());
        }
        ok(
          N + "tasto indietro",
          g[0] === p2 && g[1] === p1 && g[2].split(" ").slice(-2).join() === p0.split(" ").slice(-2).join(),
          JSON.stringify([p0, p1, p2, p3, g]),
        );
        await z.close();
        await p.click("#v-confronto");
        await p.locator(".pc").last().click();
        const k0 = await H1();
        await p.click("#copia-link");
        await p.waitForTimeout(50);
        ok(
          N + "copia il link",
          (await T("window.__c")) === (await T("location.origin + location.pathname")) + k0 &&
            /copiato/.test(await T(`document.getElementById('link-m').textContent`)),
          await T("window.__c"),
        );
        // stampa
        await p.emulateMedia({ media: "print" });
        const st = await T(
          `({sf:getComputedStyle(document.body).backgroundColor,tx:getComputedStyle(document.body).color,btn:[...document.querySelectorAll('#copia-link')].some(e=>e.getClientRects().length)})`,
        );
        ok(
          N + "stampa chiara e senza pulsanti",
          !st.btn && /^rgb\(2[2-5]\d/.test(st.sf) && /^rgb\([0-5]?\d,/.test(st.tx),
          JSON.stringify(st),
        );
      } catch (e) {
        ok(N + "eccezione", false, e.message.slice(0, 300));
      }
      ok(N + "console", !E.length, E.slice(0, 3).join(" | "));
      const c3 = await b.newContext({ viewport: { width: w, height: h }, colorScheme: t });
      const y = await c3.newPage();
      const F = [];
      y.on("pageerror", (e) => F.push(e.message));
      await y.route("**/dati/storico.json", (r) => r.abort());
      await y.goto(U + "#IT", { waitUntil: "networkidle" });
      ok(
        N + "senza storico.json la pagina regge",
        !F.length &&
          (await y.evaluate(
            `document.querySelector('#panel h2').innerText==='Italia'&&!document.getElementById('st-sec').getClientRects().length`,
          )),
      );
      await c3.close();
    }),
  );
  console.log(n, "controlli, errori", ko);
  await b.close();
  s.close();
})();
