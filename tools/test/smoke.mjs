import { launch, BASE, sleep, trackNetwork, browserMemoryMB, LOCAL } from "./lib.mjs";
const mode = process.argv[2] || "main";
const b = await launch();
const page = await b.newPage();
const errs = []; page.on("pageerror", e => errs.push(e.message)); page.on("console", m => { if (m.type()==="error"||m.type()==="warning") errs.push(m.text()); });
const { stat } = await trackNetwork(page);
await page.goto(BASE + "/tools/test/boot.html");
await page.waitForFunction(() => window.__ready);
const r = await page.evaluate(m => window.__boot({ worker: m === "worker" }), mode);
console.log("boot", r, "requests", stat.requests, "MB", (stat.bytes/1048576).toFixed(1), "hosts", [...stat.hosts], "fromSW", stat.fromSW);
console.log(await page.evaluate(async () => {
  const r = await window.rt.runUserCode("import anthropic, sys\nprint(anthropic.__version__, sys.version.split()[0])\nc = anthropic.Anthropic(api_key='x')\nm = c.messages.create(model='claude-opus-5-5', max_tokens=50, messages=[{'role':'user','content':'hi'}])\nprint(m.content[0].text, m.stop_reason)", "main.py");
  return JSON.stringify(r);
}));
console.log("mem MB", browserMemoryMB(b), "errors", errs);
await b.close();
