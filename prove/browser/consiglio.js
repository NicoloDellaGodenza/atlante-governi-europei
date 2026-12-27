// Vista «Consiglio UE»: esiti e indici di potere contro il calcolo indipendente in Python, poi i comandi.
// Uso: node consiglio.js CARTELLA [gruppi] (di norma la lancia esegui.js)
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");
const servi = require("./server");

(async () => {
  const dir = process.argv[2],
    A = JSON.parse(fs.readFileSync(__dirname + "/../attesi/consiglio.json"));
  let ko = 0,
    n = 0;
  const ok = (t, c, x) => {
    n++;
    if (!c) {
      ko++;
      if (ko < 25) console.log("KO ", t, x === undefined ? "" : JSON.stringify(x).slice(0, 400));
    }
  };
  const s = await servi(dir);
  const base = `http://localhost:${s.address().port}/`,
    b = await chromium.launch();
  const apri = async (o, hash, anno = 2026) => {
    const c = await b.newContext(o),
      p = await c.newPage();
    p.on("pageerror", (e) => ok("errore pagina " + e.message, false));
    p.on("console", (m) => m.type() === "error" && !/ERR_|Failed to load/.test(m.text()) && ok("console " + m.text(), false));
    await p.clock.setFixedTime(new Date(anno + "-02-03T10:00:00"));
    await p.addInitScript(() => {
      navigator.clipboard.writeText = async (t) => {
        window.__c = t;
      };
    });
    await p.goto(base + (hash ? "#" + hash : ""), { waitUntil: "networkidle" });
    return p;
  };
  const prove = [
    async () => {
      // 1. numeri
      for (const anno of [2026, 2027]) {
        const p = await apri({ viewport: { width: 1366, height: 900 } }, "consiglio", anno);
        ok("pesi " + anno, (await p.textContent("#co-pesi")).includes("Pesi di voto " + anno));
        const R = await p.evaluate(
          (A) => {
            const o = [];
            for (const x of A.voti) {
              co.regola = x.r;
              co.chi = x.chi;
              co.voti = x.v;
              const E = esitoCo(),
                T = spiegaCo(E).join(" "),
                N = (l) => l.map((c) => C[c].name);
              let t = true;
              if (x.ok && x.det.length && x.det.length < x.n && x.det.length < 15)
                t = N(x.det).every((m) => T.includes(m)) && T.includes("eterminant");
              else if (x.ok && !x.det.length) t = T.includes("almeno in " + x.k + ",");
              else if (!x.ok && x.uno.length)
                t = T.includes("Basterebbe") && (x.uno.length > 8 || N(x.uno).every((m) => T.includes(m)));
              else if (!x.ok) t = T.includes("altri " + x.k + " governi");
              o.push([E.ok === x.ok && E.L.s.length === x.n && Math.abs((E.p.s / E.S.tot) * 100 - x.p) < 1e-9, t, T]);
            }
            const q = A.pot.map((x) => {
              co.regola = x.r;
              co.chi = x.chi;
              const t0 = performance.now(),
                Z = potere();
              return [
                Math.max(...Object.keys(x.bz).map((c) => Math.max(Math.abs(Z.R[c].bz - x.bz[c]), Math.abs(Z.R[c].sh - x.sh[c])))),
                Math.abs(Z.caso - x.passa),
                Object.keys(Z.R).length === Object.keys(x.bz).length,
                performance.now() - t0,
              ];
            });
            return { o, q };
          },
          { voti: A.voti.filter((x) => x.anno === anno), pot: A.pot.filter((x) => x.anno === anno) },
        );
        R.o.forEach((x, i) => {
          ok("esito " + anno + " " + i, x[0]);
          ok("spiegazione " + anno + " " + i, x[1], [A.voti.filter((x) => x.anno === anno)[i], x[2]]);
        });
        R.q.forEach((x, i) => {
          ok("potere " + anno + " " + i, x[0] < 1e-9 && x[1] < 1e-9 && x[2], x);
        });
        console.log(
          "potere",
          anno,
          "scarto massimo",
          Math.max(...R.q.map((x) => x[0])).toExponential(1),
          "ms",
          Math.round(Math.max(...R.q.map((x) => x[3]))),
        );
        // famiglie: forza bruta indipendente
        const F = await p.evaluate(() => {
          co.regola = "qp";
          co.chi = "tutti";
          const w = pesiCo().p,
            T = Object.values(w).reduce((a, b) => a + b),
            pass = (l) => {
              const s = l.reduce((a, c) => a + w[c], 0);
              return (l.length >= 15 && s / T >= 0.65) || l.length >= 24;
            },
            K = [...new Set(Object.keys(w).map((c) => C[c].ruling.ep))],
            di = (k) => Object.keys(w).filter((c) => k.includes(C[c].ruling.ep)),
            o = [];
          for (let m = 0; m < 1 << K.length; m++) {
            const k = K.filter((_, i) => (m >> i) & 1);
            if (pass(di(k)) && k.every((x) => !pass(di(k.filter((y) => y !== x))))) o.push(k.sort().join("+"));
          }
          const Z = combinazioni();
          return [
            o.sort().join(" "),
            Z.R.map((r) => [...r.k].sort().join("+"))
              .sort()
              .join(" "),
            Z.blocca.join(),
            K.filter((x) => !pass(di(K.filter((y) => y !== x)))).join(),
          ];
        });
        ok("famiglie " + anno, F[0] === F[1] && F[2].split(",").sort().join() === F[3].split(",").sort().join(), F);
        await p.context().close();
      }
    },
    async () => {
      // 2. comandi
      const p = await apri({ viewport: { width: 1366, height: 900 } }, "");
      const T = (x) => p.evaluate(x),
        st = () =>
          T(
            `[document.querySelector('.co-v b').textContent,indirizzo(),location.hash,document.getElementById('co-scen').value,co.regola,co.chi].join('|')`,
          );
      await p.click("#v-consiglio");
      ok("apre", (await st()) === "La proposta passa|consiglio|#consiglio|f:PPE+SD+RE|qp|tutti", await st());
      ok("banco nascosto", await T(`document.getElementById('banco').hidden`));
      await p.click('.vt[data-paese="DE"]');
      ok(
        "clic Germania",
        (await T(`votoCo('DE')`)) === "n" && /non passa/.test(await st()) && /Governi 19\/27/.test(await p.textContent("#co-es")),
        await st(),
      );
      ok("fuoco resta", await T(`document.activeElement.dataset.paese==='DE'`));
      await p.keyboard.press("Enter");
      ok("astenuto", (await T(`votoCo('DE')`)) === "a" && /Astenuto · 1/.test(await p.textContent("#co-leg")));
      await p.click('.vt[data-paese="DE"]');
      ok("ritorno allo scenario", (await st()).includes("|#consiglio|f:PPE+SD+RE|"), await st());
      const m = await p.evaluate(() => {
        const e = document.querySelector('#co-map path[data-code="FR"]');
        e.scrollIntoView({ block: "center" });
        const r = e.getBoundingClientRect();
        return [r.x + r.width * 0.45, r.y + r.height * 0.45];
      });
      await p.waitForTimeout(120);
      await p.mouse.move(...m);
      ok(
        "riquadro mappa",
        /Francia\nA favore, 15,\d\d%\nSébastien/.test(await T(`document.getElementById('tipv').innerText`)),
        await T(`document.getElementById('tipv').innerText`),
      );
      await p.mouse.click(...m);
      ok("clic mappa", (await T(`votoCo('FR')`)) === "n");
      const h = await T("location.hash");
      ok("indirizzo", /^#consiglio-qp-tutti-/.test(h) && !h.split("-")[3].includes("FR"), h);
      await p.click("#co-link");
      ok("link", (await T("window.__c")).endsWith(h), await T("window.__c"));
      await p.click('[data-regola="un"]');
      ok(
        "unanimità",
        /non passa/.test(await st()) &&
          /Bloccano la proposta/.test(await p.textContent("#co-x")) &&
          /stesso modo/.test(await p.textContent("#po-t")) &&
          /indispensabile/.test(await p.textContent("#fa-t")),
      );
      await p.selectOption("#co-scen", "tutti");
      ok("unanimità passa", (await st()).startsWith("La proposta passa"));
      await p.click('.vt[data-paese="MT"]');
      ok("veto di Malta", /Blocca la proposta: Malta/.test(await p.textContent("#co-x")));
      await p.click('.vt[data-paese="MT"]');
      ok(
        "astensione",
        (await st()).startsWith("La proposta passa") && /non blocca: Malta/.test(await p.textContent("#co-x")),
        await p.textContent("#co-x"),
      );
      await p.selectOption("#co-chi", "euro");
      ok(
        "euro",
        (await T(`document.querySelectorAll('.vt:disabled').length`)) === 6 &&
          (await T(
            `document.querySelectorAll('#co-map path.country[data-v]').length+document.querySelectorAll('#co-map circle.dot[data-v]').length`,
          )) >= 21 &&
          /\/21/.test(await p.textContent("#co-es")),
      );
      for (const [v, no, a, g] of [
        ["natura", "FI HU IT NL PL SE", "BE", 20],
        ["mercosur", "AT FR HU IE PL", "BE", 21],
        ["clima", "CZ HU PL SK", "BE BG", 21],
      ]) {
        await p.selectOption("#co-scen", "v:" + v);
        const s = await st(),
          x = await p.textContent("#co-x");
        ok(
          "voto reale " + v,
          s.startsWith("La proposta passa") &&
            s.endsWith("qp|tutti") &&
            (await T(
              `'${no}'.split(' ').every(c=>votoCo(c)==='n')&&'${a}'.split(' ').every(c=>votoCo(c)==='a')&&esitoCo().L.s.length===${g}`,
            )) &&
            x.includes(g + " governi a favore"),
          [s, x],
        );
      }
      await p.selectOption("#co-scen", "v:natura");
      ok(
        "articoli",
        (await T(
          `JSON.stringify([ilPct(.13),ilPct(1.74),ilPct(8.2),ilPct(11),ilPct(13.2),ilPct(81.86),alPct(66.07),alPct(81.86),alPct(.5)])`,
        )) === '["lo 0,13%","l\'1,74%","l\'8,20%","l\'11,00%","il 13,20%","l\'81,86%","al 66,07%","all\'81,86%","allo 0,50%"]',
      );
      for (const [r, c] of [
        ["qp", "tutti"],
        ["qp", "euro"],
        ["rf", "tutti"],
        ["rf", "dkie"],
        ["un", "tutti"],
      ])
        for (let i = 0; i < 25; i++) {
          const t = await T(
            `(()=>{co.regola='${r}';co.chi='${c}';for(const k of tuttiCo())co.voti[k]='ssnsa'[Math.floor(Math.random()*5)];co.scen='';disegnaConsiglio();return document.getElementById('vista-consiglio').innerText})()`,
          );
          ok(
            "testo " + r + c,
            !/undefined|NaN|&#|\\bil (0,|1,|8,|11,|8\\d,)|\\bl'(0|2|3|4|5|6|7|9|10|12)|\\s\\.|  e |: \\./.test(t),
            t.match(/.{20}(undefined|NaN|&#|\bil (0,|1,|8,|11,|8\d,)|\bl'(0|2|3|4|5|6|7|9|10|12)|\s\.|  e |: \.).{20}/),
          );
        }
      await p.selectOption("#co-chi", "tutti");
      await p.click('[data-regola="qp"]');
      await p.selectOption("#co-scen", "v:natura");
      ok("Austria determinante", /Austria/.test((await p.textContent("#co-x")).split("cade")[0]));
      for (const g of ["fond", "nord", "med", "v4"]) {
        await p.selectOption("#co-scen", "g:" + g);
        ok("gruppo " + g, /non passa/.test(await st()));
      }
      await p.click('[data-fam="PPE"][data-voto="s"]');
      ok("famiglia intera", await T(`tuttiCo().filter(c=>famCo(c)==='PPE').every(c=>votoCo(c)==='s')`));
      const k = await p.$$("[data-prova]");
      for (let i = 0; i < k.length; i++) {
        await (await p.$$("[data-prova]"))[i].click();
        ok("prova " + i, (await st()).startsWith("La proposta passa"), await st());
      }
      await p.click('[data-pot="sh"]');
      ok("Shapley", /Germania: 18,\d% degli abitanti, 17,\d%/.test(await p.textContent("#po-t")), await p.textContent("#po-t"));
      await p.click("#po-csv");
      ok("csv", (await T("window.__c")).split("\n").length === 28 && !/undefined|NaN|&#/.test(await T("window.__c")));
      // link, indietro, ricaricamento, valori sbagliati
      const u = await apri({ viewport: { width: 1366, height: 900 } }, "consiglio-rf-euro-DE.FR.IT-BE");
      ok(
        "link aperto",
        await u.evaluate(
          `vista==='consiglio'&&co.regola==='rf'&&co.chi==='euro'&&votoCo('IT')==='s'&&votoCo('BE')==='a'&&votoCo('ES')==='n'&&location.hash==='#consiglio-rf-euro-DE.FR.IT-BE'`,
        ),
      );
      await u.reload({ waitUntil: "networkidle" });
      ok("ricaricato", await u.evaluate(`co.regola==='rf'&&votoCo('FR')==='s'`));
      await u.click("#v-analisi");
      await u.waitForTimeout(150);
      await u.goBack();
      await u.waitForTimeout(150);
      ok("indietro", await u.evaluate(`vista==='consiglio'&&co.regola==='rf'&&votoCo('BE')==='a'`));
      for (const x of ["consiglio-xx-yy-ZZ.<b>", "consiglio-qp", "consiglio-un-euro-0", "CONSIGLIO-QP-TUTTI-it.fr"]) {
        const w = await apri({ viewport: { width: 390, height: 800 } }, x);
        ok(
          "indirizzo strano " + x,
          await w.evaluate(
            `vista==='consiglio'&&!!document.querySelector('.co-v b')&&!/undefined|NaN/.test(document.getElementById('vista-consiglio').innerText)`,
          ),
        );
        await w.context().close();
      }
      const w = await apri({ viewport: { width: 1366, height: 900 } }, "HU");
      ok("scheda", /2,1\d% della popolazione UE/.test(await w.textContent(".co-lk")));
      await w.click("#vai-consiglio");
      ok("dalla scheda", await w.evaluate(`vista==='consiglio'&&location.hash==='#consiglio'`));
      await w.goBack();
      await w.waitForTimeout(150);
      ok("ritorno alla scheda", await w.evaluate(`vista==='atlante'&&sel==='HU'`));
      for (const c of ["UK", "CH", "NO", "IS"]) {
        await w.evaluate(`select('${c}')`);
        ok("fuori UE " + c, !(await w.$("#vai-consiglio")));
      }
    },
    async () => {
      // 3. aspetto: larghezze, temi, misure al tocco, contrasto, frasi
      for (const [w, h, t] of [
        [1366, 900, "light"],
        [1366, 900, "dark"],
        [1024, 768, "light"],
        [820, 1100, "dark"],
        [390, 844, "light"],
        [390, 844, "dark"],
        [360, 780, "light"],
        [320, 640, "light"],
      ])
        for (const hs of ["consiglio", "consiglio-qp-tutti-DE.FR.IT.ES.PL-BE.BG.CY", "consiglio-un-dkie-0"]) {
          const p = await apri({ viewport: { width: w, height: h }, colorScheme: t, hasTouch: w < 900 }, hs),
            N = `${w}/${t} ${hs.slice(0, 14)} `;
          const r = await p.evaluate(() => {
            const V = document.getElementById("vista-consiglio"),
              o = {
                over: document.documentElement.scrollWidth - innerWidth,
                fuori: [],
                taglia: [],
                piccoli: [],
                basso: [],
                lunghe: [],
              };
            const L = (c) => {
                c /= 255;
                return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
              },
              lum = (a) => 0.2126 * L(a[0]) + 0.7152 * L(a[1]) + 0.0722 * L(a[2]);
            const cv = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
            const rgb = (c) => {
              cv.clearRect(0, 0, 1, 1);
              cv.fillStyle = c;
              cv.fillRect(0, 0, 1, 1);
              const d = cv.getImageData(0, 0, 1, 1).data;
              return [d[0], d[1], d[2], d[3] / 255];
            };
            const fondo = (e) => {
              const S = [];
              for (let x = e; x; x = x.parentElement) {
                const c = rgb(getComputedStyle(x).backgroundColor);
                if (c[3] > 0) {
                  S.push(c);
                  if (c[3] === 1) break;
                }
              }
              let b = [255, 255, 255];
              for (const c of S.reverse()) b = b.map((v, i) => v * (1 - c[3]) + c[i] * c[3]);
              return b;
            };
            for (const e of V.querySelectorAll("*")) {
              if (!e.getClientRects().length || e.closest("svg") || e.closest(".nasc,.fam thead")) continue;
              const q = e.getBoundingClientRect(),
                card = e.closest(".card");
              if (card && q.width) {
                const k = card.getBoundingClientRect();
                if (q.right > k.right + 1 || q.left < k.left - 1) o.fuori.push(e.className + " " + e.textContent.slice(0, 20));
              }
              if (["BUTTON", "SELECT"].includes(e.tagName) && q.height < (e.classList.contains("lk") ? 32 : 36))
                o.piccoli.push(e.textContent.slice(0, 20) + q.height);
              const tx = [...e.childNodes].some((c) => c.nodeType === 3 && c.textContent.trim());
              if (tx) {
                if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== "inline" && e.clientWidth)
                  o.taglia.push(e.textContent.slice(0, 30));
                const a = lum(rgb(getComputedStyle(e).color)),
                  z = lum(fondo(e)),
                  k = (Math.max(a, z) + 0.05) / (Math.min(a, z) + 0.05);
                if (k < 4.5) o.basso.push([e.textContent.slice(0, 24), k.toFixed(2)]);
                if (parseFloat(getComputedStyle(e).fontSize) < 13) o.basso.push(["corpo", e.textContent.slice(0, 20)]);
              }
            }
            for (const e of V.querySelectorAll(".vt")) {
              const k = [...e.querySelectorAll("b,em,small span")].map((x) => x.getBoundingClientRect()).filter((x) => x.width);
              for (let i = 0; i < k.length; i++)
                for (let j = 0; j < i; j++)
                  if (
                    k[i].left < k[j].right - 1 &&
                    k[j].left < k[i].right - 1 &&
                    k[i].top < k[j].bottom - 3 &&
                    k[j].top < k[i].bottom - 3
                  )
                    o.taglia.push("sovrapposti " + e.textContent);
            }
            for (const e of V.querySelectorAll("p,h2,h3"))
              for (const f of e.innerText.split(/(?<=[.!?])\s+(?=[A-ZÈ])/)) {
                const m = (f.match(/\d+(?:[.,]\d+)*|[\p{L}]+/gu) || []).length;
                if (m > 30) o.lunghe.push(m + " " + f.slice(0, 80));
              }
            const lb = [...document.querySelectorAll("#co-map .lbl[data-v]")].map((e) => [
              e.dataset.code,
              e.getBoundingClientRect(),
            ]);
            o.sigle = [];
            for (let i = 0; i < lb.length; i++)
              for (let j = 0; j < i; j++) {
                const a = lb[i][1],
                  b = lb[j][1];
                if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 3 && b.top < a.bottom - 3)
                  o.sigle.push(lb[i][0] + lb[j][0]);
              }
            const lm = document.querySelector("#co-map .lbl[data-v]:not(.out)"),
              fm = document.querySelector(`#co-map path[data-code="${lm.dataset.code}"]`);
            o.mappa = ["s", "n", "a"].map((v) => {
              const x = document.querySelector(`#co-map .lbl[data-v="${v}"]:not(.out)`);
              if (!x) return 9;
              const f = document.querySelector(`#co-map path[data-code="${x.dataset.code}"]`),
                a = lum(rgb(getComputedStyle(x).fill)),
                z = lum(rgb(getComputedStyle(f).fill));
              return +((Math.max(a, z) + 0.05) / (Math.min(a, z) + 0.05)).toFixed(2);
            });
            return o;
          });
          ok(N + "larghezza", r.over <= 0, r.over);
          for (const k of ["fuori", "taglia", "piccoli", "basso", "lunghe", ...(w > 320 ? ["sigle"] : [])])
            ok(N + k, !r[k].length, r[k].slice(0, 6));
          ok(
            N + "sigle leggibili",
            r.mappa.every((x) => x >= 4.5),
            r.mappa,
          );
          await p.evaluate(`document.getElementById('co-pae').scrollIntoView()`);
          await p.waitForTimeout(60);
          const f = await p.evaluate(
            `(()=>{const r=document.getElementById('co-es').getBoundingClientRect();return[r.top,r.height,innerHeight]})()`,
          );
          ok(N + "fascia fissa", f[0] >= -1 && f[0] < 8 && f[1] < f[2] * 0.2, f);
          if (w < 900) {
            const c = await p.evaluate(() => {
              const e = document.querySelector(".vt:not(:disabled)");
              e.scrollIntoView({ block: "center" });
              const r = e.getBoundingClientRect();
              return [r.x + r.width / 2, r.y + r.height / 2, e.dataset.paese, votoCo(e.dataset.paese), scrollY];
            });
            await p.touchscreen.tap(c[0], c[1]);
            await p.waitForTimeout(60);
            const d = await p.evaluate(`[votoCo('${c[2]}'),scrollY]`);
            ok(N + "tocco", d[0] !== c[3] && Math.abs(d[1] - c[4]) < 40, [c, d]);
          }
          await p.context().close();
        }
    },
  ];
  const sc = process.argv[3];
  await Promise.all(
    prove
      .filter((_, i) => !sc || sc.includes(i + 1))
      .map((f) => f().catch((e) => ok("ECCEZIONE " + e.message.slice(0, 300), false))),
  );
  console.log(n, "controlli, errori", ko);
  await b.close();
  s.close();
  process.exit(ko ? 1 : 0);
})();
