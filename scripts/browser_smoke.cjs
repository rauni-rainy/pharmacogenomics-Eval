// Optional end-to-end check. Run from the repo root after a production build.
// Requires Playwright in scripts/node_modules and the API's Python environment.
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { randomBytes } = require("node:crypto");
const { once } = require("node:events");
const { setTimeout: sleep } = require("node:timers/promises");
const { chromium } = require("playwright");

const base = "http://127.0.0.1:3194";
const key = randomBytes(32).toString("hex");
const errors = [];

async function start(executable, args, cwd, env, url, test) {
  const child = spawn(executable, args, {
    cwd, env: {...process.env, ...env}, stdio: "inherit", windowsHide: true,
  });
  let failure;
  child.on("error", err => { failure = err; });
  try {
    for (let i = 0; i < 80; i++) {
      await sleep(200);
      if (failure) throw failure;
      if (child.exitCode !== null) throw Error("Server failed to start in " + cwd);
      const res = await fetch(url, { signal: AbortSignal.timeout(5000) }).catch(() => null);
      if (res?.ok) {
        await res.text();
        if (child.exitCode !== null) throw Error("Unexpected existing server");
        return await test();
      }
    }
    throw Error("Server failed readiness check at " + url);
  } finally {
    if (child.pid && child.exitCode === null) {
      const done = once(child, "exit");
      child.kill();
      await done;
    }
  }
}

async function check(browser, local) {
  const page = await browser.newPage({ viewport: {width: 1280, height: 900} });
  page.setDefaultTimeout(25000);
  page.on("pageerror", err => errors.push(err.message));
  const text = async pattern => page.getByText(pattern).first().waitFor();
  try {
    await page.goto(base + "/upload");
    await text("Complete panel");
    if (!local) {
      await text(/File uploads are disabled/);
      assert.equal(await page.locator('input[type="file"]').count(), 0);
      assert.equal((await page.request.post(base + "/api/upload/init")).status(), 404);
      await page.goto(base);
      await page.getByRole("link", {name:/Isoniazid/}).click();
      await page.getByRole("heading",{name:"Marker list only"}).waitFor();
      await page.getByText("Check the South Indian genotype counts").waitFor();
      await text("38/92");
      await page.getByRole("checkbox", {name:"Include rs1799930"}).uncheck();
      await text("5 / 6");
      await page.getByText("Paste a panel", {exact:false}).first().click();
      await page.getByLabel("Marker IDs").fill("rs1799930, rs1799931, rs1799931, rs4244285");
      await page.getByRole("button", {name:"Apply marker list"}).click();
      await text("2 / 6");
      await text(/1 ID outside this topic/);
      const [download] = await Promise.all([
        page.waitForEvent("download"), page.getByRole("button", { name: "Export review" }).click(),
      ]);
      const review = JSON.parse(require("node:fs").readFileSync(await download.path(), "utf8"));
      assert.equal(review.included, 2);
      assert.equal(review.duplicates, 1);
      assert.equal(review.observed, null);
      await page.getByRole("button",{name:"Reset to topic sites"}).click();
      await page.getByRole("combobox",{name:"Medication",exact:true}).selectOption("Clopidogrel");
      await page.getByRole("combobox",{name:"Sample",exact:true}).selectOption("complete");
      await text("Example pattern available");
      await page.getByRole("checkbox", {name:"Include rs4986893"}).uncheck();
      await text(/Incomplete evidence/);
      assert.equal(await page.getByText(/Intermediate Metabolizer/).count(), 0);
      await page.setViewportSize({width:390,height:844});
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await page.setViewportSize({width:1280,height:900});
      console.log("PASS panel inventory, cohort counts, JSON export and withheld patterns");
      await page.goto(base + "/report/complete");
      await text("18 / 18 sites");
      await text(/Intermediate Metabolizer.*REF\/\*2/);
      await page.getByRole("link", { name: "Missing site" }).click();
      await text("17 / 18 sites");
      await text("Pattern withheld");
      await page.getByLabel("Generic medication name").fill("clopidogrel");
      await page.getByRole("button", {name: "Find reference"}).click();
      await text(/insufficient to resolve/);
      await page.setViewportSize({width: 390, height: 844});
      await page.getByRole("link", {name: "Unresolved phase"}).click();
      await text("18 / 18 sites");
      await text("Pattern withheld");
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await page.getByRole("link", {name: "All reference"}).click();
      await text(/Normal Metabolizer.*REF\/REF/);
      console.log("PASS public controls, missing evidence, lookup and mobile width");
    } else {
      const fixture = await page.request.get(base + "/api/upload/samples/complete/tsv");
      assert(fixture.ok());
      await page.getByLabel("Synthetic data").setInputFiles({
        name: "example.tsv", mimeType: "text/plain", buffer: await fixture.body(),
      });
      await page.getByLabel("Local access key").fill(key);
      await page.getByRole("button", {name: "Check file"}).click();
      await text("Local panel");
      await text("18 / 18 sites");
      const report = base + "/api" + new URL(page.url()).pathname;
      const pdf = await page.request.get(report + "/pdf");
      assert(pdf.ok());
      assert.equal((await pdf.body()).subarray(0, 5).toString(), "%PDF-");
      const body = { drug: "Isoniazid", session_id: new URL(page.url()).pathname.split("/").pop() };
      const panel = await page.request.post(base + "/api/panel/review", {data:body});
      assert.equal((await panel.json()).observed, 6);
      const outsider = await browser.newContext();
      try {
        assert.equal((await outsider.request.get(report)).status(), 404);
        assert.equal((await outsider.request.post(base + "/api/panel/review", {data:body})).status(), 404);
      } finally {
        await outsider.close();
      }
      await page.getByRole("button", {name: "Clear local report"}).click();
      await page.waitForURL(base + "/upload");
      assert.equal((await page.request.get(report)).status(), 404);
      console.log("PASS synthetic upload, PDF, second browser isolation and deletion");
    }
  } finally {
    await page.close();
  }
}

async function main() {
  if (process.argv.includes("--compose")) {
    const browser = await chromium.launch({ executablePath:process.env.PRAKRITI_TEST_BROWSER });
    try {
      const health = await (await fetch(base + "/api/health")).json();
      assert.equal(health.storage, "postgres");
      await check(browser, false);
      assert.deepEqual(errors, []);
    } finally { await browser.close(); }
    return;
  }
  // Avoid sending the ephemeral access key to an unrelated development server.
  for (const port of [3194, 8000]) {
    const socket = require("node:net").createServer();
    socket.listen(port, "127.0.0.1");
    await once(socket, "listening");
    await new Promise(resolve => socket.close(resolve));
  }
  const browser = await chromium.launch({ executablePath: process.env.PRAKRITI_TEST_BROWSER });
  try {
    await start(process.execPath,
      ["node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1", "-p", "3194"],
      "apps/web", { NEXT_TELEMETRY_DISABLED: "1", PRAKRITI_LOCAL_TOKEN: "" }, base, async () => {
        for (const local of [false, true]) {
          await start(process.env.PRAKRITI_TEST_PYTHON || "python",
            ["-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000", "--no-access-log"],
            "apps/api", { PRAKRITI_LOCAL_TOKEN: local ? key : "" },
            "http://127.0.0.1:8000/health", () => check(browser, local));
        }
      });
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
}

main().catch(err => { console.error(err); process.exitCode = 1; });
