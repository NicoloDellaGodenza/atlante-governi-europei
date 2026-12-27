// Vista «Casa e giovani»: ogni numero contro il calcolo indipendente in Python, poi testi, comandi e aspetto.
// Uso: node casa.js CARTELLA [gruppi] (di norma la lancia esegui.js)
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");
const servi = require("./server");

(async () => {
  const dir = process.argv[2],
    A = JSON.parse(fs.readFileSync(__dirname + "/../attesi/casa.json"));
  let ko = 0,
    n = 0;
  const ok = (t, c, x) => {
    n++;
    if (!c) {
      ko++;
      if (ko < 30) console.log("KO ", t, x === undefined ? "" : JSON.stringify(x).slice(0, 330));
    }
  };
  const s = await servi(dir);
  const base = `http://localhost:${s.address().port}/`,
    b = await chromium.launch();
  const apri = async (o, hash, prima) => {
    const c = await b.newContext(o),
      p = await c.newPage();
    p.on("pageerror", (e) => ok("errore pagina " + e.message, false));
    p.on("console", (m) => m.type() === "error" && !/ERR_|Failed to load/.test(m.text()) && ok("console " + m.text(), false));
    await p.addInitScript(() => {
      navigator.clipboard.writeText = async (t) => {
        window.__c = t;
      };
    });
    if (prima) await p.addInitScript(prima);
    await p.goto(base + (hash ? "#" + hash : ""), { waitUntil: "networkidle" });
    return p;
  };
  const P = Object.keys(A.v).filter((c) => c !== "UE"),
    it = (x, d) => x.toLocaleString("it-IT", { minimumFractionDigits: d, maximumFractionDigits: d, useGrouping: "always" });
  const LARGO = { viewport: { width: 1366, height: 900 } };
  const prove = [
    async () => {
      // 1. numeri
      const p = await apri(LARGO, "casa-IT-DE-FR-ES");
      const V = await p.evaluate(() => Object.fromEntries(["UE", ...paesi()].map((c) => [c, c === "UE" ? CAU : CA[c]])));
      for (const c in A.v)
        for (const f of new Set([...Object.keys(A.v[c]), ...Object.keys(V[c])])) {
          if (["anni", "src"].includes(f)) continue;
          const a = A.v[c][f],
            v = V[c][f];
          ok(
            `dato ${c}.${f}`,
            Array.isArray(a)
              ? a.every((x, i) => (x == null ? v[i] == null : Math.abs(x - v[i]) <= 0.0501))
              : a != null && v != null && Math.abs(a - v) <= (f === "affp" ? 5 : f === "pay" ? 0.5 : 0.0501),
            [a, v],
          );
        }
      // classifiche: ogni riga, valore e ordine
      const E = {
        quota: [(c) => A.v[c].quota, (x) => it(Math.round(x * 10) / 10, 0) + "%", (c) => it(A.v[c].affn, 0) + " €"],
        quota2: [(c) => A.v[c].quota2, (x) => it(Math.round(x * 10) / 10, 0) + "%", (c) => it(A.v[c].aff2n / 2, 0) + " €"],
        aff: [(c) => A.v[c].aff, (x) => it(x, 0) + " €", (c) => A.v[c].m2 + " m²"],
        affp: [(c) => A.v[c].affp, (x) => it(Math.round(x / 10) * 10, 0), (c) => it(A.v[c].affpE, 0)],
      };
      for (const k in E) {
        await p.click(`[data-hk="${k}"]`);
        const R = await p.evaluate(() =>
          [...document.querySelectorAll("#ca-r [data-cmp]")].map((e) => [
            e.dataset.cmp,
            e.querySelector(".v").innerText.replace(/\u00a0/g, " "),
            e.querySelector(".f").innerText.replace(/\u00a0/g, " "),
            parseFloat(e.querySelector(".b").style.width),
          ]),
        );
        ok("righe " + k, R.length === 31);
        const mx = Math.max(...P.map(E[k][0]));
        R.forEach((r, i) => {
          const a = E[k][0](r[0]);
          ok(`riga ${k} ${r[0]}`, r[1] === E[k][1](a) && r[2] === E[k][2](r[0]) && Math.abs(r[3] - (a / mx) * 100) < 0.8, [
            r,
            a,
            E[k][1](a),
            E[k][2](r[0]),
          ]);
          if (i) ok("ordine " + k, parseFloat(R[i - 1][3]) >= r[3]);
        });
        ok(
          "premuto " + k,
          await p.evaluate(
            (k) =>
              [...document.querySelectorAll("[data-hk]")].every(
                (b) => (b.getAttribute("aria-pressed") === "true") === (b.dataset.hk === k),
              ),
            k,
          ),
        );
      }
      for (const g of ["eta", "gen"]) {
        await p.click(`[data-gk="${g}"]`);
        const R = await p.evaluate(() =>
            [...document.querySelectorAll("#gi-r [data-cmp]")].map((e) => [
              e.dataset.cmp,
              e.querySelector(".v").innerText,
              e.querySelector("span").innerText,
              [...e.querySelectorAll(".p,.b")].map((x) => parseFloat(x.style.left || 0) + "/" + parseFloat(x.style.width || 0)),
            ]),
          ),
          con = P.filter((c) => A.v[c][g] != null);
        ok("righe " + g, R.length === con.length, [R.length, con.length]);
        R.forEach((r, i) => {
          const v = A.v[r[0]][g];
          ok(
            `riga ${g} ${r[0]}`,
            r[1] === it(v, 1) + (g === "gen" ? "%" : "") && r[2].endsWith("*") === (A.anni[r[0]][g] !== "2025"),
            r,
          );
          if (i) ok("ordine " + g, A.v[R[i - 1][0]][g] >= v);
          if (g === "eta")
            ok("donne e uomini " + r[0], parseFloat(r[3][0]) < parseFloat(r[3][1]) === A.v[r[0]].etaF < A.v[r[0]].etaM);
        });
        const no = await p.textContent("#gi-n"),
          nm = await p.evaluate(() => Object.fromEntries(paesi().map((c) => [c, C[c].name])));
        for (const c of P)
          ok("elenco assenti " + g + c, no.includes(nm[c]) === (A.v[c][g] == null || A.anni[c][g] !== "2025"), no);
      }
      // correlazioni
      const M = await p.evaluate(() =>
        cMatrice().map((m) => ({
          ...m,
          par: m.f === "aic" ? null : parziale(cCoppie(m.f, m.g)),
          e: legame(cCoppie(m.f, m.g, (c) => DAL2004.has(c))),
          w: legame(cCoppie(m.f, m.g, (c) => !DAL2004.has(c))),
          ne: cCoppie(m.f, m.g, (c) => DAL2004.has(c)).length,
        })),
      );
      ok("18 legami", M.length === 18 && A.M.length === 18);
      for (const a of A.M) {
        const m = M.find((m) => m.f === a.f && m.g === a.g);
        ok(
          `legame ${a.g} ${a.f}`,
          m &&
            m.n === a.n &&
            Math.abs(m.r - a.r) < 1e-9 &&
            Math.abs(m.p - a.p) < 4 * Math.sqrt(a.p / 5000) + 0.0005 &&
            m.holm === a.holm &&
            (a.par == null || Math.abs(m.par - a.par) < 1e-9) &&
            Math.abs(m.e - a.e) < 1e-9 &&
            Math.abs(m.w - a.w) < 1e-9 &&
            m.ne === a.ne &&
            m.i[0] <= m.r &&
            m.r <= m.i[1],
          [a, m],
        );
      }
      for (const a of A.M) {
        await p.click(`[data-gk="${a.g}"]`);
        await p.click(`[data-gf="${a.f}"]`);
        const t = await p.evaluate(() => ({
            t: document.getElementById("sc-t").textContent,
            v: document.getElementById("sc-v").textContent,
            s: document.getElementById("sc-s").innerText,
            pt: document.querySelectorAll("#sc-g g[data-tip]").length,
            r: !!document.querySelector("#sc-g .retta"),
            f: document.activeElement.dataset.gf,
          })),
          R = (x) => (x < -0.005 ? "−" : "") + it(Math.abs(x), 2),
          sig = M.find((m) => m.f === a.f && m.g === a.g).p < 0.05;
        ok(
          "grafico " + a.g + a.f,
          t.pt === a.n &&
            t.r === sig &&
            t.f === a.f &&
            t.s.includes(R(a.r)) &&
            t.s.includes(a.n + " paesi") &&
            (a.par == null || t.s.includes(R(a.par))) &&
            t.s.includes(R(a.e)) &&
            t.s.includes(R(a.w)),
          t,
        );
        ok(
          "titolo " + a.g + a.f,
          a.holm
            ? t.t.startsWith("Dove ") && /regge anche/.test(t.v)
            : sig
              ? t.t.startsWith("Solo un indizio: dove ") && /non regge/.test(t.v)
              : /nessun legame solido/.test(t.t) && /lo zero/.test(t.v),
          t,
        );
        if (sig)
          ok(
            "verso " + a.g + a.f,
            (a.g === "eta"
              ? a.r > 0
                ? /più tardi$/
                : /prima$/
              : a.r > 0
                ? /, più giovani vivono/
                : /, meno giovani vivono/
            ).test(t.t),
            t.t,
          );
      }
      // serie e CSV
      for (const l of ["hpr", "can", "pti"]) {
        await p.click(`[data-hl="${l}"]`);
        const t = await p.evaluate(() => [
            document.getElementById("li-t").textContent,
            document.querySelector("#li-tab").textContent,
            document.querySelectorAll("#ca-g .serie").length,
            document.querySelectorAll("#ca-g .altri").length,
          ]),
          d = (c) => {
            const v = A.v[c][l][10];
            return l === "pti"
              ? it(v, 0)
              : (Math.round((Math.round(v * 10) / 10 - 100) * 10) / 10 > 0 ? "+" : "−") +
                  it(Math.abs(Math.round(v * 10) / 10 - 100), 0) +
                  "%";
          };
        ok(
          "titolo serie " + l,
          t[0].includes("Italia " + d("IT")) && t[0].includes("Germania " + d("DE")) && t[0].endsWith("media UE " + d("UE")),
          [t[0], d("IT"), d("DE"), d("UE")],
        );
        ok("linee " + l, t[2] === 4 && t[3] === P.filter((c) => A.v[c][l]).length - 4, t);
      }
      await p.click('[data-csv="casa"]');
      await p.waitForTimeout(80);
      const r = (await p.evaluate("window.__c")).split("\n").map((x) => x.split(","));
      ok("CSV testata", r[0].join() === "codice,paese,misura,anno,valore,fonte" && r.every((x) => x.length === 6), r[0]);
      const att = Object.keys(A.v).reduce(
        (a, c) =>
          a +
          Object.entries(A.v[c]).reduce(
            (q, [f, v]) => q + (f === "affpE" ? 0 : Array.isArray(v) ? v.filter((x) => x != null).length : 1),
            0,
          ),
        0,
      );
      ok("CSV righe", r.length - 1 === att, [r.length - 1, att]);
      const cerca = (c, m, y) => (r.find((x) => x[0] === c && x[2] === m && x[3] === y) || [])[4];
      ok(
        "CSV valori",
        +cerca("IT", "affitto_bilocale_euro", "2026") === 1350 &&
          +cerca("IT", "affitto_bilocale_euro", "2025") === 1300 &&
          +cerca("CH", "vive_con_genitori_25_34_pct", "2024") === 19.9 &&
          cerca("UK", "eta_uscita_di_casa", "2025") === undefined &&
          +cerca("PT", "prezzi_reali_case_2015_100", "2025") === Math.round(A.v.PT.hpr[10] * 10) / 10,
        [cerca("IT", "affitto_bilocale_euro", "2026"), cerca("CH", "vive_con_genitori_25_34_pct", "2024")],
      );
      ok(
        "CSV fonte",
        r.filter((x) => x[5] === "OCSE").every((x) => ["UK", "CH", "NO", "IS"].includes(x[0])) && r.some((x) => x[5] === "OCSE"),
      );
      await p.context().close();
    },
    async () => {
      // 2. testi con ogni paese in prima posizione
      const p = await apri(LARGO, "casa-IT");
      const nm = await p.evaluate(() => Object.fromEntries(paesi().map((c) => [c, C[c].name])));
      for (const c of P) {
        const v = A.v[c];
        const T = await p.evaluate((c) => {
          const o = {};
          cmp = [c, null, null, null];
          cmpMio = true;
          for (const g of ["eta", "gen"])
            for (const h of ["quota", "quota2", "aff", "affp"]) {
              gk = g;
              hk = h;
              disegnaVista();
              o[g + h] = ["ca-t", "ca-l", "ca-c", "gi-t", "gi-l", "rs-t", "rs-n", "li-t"].map((i) =>
                document
                  .getElementById(i)
                  .textContent.replace(/\u00a0/g, " ")
                  .replace(/\n\s+/g, " "),
              );
            }
          return o;
        }, c);
        const q = T.etaquota,
          citta = { NL: "all'Aia", MT: "alla Valletta", GR: "ad Atene" }[c] || "a ";
        ok(
          "affitto " + c,
          q[0].includes(citta) &&
            q[0].includes(it(Math.round(v.quota * 10) / 10, 0) + "%") &&
            q[1].includes(it(Math.round(v.quota2 * 10) / 10, 0) + "%") &&
            /^In 18 capitali su 31/.test(q[1]),
          q,
        );
        ok(
          "affitto in euro " + c,
          T.etaaff[0].includes(it(v.aff, 0) + " €") &&
            T.etaaffp[0].includes(it(Math.round(v.affp / 10) * 10, 0) + " €") &&
            /^A parità/.test(T.etaaffp[0]),
          T.etaaff[0],
        );
        if (v.pay != null)
          ok(
            "paga " + c,
            /Chi è giovane guadagna meno/.test(q[2]) === Math.round(v.pay) < 95 &&
              /l'età pesa poco/.test(q[2]) === Math.round(v.pay) >= 95 &&
              q[2].includes(it(v.pay, 0) + "%"),
            q[2],
          );
        const d = Math.round((Math.round(v.eta * 10) / 10 - 26.3) * 10) / 10;
        ok(
          "età " + c,
          v.eta == null
            ? /^Si esce di casa a 21,3 anni in Finlandia e a 31,5 in Croazia$/.test(q[3])
            : q[3].includes(
                `a ${it(v.eta, 1)} anni, ${d === 0 ? "come nella media UE" : it(Math.abs(d), 1) + (d > 0 ? " dopo la" : " prima della") + " media UE"}`,
              ),
          q[3],
        );
        ok(
          "genitori " + c,
          v.gen == null
            ? /^Tra 25 e 34 anni/.test(T.genquota[3])
            : T.genquota[3].includes(it(v.gen, 0) + "%") && T.genquota[3].endsWith("nell'UE il 30%"),
          T.genquota[3],
        );
        ok(
          "disoccupazione " + c,
          v.dis == null
            ? /^Nell'UE/.test(q[5])
            : q[5].includes(it(v.dis / v.disT, 1) + " volte") || Math.abs((((v.dis / v.disT) * 10) % 1) - 0.5) < 0.02,
          [q[5], v.dis / v.disT],
        );
        for (const k in T)
          for (const x of T[k])
            ok(
              "testo pulito " + c + k,
              !/undefined|NaN|null|&#|\$\{|  /.test(x) &&
                !/\b(il 8\d?%|il 1%|il 11%|a L'Aia|a A[a-z]+|ad [^A]|in Paesi|in Regno|in Cipro|in Malta)/.test(x),
              x,
            );
      }
      // combinazioni di comandi e di paesi, anche senza dati o senza paesi
      const G = await p.evaluate(() => {
        const o = [],
          L = [
            [null, null, null, null],
            ["UK", null, null, null],
            ["IS", null, null, null],
            ["UK", "IS", "CH", "NO"],
            ["GR", "NL", "MT", "CY"],
            ["UK", null, "IT", null],
          ];
        for (const l of L)
          for (const a in HK)
            for (const b in HL)
              for (const g in GK)
                for (const f in GF) {
                  cmp = [...l];
                  hk = a;
                  hl = b;
                  gk = g;
                  gf = f;
                  try {
                    disegnaVista();
                  } catch (e) {
                    o.push([l, a, b, g, f, e.message]);
                    continue;
                  }
                  const h = document.getElementById("vista-casa"),
                    t = h.innerText + [...h.querySelectorAll("[data-tip]")].map((e) => e.dataset.tip).join("\n") + h.innerHTML;
                  if (/undefined|NaN|&amp;#39|>null|Infinity/.test(t))
                    o.push([l, a, b, g, f, t.match(/.{30}(undefined|NaN|&amp;#39|>null|Infinity).{30}/)?.[0]]);
                }
        return o;
      });
      ok("216×6 combinazioni", !G.length, G.slice(0, 3));
      n += 1296;
      await p.context().close();
    },
    async () => {
      // 3. comandi, indirizzi, mappa, scheda
      const p = await apri(LARGO, "");
      const T = (x) => p.evaluate(x),
        H = () => T("location.hash");
      await p.click("#v-casa");
      ok(
        "apre",
        (await H()) === "#casa-IT-DE-FR-ES" && (await p.isVisible("#vista-casa")) && !(await p.isVisible("#vista-confronto")),
        await H(),
      );
      await p.click('#ca-r [data-cmp="PT"]');
      ok(
        "quinto paese rifiutato",
        (await H()) === "#casa-IT-DE-FR-ES" && (await T(`document.getElementById('pick-msg').classList.contains('forte')`)),
      );
      await p.click('#ca-r [data-cmp="DE"]');
      ok("toglie", (await H()) === "#casa-IT-FR-ES" && (await T(`document.activeElement.dataset.cmp==='DE'`)), await H());
      await p.click('#gi-r [data-cmp="PT"]');
      ok(
        "aggiunge",
        (await H()) === "#casa-IT-PT-FR-ES" &&
          (await T(`document.activeElement.closest('#gi-r')!==null&&document.activeElement.dataset.cmp==='PT'`)),
        await H(),
      );
      await p.click("#copia-link");
      ok("link", (await T("window.__c")).endsWith("#casa-IT-PT-FR-ES"), await T("window.__c"));
      await p.click("#v-analisi");
      ok("stessi paesi in Analisi", (await H()) === "#analisi-IT-PT-FR-ES");
      await p.goBack();
      await p.waitForTimeout(80);
      ok("Indietro", (await p.isVisible("#vista-casa")) && (await H()) === "#casa-IT-PT-FR-ES", await H());
      await p.goBack();
      await p.waitForTimeout(80);
      ok("Indietro due volte", await p.isVisible("#vista-atlante"));
      await p.evaluate(`location.hash='casa-se-lu'`);
      await p.waitForTimeout(80);
      ok(
        "indirizzo a mano",
        (await T("scelti().join()")) === "SE,LU" &&
          /Stoccolma/.test(await p.textContent("#ca-t")) &&
          /Svezia/.test(await p.textContent("#gi-t")),
      );
      for (const v of ["s-giovani", "s-fattori", "s-resto", "s-casa"]) {
        await p.click(`#vista-casa [data-vai="${v}"]`);
        await p.waitForTimeout(900);
        const y = await T(`document.getElementById('${v}').getBoundingClientRect().top`);
        ok("salta a " + v, (y > -5 && y < 300) || v === "s-resto", y);
      }
      // cursore del grafico e riquadri
      await p.click('[data-hl="hpr"]');
      const g = await T(
        `(()=>{const e=document.querySelector('#ca-g svg');e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return[r.x+r.width*.45,r.y+r.height*.5]})()`,
      );
      await p.waitForTimeout(500);
      const g2 = await T(
        `(()=>{const r=document.querySelector('#ca-g svg').getBoundingClientRect();return[r.x+r.width*.45,r.y+r.height*.5]})()`,
      );
      await p.mouse.move(...g2);
      const tt = await T(`document.getElementById('tipv').innerText`);
      ok("cursore", /^20\d\d\n/.test(tt) && /Svezia: \d+,\d/.test(tt) && /Media UE: /.test(tt), tt);
      const an = tt.slice(0, 4);
      ok("valore sotto il cursore", tt.includes("Svezia: " + it(Math.round(A.v.SE.hpr[+an - 2015] * 10) / 10, 1)), [
        tt,
        A.v.SE.hpr,
      ]);
      await p.hover('#ca-r [data-cmp="NL"]');
      const tn = await T(`document.getElementById('tipv').innerText`);
      ok("riquadro affitto", /^L'Aia, Paesi Bassi\nBilocale 2025: 1\.800/.test(tn.replace(/\u00a0/g, " ")), tn);
      await p.hover("#sc-g g[data-tip]");
      ok(
        "riquadro punto",
        /\nEtà di uscita dalla casa dei genitori: \d\d,\d anni/.test(await T(`document.getElementById('tipv').innerText`)),
        await T(`document.getElementById('tipv').innerText`),
      );
      // mappa
      await p.click("#v-atlante");
      await p.click("#mode-eco");
      const F = { quota: 0, aff: 0, hpr: 0, sov: 1, eta: 1, gen: 1, neet: 1 };
      for (const k in F) {
        await p.selectOption("#ind-select", k);
        const R = await T(
            `({leg:document.getElementById('maplegend').textContent,f:Object.fromEntries([...document.querySelectorAll('#map path.country[data-code]')].map(e=>[e.dataset.code,e.style.fill||getComputedStyle(e).fill]))})`,
          ),
          val = (c) => (k === "hpr" ? A.v[c].hpr && A.v[c].hpr[10] : A.v[c][k]),
          V = P.filter((c) => val(c) != null),
          mn = Math.min(...V.map(val)),
          mx = Math.max(...V.map(val));
        ok(
          "mappa " + k,
          R.leg.replace(/\u00a0/g, " ").includes(it(k === "quota" ? Math.round(mn * 10) / 10 : mn, F[k])) &&
            R.leg.includes(it(k === "quota" ? Math.round(mx * 10) / 10 : mx, F[k])) &&
            /dato non disponibile/.test(R.leg) === V.length < 31,
          R.leg,
        );
        const na = P.filter((c) => R.f[c] && /154, ?163, ?173|9AA3AD/i.test(R.f[c]));
        ok(
          "grigi " + k,
          na.sort().join() ===
            P.filter((c) => val(c) == null && R.f[c])
              .sort()
              .join(),
          na,
        );
      }
      // schede
      await T(`tab='vita';render()`);
      for (const c of P) {
        const t = (await T(`(sel='${c}',render(),document.getElementById('panel').innerText)`)).replace(/\u00a0/g, " "),
          v = A.v[c];
        ok(
          "scheda " + c,
          !/undefined|NaN|&#/.test(t) &&
            t.includes(it(v.aff, 0) + " € al mese") &&
            t.includes(it(Math.round(v.quota * 10) / 10, 0) + "% dello stipendio") &&
            (v.eta == null || t.includes(it(v.eta, 1) + " anni")) &&
            (v.gen == null || t.includes(it(v.gen, 1) + "%")) &&
            (!v.hpr || t.includes(it(Math.abs(Math.round(v.hpr[10] * 10) / 10 - 100), 0) + "%")),
          t.slice(900, 1700),
        );
      }
      await T(`(cmpMio=false,cmp=[null,null,null,null],select('LV'))`);
      await p.click("#vai-casa");
      ok("dalla scheda", (await H()) === "#casa-LV-IT-DE-FR" && /Riga/.test(await p.textContent("#ca-t")), await H());
      await p.context().close();
      // stato conservato dopo un aggiornamento della pagina
      const q = await apri(LARGO, "", () => {
        window.claude = {
          hot: {
            ready: (f) => f({ vista: "casa", cmp: ["PT", null, "SE", null], hk: "affp", hl: "can", gk: "gen", gf: "neet" }),
            snapshot: (f) => {
              window.__s = f;
            },
          },
        };
      });
      const st = await q.evaluate(() => {
        const s = window.__s();
        return [
          s.vista,
          s.hk,
          s.hl,
          s.gk,
          s.gf,
          s.cmp.join(),
          document.querySelector('[data-hk="affp"]').getAttribute("aria-pressed"),
          document.querySelector('[data-gf="neet"]').getAttribute("aria-pressed"),
        ].join("|");
      });
      ok("stato ripreso", st === "casa|affp|can|gen|neet|PT,,SE,|true|true", st);
      await q.context().close();
      const w = await apri(LARGO, "", () => {
        window.claude = {
          hot: {
            ready: (f) => f({ vista: "casa", hk: "x", hl: "toString", gk: null, gf: "boh" }),
            snapshot: (f) => {
              window.__s = f;
            },
          },
        };
      });
      ok(
        "stato rovinato",
        (await w.isVisible("#ca-g svg")) &&
          (await w.evaluate(() => {
            const s = window.__s();
            return s.hk === "quota" && s.gk === "eta" && s.gf === "prop";
          })),
      );
      await w.context().close();
    },
    ...[
      [1366, 900, "light", 0],
      [1366, 900, "dark", 1],
      [1100, 800, "light", 2],
      [768, 1024, "dark", 3],
      [390, 844, "light", 1],
      [390, 844, "dark", 0],
      [360, 740, "light", 3],
      [360, 740, "dark", 2],
      [320, 640, "light", 2],
      [320, 640, "dark", 0],
    ].map(([w, h, tema, st]) => async () => {
      // 4. aspetto
      const S = [
          ["quota", "hpr", "eta", "prop", "IT-DE-FR-ES"],
          ["quota2", "can", "gen", "sov", "PT-UK-CH-LU"],
          ["aff", "pti", "eta", "neet", "RO-LT-IS-NL"],
          ["affp", "hpr", "gen", "hpr", "HR-GR-NO-MT"],
        ][st],
        p = await apri(
          { viewport: { width: w, height: h }, colorScheme: tema, ...(w < 800 ? { hasTouch: true, isMobile: true } : {}) },
          "casa-" + S[4],
        );
      const N = `${w} ${tema} `;
      await p.evaluate((S) => {
        hk = S[0];
        hl = S[1];
        gk = S[2];
        gf = S[3];
        disegnaVista();
        document.querySelector("#vista-casa details").open = true;
      }, S);
      await p.waitForTimeout(120);
      const r = await p.evaluate(() => {
        const V = document.getElementById("vista-casa"),
          o = {
            over: document.documentElement.scrollWidth - innerWidth,
            fuori: [],
            taglia: [],
            piccoli: [],
            basso: [],
            lunghe: [],
            tocca: [],
            etich: [],
          },
          rgb = (t) => {
            const m = t.match(/[\d.]+/g).map(Number);
            return m;
          },
          fondo = (e) => {
            for (; e; e = e.parentElement) {
              const c = rgb(getComputedStyle(e).backgroundColor);
              if (c.length < 4 || c[3] > 0.5) return c;
            }
            return [255, 255, 255];
          },
          lum = (c) => {
            const a = c.slice(0, 3).map((v) => {
              v /= 255;
              return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
            });
            return 0.2126 * a[0] + 0.7152 * a[1] + 0.0722 * a[2];
          };
        for (const e of V.querySelectorAll("*")) {
          if (!e.getClientRects().length) continue;
          const T = e.closest("svg") && e.tagName === "text",
            q = e.getBoundingClientRect(),
            card = e.closest(".card");
          if (e.closest("svg") && !T) continue;
          if (card && card !== e && q.width && !e.closest(".tablewrap") && !e.closest('[style*="-9999px"]')) {
            const k = card.getBoundingClientRect();
            if (q.right > k.right - 1 || q.left < k.left) o.fuori.push(e.className + " " + e.textContent.slice(0, 24));
          }
          if (e.tagName === "BUTTON" && !e.classList.contains("rr") && q.height < (e.classList.contains("lk") ? 32 : 36))
            o.piccoli.push(e.textContent.slice(0, 20) + q.height);
          const tx = [...e.childNodes].some((c) => c.nodeType === 3 && c.textContent.trim());
          if (tx && !e.closest('[style*="-9999px"]')) {
            if (!T && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== "inline" && e.clientWidth)
              o.taglia.push(e.textContent.slice(0, 30) + " " + e.scrollWidth + ">" + e.clientWidth);
            const a = lum(rgb(T ? getComputedStyle(e).fill : getComputedStyle(e).color)),
              z = lum(fondo(e)),
              k = (Math.max(a, z) + 0.05) / (Math.min(a, z) + 0.05);
            if (k < 4.5) o.basso.push([e.textContent.slice(0, 24), k.toFixed(2)]);
            if (parseFloat(getComputedStyle(e).fontSize) < (T ? 12 : 12.99))
              o.basso.push(["corpo", e.textContent.slice(0, 20), getComputedStyle(e).fontSize]);
          }
        }
        for (const e of V.querySelectorAll("p,h2,h3"))
          for (const f of e.innerText.split(/(?<=[.!?])\s+(?=[A-ZÈ])/)) {
            const m = (f.match(/\d+(?:[.,]\d+)*|[\p{L}]+/gu) || []).length;
            if (m > 30) o.lunghe.push(m + " " + f);
          }
        const riga = (e) =>
          [...e.children]
            .map((x) => {
              const g = document.createRange();
              g.selectNodeContents(x);
              const q = x.classList.contains("t") ? x.getBoundingClientRect() : g.getBoundingClientRect();
              return { l: q.left, r: q.right, t: q.top, b: q.bottom, x: x.textContent };
            })
            .filter((q) => q.r > q.l);
        for (const e of V.querySelectorAll(".rr, .resto tr")) {
          const k = riga(e);
          for (let i = 0; i < k.length; i++)
            for (let j = 0; j < i; j++)
              if (k[i].l < k[j].r + 3 && k[j].l < k[i].r + 3 && k[i].t < k[j].b - 3 && k[j].t < k[i].b - 3)
                o.tocca.push(e.className + ":" + k[j].x + "|" + k[i].x);
        }
        for (const g of ["ca-g", "sc-g"]) {
          const k = [...document.querySelectorAll("#" + g + " text")].map((x) => [x.textContent, x.getBoundingClientRect()]),
            B = document.getElementById(g).closest(".card").getBoundingClientRect();
          for (let i = 0; i < k.length; i++) {
            if (k[i][1].right > B.right - 2) o.etich.push("fuori " + k[i][0]);
            for (let j = 0; j < i; j++) {
              const a = k[i][1],
                b = k[j][1];
              if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 4 && b.top < a.bottom - 4)
                o.etich.push(g + ":" + k[j][0] + "|" + k[i][0]);
            }
          }
        }
        const tb = [...document.querySelectorAll(".views .tab")].map((e) => e.getBoundingClientRect());
        o.tabs = [
          Math.max(...tb.map((t) => t.right)) - innerWidth,
          Math.max(...tb.map((t) => t.top)) - Math.min(...tb.map((t) => t.top)),
          Math.min(...tb.map((t) => t.height)),
        ];
        return o;
      });
      ok(N + "larghezza", r.over <= 0, r.over);
      for (const k of ["fuori", "taglia", "piccoli", "basso", "lunghe", "tocca", "etich"])
        ok(N + k, !r[k].length, r[k].slice(0, 7));
      ok(N + "linguette", r.tabs[0] <= 0 && r.tabs[1] < 2 && r.tabs[2] >= 36, r.tabs);
      if (w < 800) {
        await p.evaluate(`document.querySelector('[data-gf="dis"]').scrollIntoView({block:'center'})`);
        await p.waitForTimeout(80);
        await p.tap('[data-gf="dis"]');
        await p.waitForTimeout(1000);
        const y = await p.evaluate(`[gf,document.getElementById('sc-t').getBoundingClientRect().top,innerHeight]`);
        ok(N + "tocco su un fattore", y[0] === "dis" && y[1] > -5 && y[1] < y[2] * 0.5, y);
      }
      await p.context().close();
    }),
  ];
  const sc = process.argv[3];
  const L = prove.filter((_, i) => !sc || sc.split(",").includes(String(i + 1)));
  for (let i = 0; i < L.length; i += 4)
    await Promise.all(L.slice(i, i + 4).map((f) => f().catch((e) => ok("ECCEZIONE " + e.message.slice(0, 300), false))));
  console.log(n, "controlli, errori", ko);
  await b.close();
  s.close();
  process.exit(ko ? 1 : 0);
})();
