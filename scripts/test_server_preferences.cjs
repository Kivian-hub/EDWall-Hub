// Run against a disposable HubServer with a synthetic coordinator only.
// Provide EDWALL_PLAYWRIGHT_CORE and TRAINING_LOGIN in the environment.
const assert = require("node:assert/strict");
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE);
const origin = process.argv[2];
assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(origin));
assert(process.env.TRAINING_LOGIN);

async function verify(browser, previous, current, explicit, expected, language, outage) {
  const errors = [];
  const context = await browser.newContext({
    viewport:{width:800,height:640}, deviceScaleFactor:2,
    colorScheme:previous === "dark" ? "light" : "dark"
  });
  try {
    context.on("weberror", error => errors.push(error.error().message));
    await context.route("**/*", route => {
      if (new URL(route.request().url()).origin === origin) return route.continue();
      errors.push("Unexpected network request");
      return route.abort();
    });
    const page = await context.newPage();
    page.setDefaultTimeout(6000);
    await page.goto(origin);
    await page.evaluate(([previous,current,language]) => {
      sessionStorage.setItem("hub-theme", previous);
      sessionStorage.setItem("hub-language", language);
      if (current) localStorage.setItem("edwall.hub.scheme.v1", current);
      localStorage.setItem("edwall.interface.v1", "eims");
    }, [previous,current,language]);
    await page.goto(origin + "/" + (explicit ? "?theme=" + explicit : ""));
    async function checkSettings() {
      assert.equal(await page.locator("#theme").inputValue(), expected);
      assert.equal(await page.locator("#interface").count(), 0);
      assert.equal(await page.locator("html").getAttribute("data-interface"), "studio");
      assert.equal(await page.locator("html").getAttribute("lang"), language);
      const persisted = await page.evaluate(() => localStorage.getItem("edwall.hub.scheme.v1"));
      assert.equal(persisted, current || (!explicit && ["light","dark"].includes(previous) ? previous : null));
    }
    await checkSettings();
    await page.fill("#user","coordinator");
    if (outage) {
      const message = language === "ru" ? "Сервер недоступен." : "Server unavailable.";
      for (const mode of ["immediate", "disconnected", "moved"]) {
        let pending;
        if (mode === "immediate") {
          // Reject before the next paint, when the submit button can still have focus.
          await page.evaluate(() => {
            const original = window.fetch;
            window.fetch = () => {
              window.fetch = original;
              return Promise.reject(new TypeError("Offline"));
            };
          });
        } else if (mode === "moved") {
          let capture;
          pending = new Promise(resolve => { capture = resolve; });
          await page.route(origin + "/api/login", route => capture(route), {times:1});
        } else {
          await page.route(origin + "/api/login", route => route.abort("failed"), {times:1});
        }
        await page.fill("#password","invalid-training-input");
        await page.keyboard.press("Tab");
        assert.equal(await page.evaluate(() => document.activeElement.id), "submit");
        await page.keyboard.press("Enter");
        if (pending) {
          await page.locator("#submit:disabled").waitFor();
          const route = await pending;
          await page.locator("#user").focus();
          await page.keyboard.press("Control+a");
          await route.abort("failed");
        }
        await page.waitForFunction(expected =>
          document.getElementById("message").textContent === expected &&
          !document.getElementById("submit").disabled &&
          document.getElementById("password").value === "", message);
        const expectedFocus = pending ? "user" : "password";
        assert.equal(await page.evaluate(() => document.activeElement.id), expectedFocus, mode);
        if (pending) {
          assert.deepEqual(await page.locator("#user").evaluate(e => [e.selectionStart,e.selectionEnd]), [0,11]);
        }
        console.log(language, mode, "focus", expectedFocus);
      }
    }
    await page.fill("#password",process.env.TRAINING_LOGIN);
    await page.locator("#user").evaluate(input => { input.focus(); input.setSelectionRange(1,6,"backward"); });
    const tone = previous === "dark" ? "dark" : "light";
    await page.emulateMedia({colorScheme:tone});
    await page.waitForFunction(value => document.documentElement.dataset.theme === value,
                               expected === "auto" ? tone : expected);
    assert(await page.evaluate(() => {
      const field = document.activeElement;
      return field.id === "user" && field.selectionStart === 1 && field.selectionEnd === 6 &&
             field.selectionDirection === "backward" && document.getElementById("password").value.length > 0;
    }));
    await page.locator("#submit").press("Enter");
    await page.locator("#server-panel").waitFor();
    await checkSettings();
    await page.keyboard.press("Control+k");
    assert.equal(await page.evaluate(() => document.activeElement.id),"query");
    assert.deepEqual(errors,[]);
    console.log(language,previous,current,explicit,expected,"passed");
  } finally {
    await context.close();
  }
}

(async () => {
  const browser = await chromium.launch({channel:"msedge",headless:true,
    args:["--disable-background-networking","--no-proxy-server","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]});
  try {
    for (const row of [
      ["dark",null,null,"dark","ru",true], ["light",null,null,"light","en",true],
      ["dark","light",null,"light","ru"], ["dark","auto",null,"auto","en"],
      ["light","dark","auto","auto","ru"], ["invalid",null,null,"auto","en"],
      ["dark",null,"light","light","en"], ["light",null,"dark","dark","ru"]
    ]) await verify(browser,...row);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
