// Pass to playwright-cli run-code --filename against the local web build.
async (page) => {
  const origin = page.url().match(/^https?:\/\/(?:127\.0\.0\.1|localhost)(?::\d+)?(?=\/)/)?.[0];
  if (!origin) throw new Error("Open the local DemoLens build first");
  const languages = ["en", "uz", "ru", "tr", "es", "pt", "de", "fr"];
  const widths = [320, 360, 375, 390, 768, 1024, 1440];
  const issues = [];
  const context = await page.context().browser().newContext({ locale: "fr-CA", serviceWorkers: "block" });
  try {
    const tab = await context.newPage();
    tab.on("pageerror", (error) => issues.push(error.message));
    await tab.route("**/api/v1/auth/oauth/providers", (route) =>
      route.fulfill({ json: { google: true, discord: true } }));
    const picker = tab.getByRole("combobox").first();
    const selected = async (language) => {
      await tab.waitForFunction((code) => document.documentElement.lang === code &&
        document.querySelector("select")?.value === code, language, { timeout: 5000 });
    };
    await tab.goto(origin);
    await selected("fr");
    const options = await picker.locator("option").evaluateAll((items) => items.map((item) => item.value));
    if (languages.some((language) => !options.includes(language))) throw new Error("Incomplete language selector");
    for (const route of ["/", "/login"]) {
      const headings = new Set();
      for (const language of languages) {
        await picker.selectOption(language);
        await selected(language);
        // A full document navigation exercises the saved preference over fr-CA.
        await tab.goto(origin + route);
        await selected(language);
        if (route === "/login") await tab.getByRole("button", { name: /Discord/ }).waitFor({ timeout: 5000 });
        const heading = (await tab.locator("h1").first().innerText()).trim();
        if (!heading || headings.has(heading)) issues.push({ route, language, heading });
        headings.add(heading);
        for (const width of widths) {
          await tab.setViewportSize({ width, height: 820 });
          const overflow = await tab.evaluate(async () => {
            await document.fonts.ready;
            const controls = document.querySelectorAll("header a, header select, main a, main button, main select");
            const clipped = [...controls].filter((el) => {
              const box = el.getBoundingClientRect();
              return box.width && (box.left < -1 || box.right > innerWidth + 1 ||
                (el.clientWidth && el.scrollWidth > el.clientWidth + 2));
            });
            return {
              extra: document.documentElement.scrollWidth - innerWidth,
              clipped: clipped.map((el) => el.innerText.slice(0, 45)),
            };
          });
          if (overflow.extra > 0 || overflow.clipped.length) issues.push({ route, language, width, ...overflow });
        }
      }
    }
    if (issues.length) throw new Error(JSON.stringify(issues));
    return { languages, widths, pages: ["/", "/login"] };
  } finally {
    await context.close();
  }
}
