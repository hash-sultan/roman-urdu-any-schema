// Checks label.html in a real browser. It isn't part of pytest.
// Run it with:  node tests/browser/label_page.js   (needs Playwright)
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const PAGE = "file://" + path.resolve(__dirname, "../../label.html");
const shots = process.argv[2]; // optional folder for screenshots

// Pack 1 holds only development cards, so this never touches the final tests.
const reply = (skip) =>
  Array.from({ length: 20 }, (_, i) => i + 1)
    .filter((n) => n !== skip)
    .map((n) =>
      n === 1 ? "1. AC se pani tapak raha hai\nHouse 5 Noor Block, 0300 0000417, 1.5 ghantay mein aa jayein"
      : `${n}. salam bhai, message ${n}`)
    .join("\n");

async function start(page, text) {
  await page.selectOption("#pack", "1");
  await page.fill("#writer", "w3");
  await page.fill("#reply", text);
  await page.click("#split");
}

async function open(page, file) {
  await page.setInputFiles("#open", file);
  await page.waitForSelector("#work"); // reading the file takes a moment
}

async function begin(page, text) {
  await start(page, text);
  await page.click("#confirm");
  await page.waitForSelector("#work"); // so does looking for saved work
}

async function finish(page, number) {
  await page.click(`#messages button:nth-of-type(${number})`);
  await page.check("text=No, it isn't a request");
  await page.click("#done");
}

async function download(page, button) {
  const [file] = await Promise.all([page.waitForEvent("download"), page.click(button)]);
  return { name: file.suggestedFilename(), path: await file.path() };
}

