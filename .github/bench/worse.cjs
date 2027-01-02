// worse.cjs <port> <kind>: the site on 3200, made worse on purpose
const http = require("http"), crypto = require("crypto"); const [, , port, kind, dose] = process.argv;
const text = crypto.randomBytes(kind === "css" ? dose * 750 : 10).toString("base64"); // dose: KB of styles, or ms of waiting
http.createServer((q, r) => {
  if (q.url === "/extra.css") { r.writeHead(200, { "content-type": "text/css" }); return r.end(`/*${text}*/`); }
  if (q.url === "/extra.js") { r.writeHead(200, { "content-type": "text/javascript" }); return r.end(`/*${text}${text}*/`); }
  const go = () => http.get({ port: 3200, path: q.url, headers: { ...q.headers, host: "localhost:3200", ...(q.url === "/" ? { "accept-encoding": "identity" } : {}) } }, (a) => {
    if (q.url !== "/") { r.writeHead(a.statusCode, a.headers); return a.pipe(r); }
    let b = ""; a.on("data", (d) => (b += d)).on("end", () => {
      const add = kind === "css" ? '<link rel="stylesheet" href="/extra.css">' : kind === "js" ? '<script async src="/extra.js"></script>' : "";
      const z = require("zlib").gzipSync(b.replace("<head>", "<head>" + add)); const h = { ...a.headers, "content-encoding": "gzip", "content-length": z.length }; delete h["transfer-encoding"]; r.writeHead(a.statusCode, h); r.end(z); }); });
  kind === "slow" && q.url === "/" ? setTimeout(go, +dose) : go();
}).listen(+port);
