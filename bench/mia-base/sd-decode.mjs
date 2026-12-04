// Runs sparkDash's own decode benchmark (DecodeBenchManager, unmodified) against one server and prints its waves.
// usage: node sd-decode.mjs SPARKDASH_SRC HOST PORT MODEL CONC[,CONC...] TYPE TEMP OUT.json
import fs from "fs";
import os from "os";
import path from "path";

const [src, host, port, model, conc, type, temp, out] = process.argv.slice(2);
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "sd-decode-"));
process.env.BENCH_HISTORY_PATH = path.join(tmp, "decode-history.json");
process.env.BENCH_ACTIVE_PATH = path.join(tmp, "decode-active.json");
process.env.PREFILL_BENCH_HISTORY_PATH = path.join(tmp, "prefill-history.json");
process.env.PREFILL_BENCH_ACTIVE_PATH = path.join(tmp, "prefill-active.json");

const { DecodeBenchManager } = await import(path.join(src, "server/collectors/DecodeBench.js"));
const manager = new DecodeBenchManager(process.env.BENCH_HISTORY_PATH, process.env.BENCH_ACTIVE_PATH);
const started = manager.start({
  sparkId: "bench",
  lanIp: host,
  port: Number(port),
  modelId: model,
  backend: "tensorfold",
  concurrencies: conc.split(",").map(Number),
  promptType: type,
  temperature: Number(temp),
  thinking: true,
});
let job = started;
let last = "";
while (job && job.status === "running") {
  await new Promise((r) => setTimeout(r, 1000));
  job = manager.getJob(started.benchId);
  const msg = job?.progress?.message || "";
  if (msg !== last) {
    last = msg;
    console.error(new Date().toISOString(), msg);
  }
}
fs.writeFileSync(out, JSON.stringify(job, null, 2));
for (const w of job.results || []) {
  const flat = {};
  for (const [k, v] of Object.entries(w)) if (typeof v !== "object") flat[k] = v;
  console.log(JSON.stringify(flat));
}
console.log("status", job.status, job.error || "");
fs.rmSync(tmp, { recursive: true, force: true });
process.exit(job.status === "completed" ? 0 : 1);
