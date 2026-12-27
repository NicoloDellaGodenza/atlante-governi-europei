// Lancia tutte le prove nel browser su una copia del sito con i dati fissi di prove/dati.
// I dati del sito cambiano, quelli delle prove no: così un errore indica un difetto del codice.
// Uso: npm test                  tutte le prove
//      npm test -- casa          solo una (navigazione, contenuti, consiglio, casa)
const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const RADICE = path.join(__dirname, "..", "..");
const TUTTE = {
  navigazione: [[]],
  contenuti: [[]],
  consiglio: [[]],
  casa: [["1,2"], ["3"], ["4,5,6,7,8,9,10,11,12,13"]],
};

const copia = fs.mkdtempSync(path.join(os.tmpdir(), "atlante-"));
for (const x of ["index.html", "dati", "font", "immagini"]) {
  fs.cpSync(path.join(RADICE, x), path.join(copia, x), { recursive: true });
}
fs.cpSync(path.join(RADICE, "prove", "dati"), path.join(copia, "dati"), { recursive: true });

const lancia = (nome, argomenti) =>
  new Promise((fine) => {
    const p = spawn(process.execPath, [path.join(__dirname, nome + ".js"), copia, ...argomenti]);
    let testo = "";
    p.stdout.on("data", (d) => (testo += d));
    p.stderr.on("data", (d) => (testo += d));
    p.on("close", (codice) => {
      const righe = testo.trim().split("\n");
      const errori = righe.filter((r) => r.startsWith("KO"));
      console.log(`${codice || errori.length ? "KO" : "ok"}  ${[nome, ...argomenti].join(" ")}: ${righe[righe.length - 1]}`);
      for (const e of errori) console.log("    " + e.slice(0, 400));
      if (codice && !errori.length) console.log(testo.slice(-1500));
      fine(!codice && !errori.length);
    });
  });

(async () => {
  const scelte = process.argv.slice(2);
  const nomi = scelte.length ? scelte : Object.keys(TUTTE);
  const coda = nomi.flatMap((n) => (TUTTE[n] || []).map((a) => [n, a]));
  const esiti = [];
  const operaio = async () => {
    while (coda.length) esiti.push(await lancia(...coda.shift()));
  };
  await Promise.all([operaio(), operaio(), operaio()]);
  fs.rmSync(copia, { recursive: true });
  const riuscite = esiti.length > 0 && esiti.every(Boolean);
  console.log(riuscite ? "\nTutte le prove superate." : "\nCi sono prove non superate.");
  process.exit(riuscite ? 0 : 1);
})();