const checks = {
  async "a reply missing a number is refused and named"(page) {
    await start(page, reply(7));
    assert.match(await page.textContent("#start-error"), /\b7\b/);
    assert.equal(await page.isVisible("#preview"), false);
  },

  async "a number with no message is refused and named"(page) {
    await start(page, reply().replace("9. salam bhai, message 9", "9."));
    assert.match(await page.textContent("#start-error"), /\b9\b/);
  },

  async "too many messages are refused"(page) {
    await start(page, reply() + "\n21. aur haan");
    assert.equal(await page.textContent("#start-error"), "Found 21 messages, not 20.");
  },

  async "a real phone number is refused before any labelling"(page) {
    for (const number of ["0321 4567890", "(0321) 4567890", "0300 0000417 ya 042 35761234"]) {
      await start(page, reply().replace("message 6", number));
      assert.match(await page.textContent("#start-error"), /Message 6 .*phone/, number);
    }
  },

  async "the preview shows who each message was sent to"(page) {
    await start(page, reply());
    assert.match(await page.textContent("#preview h2"), /pack 1\b/);
    assert.match(await page.locator("#preview li").first().textContent(), /home repair service/);
  },

  async "a writer's name is refused in place of a code"(page) {
    await start(page, reply());
    await page.click("#back-to-edit");
    for (const wrong of ["Ali", "w03"]) {
      await page.fill("#writer", wrong);
      await page.click("#split");
      assert.match(await page.textContent("#start-error"), /w3/, wrong);
    }
  },

  async "a reply splits into 20, and extra lines stay with their message"(page) {
    await start(page, "yeh lo\n" + reply());
    const messages = await page.locator("#preview li .text").allTextContents();
    assert.equal(messages.length, 20);
    assert.equal(messages[0], "AC se pani tapak raha hai\nHouse 5 Noor Block, 0300 0000417, 1.5 ghantay mein aa jayein");
    assert.equal(messages[19], "salam bhai, message 20");
  },

  async "names and times that WhatsApp adds when copying are removed"(page) {
    const copied = reply().split("\n").map((line) =>
      /^\d+\. /.test(line) ? `[10:15 pm, 30/12/2026] Ali Khan: ${line}` : line).join("\n");
    await start(page, copied);
    const messages = await page.locator("#preview li .text").allTextContents();
    assert.equal(messages.length, 20);
    assert.ok(!messages.join().includes("Ali Khan"));
  },

  async "labelling, warnings, reloading and downloading"(page, freshBrowser) {
    await start(page, reply());
    await page.click("#confirm");
    if (shots) await page.screenshot({ path: `${shots}/label.png`, fullPage: true });

    // Message 1 is for home_services_1.
    await page.check("text=Yes, it's what this form is for");
    await page.fill("[data-field=problem]", "AC se pani girta");
    assert.match(await page.textContent("[data-warning=problem]"), /not in the message/);
    await page.click("#done");
    assert.equal(await page.locator(".done").count(), 0, "a wrong copy can't be marked as done");

    await page.fill("[data-field=problem]", "AC se pani tapak raha hai");
    assert.equal(await page.textContent("[data-warning=problem]"), "");
    await page.fill("[data-field=phone]", "0300 0000417");
    await page.selectOption("[data-field=service]", "AC technician");
    assert.match(await page.textContent(".asks-for"), /address/);
    if (shots) await page.screenshot({ path: `${shots}/filled.png`, fullPage: true });

    // "Saved" must be true the moment it appears, so reload straight away.
    await page.waitForSelector("text=Saved in this browser.");
    await page.reload();
    await page.waitForSelector("text=Continue pack 1 as first labeller (0 of 20 done)");
    assert.equal(await page.isVisible("#work"), false, "answers stay hidden until someone continues");
    await page.click("#resume");
    await page.waitForSelector("#work");
    assert.equal(await page.inputValue("[data-field=problem]"), "AC se pani tapak raha hai", "after a reload");
    assert.equal(await page.inputValue("[data-field=phone]"), "0300 0000417");
    assert.equal(await page.inputValue("[data-field=service]"), "AC technician");
    assert.equal(await page.isDisabled("#download"), true);

    // Stop halfway, save a backup, and carry on from the file in another browser.
    await page.click("#done");
    const backup = await download(page, "#backup");
    page = await freshBrowser();
    await open(page, backup.path);
    assert.equal(await page.locator(".done").count(), 1);

    for (let n = 2; n <= 20; n++) await finish(page, n);
    assert.equal(await page.isDisabled("#download"), false);
    const saved = await download(page, "#download");
    assert.equal(saved.name, "pack-01.json");
    const file = JSON.parse(fs.readFileSync(saved.path, "utf8"));
    assert.deepEqual([file.pack, file.writer, file.labeller, file.messages.length], [1, "w3", "first", 20]);
    assert.deepEqual(file.messages[0].answers, [{
      is_request: true,
      data: { service: "AC technician", problem: "AC se pani tapak raha hai", address: null, phone: "0300 0000417", when: null },
    }]);
    assert.deepEqual(new Set(Object.values(file.messages[1].answers[0].data)), new Set([null]));

    // A finished file can be opened and corrected.
    page = await freshBrowser();
    await open(page, saved.path);
    assert.equal(await page.locator(".done").count(), 20);
    assert.equal(await page.inputValue("[data-field=phone]"), "0300 0000417");
    await page.fill("[data-field=address]", "House 5 Noor Block");
    assert.equal(await page.locator(".done").count(), 19, "a changed message must be checked again");
  },

  async "numbers, lists and two fair answers"(page) {
    await page.evaluate(() => {
      const card = DATA.packs[1][0];
      card.schema = "food_order_1"; // a training type, to reach a list
      DATA.packs[1][1].schema = "repair_1";
    });
    await start(page, reply()
      .replace(/^1\. .*\n.*$/m, "1. 2 zinger burger aur pepsi bhej dein")
      .replace(/^2\. .*$/m, "2. phone theek karna hai, budget 5 ya 6 hazar"));
    await page.click("#confirm");
    await page.check("text=Yes, it's what this form is for");
    await page.click("text=Add an item");
    await page.fill("[data-field='items.0.item']", "zinger burger");
    await page.fill("[data-field='items.0.quantity']", "two");
    assert.match(await page.textContent("[data-warning='items.0.quantity']"), /digits/);
    await page.fill("[data-field='items.0.quantity']", "2");
    await page.click("text=Add an item");
    await page.fill("[data-field='items.1.item']", "pepsi");
    await page.click("text=Add an item"); // a blank row must not be saved
    if (shots) await page.screenshot({ path: `${shots}/list.png`, fullPage: true });
    await page.click("#done");

    await page.check("text=Yes, it's what this form is for");
    await page.fill("[data-field=budget]", "5,000");
    await page.click("#add-answer");
    await page.locator("[data-field=budget]").nth(1).fill("6000");
    await page.click("#done");

    const { messages } = await page.evaluate(() => exportFile());
    assert.deepEqual(messages[0].answers[0].data.items, [
      { item: "zinger burger", quantity: 2 }, { item: "pepsi", quantity: null }]);
    assert.deepEqual(messages[1].answers.map((answer) => answer.data.budget), [5000, 6000]);
  },

  async "a browser that can't save says so, and the page still works"(page) {
    await page.addInitScript(() => {
      Object.defineProperty(window, "indexedDB", { value: { open() { throw new Error("blocked"); } } });
    });
    await page.reload();
    await start(page, reply());
    await page.click("#confirm");
    await page.waitForSelector("text=This browser can't save your work");
    assert.equal((await download(page, "#backup")).name, "pack-01-backup.json");
    await page.click("#to-start");
    await page.waitForSelector("#setup");
  },

  async "opening an older file asks before replacing newer work"(page) {
    await begin(page, reply());
    await finish(page, 1);
    const backup = await download(page, "#backup");
    await finish(page, 2);
    await finish(page, 3);
    await page.waitForSelector("text=Saved in this browser.");
    await page.click("#to-start");

    page.answer = "dismiss";
    await page.setInputFiles("#open", backup.path);
    await page.waitForFunction(() => document.querySelector("#open").value === "");
    assert.match(page.asked.at(-1), /3 of 20 done.*1 of 20 done/s);
    assert.equal(await page.isVisible("#work"), false);
    await page.click("#resume");
    await page.waitForSelector("#work");
    assert.equal(await page.locator(".done").count(), 3);
  },

  async "an older tab can't overwrite newer work"(page) {
    await begin(page, reply());
    await finish(page, 1);
    await page.waitForSelector("text=Saved in this browser.");
    const newer = await page.context().newPage();
    await newer.goto(PAGE);
    await newer.click("#resume");
    await newer.waitForSelector("#work");
    await finish(newer, 2);
    await newer.waitForSelector("text=Saved in this browser.");

    await finish(page, 3);
    await page.waitForSelector("text=open in another tab");
    await newer.reload();
    await newer.waitForSelector("text=Continue pack 1 as first labeller (2 of 20 done)");
  },

  async "the second labeller never sees the first one's answers"(page) {
    await begin(page, reply());
    await page.check("text=Yes, it's what this form is for");
    await page.fill("[data-field=phone]", "0300 0000417");
    await page.click("#to-start");
    await page.check("text=Second labeller");
    assert.equal(await page.isVisible("#resume"), false, "the first person's work isn't offered");
    await begin(page, reply());
    assert.equal(await page.isVisible("[data-field=phone]"), false);
    assert.equal(await page.evaluate(() => exportFile().labeller), "second");
  },
};

async function run(browser, name, check) {
  const errors = [];
  const freshBrowser = async () => {
    const page = await (await browser.newContext({ viewport: { width: 1100, height: 800 } })).newPage();
    page.setDefaultTimeout(10000);
    page.on("pageerror", (error) => errors.push(error.message));
    page.answer = "accept";
    page.asked = [];
    page.on("dialog", (dialog) => { page.asked.push(dialog.message()); dialog[page.answer](); });
    await page.goto(PAGE);
    return page;
  };
  try {
    await check(await freshBrowser(), freshBrowser);
    assert.deepEqual(errors, []);
    console.log("ok    ", name);
    return true;
  } catch (error) {
    console.log("FAILED", name, "\n      ", error.message.split("\n").slice(0, 6).join("\n       "), errors);
    return false;
  }
}

(async () => {
  const browser = await chromium.launch();
  // Each check has its own browser profile, so they can all run at once.
  const results = await Promise.all(Object.entries(checks).map(([name, check]) => run(browser, name, check)));
  await browser.close();
  const failed = results.filter((passed) => !passed).length;
  console.log(failed ? `${failed} failed` : "all passed");
  process.exit(failed ? 1 : 0);
})();
