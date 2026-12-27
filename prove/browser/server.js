// Piccolo server per le prove: serve una cartella su una porta libera, come farebbe GitHub Pages.
const fs = require("fs");
const http = require("http");
const path = require("path");

const TIPI = {
  ".html": "text/html",
  ".json": "application/json",
  ".css": "text/css",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".woff2": "font/woff2",
};

module.exports = (cartella) =>
  new Promise((pronto) => {
    const server = http.createServer((richiesta, risposta) => {
      let file = richiesta.url.split(/[?#]/)[0];
      if (file.endsWith("/")) file += "index.html";
      fs.readFile(path.join(cartella, path.normalize(file)), (errore, contenuto) => {
        risposta.writeHead(errore ? 404 : 200, { "content-type": TIPI[path.extname(file)] || "text/plain" });
        risposta.end(contenuto);
      });
    });
    server.listen(0, () => pronto(server));
  });
