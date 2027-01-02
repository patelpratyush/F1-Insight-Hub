// Stands in for the API: answers from the saved copies, or breaks the way POST /mode/<name> says.
import { readFile, rm } from "node:fs/promises";
import { createServer } from "node:http";

// What the site kept from an earlier run of these tests would answer in place of this one.
await rm(new URL("../.next/cache/fetch-cache", import.meta.url), { recursive: true, force: true });
const SAVED = new URL("../public/saved/", import.meta.url);
const { files } = JSON.parse(await readFile(new URL("index.json", SAVED), "utf8"));
const CORS = { "Access-Control-Allow-Origin": "*", "Access-Control-Expose-Headers": "Retry-After", "Access-Control-Allow-Headers": "*" };
const PROBLEM = { ...CORS, "Content-Type": "application/problem+json" };
const problem = (status, more = {}) => [status, { ...PROBLEM, ...more }, JSON.stringify({ title: "No", status, detail: "No" })];
const page = "<!DOCTYPE html><title>Vercel Security Checkpoint</title><p>We're verifying your browser";
const BREAKS = {
  challenge: () => [403, { "Content-Type": "text/html; charset=utf-8", "X-Vercel-Mitigated": "challenge" }, page],
  html: () => [200, { ...CORS, "Content-Type": "text/html" }, page],
  busy: () => problem(429, { "Retry-After": "30" }),
  broken: () => problem(500),
  database: () => problem(503, { "Retry-After": "30" }),
  cut: () => [200, { ...CORS, "Content-Type": "application/json" }, '[{"season":'],
};

let mode = "ok";
let asked = 0;
createServer(async (req, res) => {
  const send = (status, headers, body) => res.writeHead(status, headers).end(body);
  const url = new URL(req.url, "http://x");
  if (url.pathname === "/healthz") return send(200, {}, "ok");
  if (url.pathname === "/asked") return send(200, {}, String(asked));
  if (req.method === "POST" && url.pathname.startsWith("/mode/")) {
    [mode, asked] = [url.pathname.slice(6), 0];
    return send(204, {});
  }
  asked += 1;
  if (mode === "silent") return; // never answers
  if (mode !== "ok") return send(...BREAKS[mode]());
  url.searchParams.sort();
  const file = files[url.pathname + url.search];
  return file ? send(200, { ...CORS, "Content-Type": "application/json" }, await readFile(new URL(`d/${file}.json`, SAVED))) : send(...problem(404));
}).listen(9100);
