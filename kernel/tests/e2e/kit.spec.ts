// The UI kit as Chromium draws it (K4.4; harness/web/kit.html): axe finds no
// serious or critical problem in any theme; every control's boundary as a
// whole reaches 3:1 against what's behind it (WCAG 1.4.11, contract change
// 14), which axe doesn't check; the admin's focus rings and the site's
// outline, reached with real Tab presses; the table's scroller bringing a
// half-hidden control fully into view (the owner, 2026-11-18); and the save
// bar keeping the focus clear of itself (WCAG 2.4.11).
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const THEMES = {
  "machined-dark": "rgb(23, 22, 20)",
  "machined-light": "rgb(236, 236, 234)",
  "new-release": "rgb(255, 255, 255)",
  "vibrant-mindz": "rgb(7, 10, 22)",
} as const;

/** Each theme's own small text (`type.small`): the boards' 14px, but New Release's 15px. */
const SMALL: Record<keyof typeof THEMES, string> = {
  "machined-dark": "14px",
  "machined-light": "14px",
  "new-release": "15px",
  "vibrant-mindz": "14px",
};

async function open(page: Page, theme: string, canvas: string): Promise<void> {
  await page.goto("/kit.html");
  await expect(page.getByRole("heading", { level: 1, name: "UI kit" })).toBeVisible();
  // The new theme's colours fade in where a part has a transition: measure once they've landed.
  await page.evaluate(async (name) => {
    document.documentElement.dataset.theme = name;
    document.body.getBoundingClientRect(); // styles worked out now, so their transitions have started
    await Promise.all(document.getAnimations().map((animation) => animation.finished.catch(() => undefined)));
  }, theme);
  expect(await page.evaluate(() => getComputedStyle(document.documentElement).backgroundColor)).toBe(canvas);
}

async function axe(page: Page): Promise<string[]> {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  return violations.filter((each) => each.impact === "serious" || each.impact === "critical").map((each) => `${each.id}: ${each.help}`);
}

/** The box-shadow a token draws, as the browser computes it. */
async function shadowOf(page: Page, token: string): Promise<string> {
  return page.evaluate((name) => {
    const probe = document.createElement("div");
    probe.style.boxShadow = `var(${name})`;
    document.body.append(probe);
    const drawn = getComputedStyle(probe).boxShadow;
    probe.remove();
    return drawn;
  }, token);
}

async function focusedShadow(page: Page): Promise<{ shadow: string; outline: string }> {
  return page.evaluate(() => {
    const at = document.activeElement;
    if (!(at instanceof HTMLElement)) throw new Error("Nothing has the focus.");
    const style = getComputedStyle(at);
    return { shadow: style.boxShadow, outline: `${style.outlineStyle} ${style.outlineColor}` };
  });
}

for (const [theme, canvas] of Object.entries(THEMES)) {
  const small = SMALL[theme as keyof typeof THEMES];
  test.describe(`the kit in ${theme}`, () => {
    test("axe finds no serious or critical problem, the dialog open or shut", async ({ page }) => {
      await open(page, theme, canvas);
      expect(await axe(page)).toEqual([]);
      await page.getByRole("button", { name: "Open a dialog" }).click();
      await expect(page.getByRole("dialog", { name: "Delete this role?" })).toBeVisible();
      expect(await axe(page)).toEqual([]);
    });

    test("every control's boundary reaches 3:1 against what's behind it, and a switch's knob against its track", async ({ page }) => {
      await open(page, theme, canvas);
      const measured = await page.evaluate(() => {
        type Colour = { r: number; g: number; b: number; a: number };
        const parse = (text: string): Colour => {
          const rgb = /^rgba?\(([^)]+)\)$/.exec(text);
          const srgb = /^color\(srgb ([^)]+)\)$/.exec(text);
          const parts = (rgb?.[1] ?? srgb?.[1])?.split(/[\s,/]+/).filter(Boolean).map(Number);
          if (!parts || parts.length < 3) throw new Error(`A colour this test can't read: ${text}`);
          const [r = 0, g = 0, b = 0, a = 1] = parts;
          return rgb ? { r: r / 255, g: g / 255, b: b / 255, a } : { r, g, b, a };
        };
        const over = (top: Colour, under: Colour): Colour => {
          const a = top.a + under.a * (1 - top.a);
          const mix = (t: number, u: number) => (t * top.a + u * under.a * (1 - top.a)) / a;
          return { r: mix(top.r, under.r), g: mix(top.g, under.g), b: mix(top.b, under.b), a };
        };
        const luminance = ({ r, g, b }: Colour) => {
          const linear = (c: number) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
          return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b);
        };
        const ratio = (one: Colour, two: Colour) => {
          const [high, low] = [luminance(one), luminance(two)].sort((x, y) => y - x) as [number, number];
          return (high + 0.05) / (low + 0.05);
        };
        const behind = (element: Element): Colour => {
          const layers: Colour[] = [];
          for (let at = element.parentElement; at; at = at.parentElement) {
            const colour = parse(getComputedStyle(at).backgroundColor);
            if (colour.a > 0) layers.push(colour);
            if (colour.a >= 1) break;
          }
          return layers.reverse().reduce((under, layer) => over(layer, under), { r: 1, g: 1, b: 1, a: 1 });
        };
        const drawn = (element: Element) => {
          const style = getComputedStyle(element);
          const back = behind(element);
          const fill = over(parse(style.backgroundColor), back);
          const edged = Number.parseFloat(style.borderTopWidth) >= 1;
          const edge = edged ? over(parse(style.borderTopColor), fill) : fill;
          return { back, fill, boundary: Math.max(ratio(edge, back), ratio(fill, back)) };
        };
        const label = (element: Element) =>
          `${element.tagName.toLowerCase()} ${element.getAttribute("aria-label") ?? element.textContent.trim().slice(0, 30)} (${element.getAttribute("data-kit-boundary") ?? (element.classList.contains("mf-editor-box") ? "editor" : element.classList.contains("mf-search") ? "search" : "switch")})`;
        // The Markdown editor's box is its field's edge: the text inside has none (decision 0055).
        const controls = [...document.querySelectorAll("[data-kit-boundary], .mf-switch, .mf-editor-box, .mf-search")];
        const boundaries = controls.map((element) => ({ control: label(element), ratio: drawn(element).boundary }));
        const knobs = [...document.querySelectorAll(".mf-switch")].map((track) => {
          const knob = track.querySelector(".mf-switch-knob");
          if (!knob) throw new Error("A switch without its knob.");
          const trackFill = drawn(track).fill;
          return { control: `${label(track)} knob`, ratio: ratio(over(parse(getComputedStyle(knob).backgroundColor), trackFill), trackFill) };
        });
        return [...boundaries, ...knobs];
      });
      // Three filled buttons (the passkey's among them), six fields, a pressed chip, two switches, the editor, the search box, and the knobs.
      expect(measured).toHaveLength(16);
      const short = measured.filter((each) => each.ratio < 3).map((each) => `${each.control}: ${each.ratio.toFixed(2)}:1`);
      expect(short).toEqual([]);
    });

    test("a primary button keeps its words in on-accent while the pointer is over it, in either look", async ({ page }) => {
      await open(page, theme, canvas);
      const onAccent = await page.evaluate(() => {
        const probe = document.createElement("span");
        probe.style.color = "var(--mf-color-on-accent)";
        document.body.append(probe);
        const drawn = getComputedStyle(probe).color;
        probe.remove();
        return drawn;
      });
      for (const look of ["#admin-look", "#site-look"]) {
        const button = page.locator(`section:has(> h2${look}) .mf-button--primary`).first();
        await button.hover();
        await expect(button).toHaveCSS("color", onAccent);
      }
    });

    test("a field, a select and a text area take the theme's field fill", async ({ page }) => {
      await open(page, theme, canvas);
      const fills = await page.evaluate(() => {
        const probe = document.createElement("div");
        probe.style.backgroundColor = "var(--mf-color-field)";
        document.body.append(probe);
        const field = getComputedStyle(probe).backgroundColor;
        probe.remove();
        return { field, drawn: [...document.querySelectorAll(".mf-input")].map((each) => getComputedStyle(each).backgroundColor) };
      });
      expect(fills.drawn.length).toBeGreaterThan(3);
      expect([...new Set(fills.drawn)]).toEqual([fills.field]);
      // The boards fill a field with the page colour (VM Website Dev 05, 2026-11-21).
      if (theme === "vibrant-mindz") expect(fills.field).toBe(canvas);
    });

    // KS14 (VM Website, 2026-12-23): Chromium draws a date field's calendar icon for the field's
    // colour scheme, dark lines for a light one, so a dark theme's field that doesn't say it's dark
    // has them nearly black on its fill. Measured as drawn (WCAG 1.4.11): the field's words take
    // the fill's colour for the measure, and the icon is all that's left inside its edge.
    test("a date field's calendar icon reaches 3:1 against the field's fill", async ({ page }) => {
      await open(page, theme, canvas);
      const field = page.locator(".mf-admin-look [data-kit-date]");
      await field.scrollIntoViewIfNeeded();
      await field.evaluate((element) => {
        if (!(element instanceof HTMLElement)) throw new Error("no date field in the admin look");
        element.style.color = getComputedStyle(element).backgroundColor;
      });
      const shot = (await field.screenshot()).toString("base64");
      // Read in a blank page: a site's own pages load no image from a data: address (the kernel's CSP).
      const reader = await page.context().newPage();
      const best = await reader.evaluate(async (png) => {
        const image = new Image();
        image.src = `data:image/png;base64,${png}`;
        await image.decode();
        const sheet = document.createElement("canvas");
        sheet.width = image.width;
        sheet.height = image.height;
        const brush = sheet.getContext("2d");
        if (!brush) throw new Error("No 2D canvas.");
        brush.drawImage(image, 0, 0);
        // Inside the field's edge, and the middle half of its height, where the icon is: no pixel
        // there is outside the field's shape, whatever a theme's corners, a pill's included.
        const inset = 8;
        const top = Math.round(image.height / 4);
        const { data } = brush.getImageData(inset, top, image.width - 2 * inset, image.height - 2 * top);
        const luminance = (at: number) => {
          const linear = (part: number) => {
            const c = part / 255;
            return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
          };
          return 0.2126 * linear(data[at] ?? 0) + 0.7152 * linear(data[at + 1] ?? 0) + 0.0722 * linear(data[at + 2] ?? 0);
        };
        // The band's first pixel is the fill: the words are at the field's start, in the fill's colour.
        const fill = luminance(0);
        let most = 1;
        for (let at = 0; at < data.length; at += 4) {
          const [high, low] = [luminance(at), fill].sort((x, y) => y - x) as [number, number];
          most = Math.max(most, (high + 0.05) / (low + 0.05));
        }
        return most;
      }, shot);
      await reader.close();
      expect(best).toBeGreaterThanOrEqual(3);
    });

    // The boards' alert (VM Website's AdminMedia, canvas version 82; media's round 3): its "what"
    // 16px in 600 and its "why" 14px, the theme's small text, both at the browser's normal line
    // height, 3px apart, inside
    // 16px by 18px, so the box is those two lines and nothing more.
    test("the attention alert's words are the boards': 16px over the small text at normal, 3px apart (media's round 3)", async ({ page }) => {
      await open(page, theme, canvas);
      const alert = await page.evaluate(() => {
        const box = document.querySelector(".mf-admin-look .mf-attention");
        if (!(box instanceof HTMLElement)) throw new Error("no attention alert in the admin look");
        const part = (selector: string) => {
          const found = box.querySelector(selector);
          if (!(found instanceof HTMLElement)) throw new Error(`no ${selector} in the alert`);
          const style = getComputedStyle(found);
          return { height: found.getBoundingClientRect().height, size: style.fontSize, weight: style.fontWeight, line: style.lineHeight };
        };
        const style = getComputedStyle(box);
        const what = part(".mf-attention-what");
        const why = part(".mf-attention-why");
        const words = box.querySelector(".mf-attention-words");
        if (!(words instanceof HTMLElement)) throw new Error("no .mf-attention-words in the alert");
        const frame = ["paddingTop", "paddingBottom", "borderTopWidth", "borderBottomWidth"] as const;
        return {
          what: { size: what.size, weight: what.weight, line: what.line },
          why: { size: why.size, line: why.line },
          gap: getComputedStyle(words).rowGap,
          padding: style.padding,
          extra: box.getBoundingClientRect().height - frame.reduce((sum, side) => sum + parseFloat(style[side]), 0) - what.height - why.height - 3,
        };
      });
      expect(alert.what).toEqual({ size: "16px", weight: "600", line: "normal" });
      expect(alert.why).toEqual({ size: small, line: "normal" });
      expect(alert.gap).toBe("3px");
      expect(alert.padding).toBe("16px 18px");
      expect(Math.abs(alert.extra)).toBeLessThanOrEqual(0.5);
    });

    test("the admin's labels take the boards' normal line height, and long text keeps its own (media's round 2)", async ({ page }) => {
      await open(page, theme, canvas);
      const lines = await page.evaluate(() => {
        const look = document.querySelector(".mf-admin-look");
        if (!look) throw new Error("no admin look on the kit page");
        // Someone's words inside the admin, as a post's or a page's preview draws them.
        const prose = document.createElement("div");
        prose.className = "mf-prose";
        prose.textContent = "Someone's words.";
        look.append(prose);
        const theirs = document.createElement("div");
        theirs.style.font = "var(--mf-type-body)";
        document.body.append(theirs);
        const parts = [".mf-button", ".mf-switch-label", ".mf-attention-why", ".mf-table", ".mf-search-input", ".mf-input", ".mf-editor-text"];
        const drawn = Object.fromEntries(
          parts.map((part) => {
            const found = look.querySelector(part);
            if (!found) throw new Error(`no ${part} in the admin look`);
            const style = getComputedStyle(found);
            return [part, style.lineHeight === "normal" ? "normal" : String(Math.round((parseFloat(style.lineHeight) / parseFloat(style.fontSize)) * 100) / 100)];
          }),
        );
        const result = { drawn, prose: getComputedStyle(prose).lineHeight, theirs: getComputedStyle(theirs).lineHeight };
        prose.remove();
        theirs.remove();
        return result;
      });
      expect(lines.drawn).toEqual({
        ".mf-button": "normal",
        ".mf-switch-label": "normal",
        ".mf-attention-why": "normal",
        ".mf-table": "normal",
        ".mf-search-input": "normal",
        // The boards' `.a-in` sets `font: inherit` after its 1.45, so a field is normal there too
        // (VM Website Dev 17's C1: a 4-row box 92px, not 101).
        ".mf-input": "normal",
        ".mf-editor-text": "1.8",
      });
      expect(lines.prose).not.toBe("normal");
      expect(lines.prose).toBe(lines.theirs);
    });

    test("the search box has no fill, its words the theme's small text (media's round 2)", async ({ page }) => {
      await open(page, theme, canvas);
      const search = await page.evaluate(() => {
        const box = document.querySelector(".mf-admin-look .mf-search");
        const input = box?.querySelector(".mf-search-input");
        if (!box || !input) throw new Error("no search box in the admin look");
        return { fill: getComputedStyle(box).backgroundColor, size: getComputedStyle(input).fontSize };
      });
      expect(search).toEqual({ fill: "rgba(0, 0, 0, 0)", size: small });
    });

    test("a text box that's off is dimmed in the admin as a select that's off is", async ({ page }) => {
      // The owner, 2026-12-29: a locked box looked open beside the locked select and buttons.
      await open(page, theme, canvas);
      const drawn = await page.locator('[data-kit="locked"]').evaluate((locked) =>
        ["input", "textarea", "select"].map((kind) => {
          const box = locked.querySelector(kind);
          if (!box) throw new Error(`no locked ${kind} in the admin look`);
          const { opacity, cursor } = getComputedStyle(box);
          return { kind, opacity, cursor };
        }),
      );
      expect(drawn).toEqual(["input", "textarea", "select"].map((kind) => ({ kind, opacity: "0.55", cursor: "not-allowed" })));
      const open_ = page.locator('.mf-admin-look [data-kit-boundary="field"]').first();
      expect(await open_.evaluate((box) => getComputedStyle(box).opacity)).toBe("1");
    });

    test("the search box's hint is as bright as its magnifier, as the boards draw it (V8)", async ({ page }) => {
      await open(page, theme, canvas);
      const drawn = await page.evaluate(() => {
        const probe = document.createElement("span");
        probe.style.color = "var(--mf-color-text-muted)";
        document.body.append(probe);
        const muted = getComputedStyle(probe).color;
        probe.remove();
        const box = document.querySelector(".mf-admin-look .mf-search");
        const input = box?.querySelector(".mf-search-input");
        const magnifier = box?.querySelector("svg");
        if (!input || !magnifier) throw new Error("no search box in the admin look");
        return { muted, hint: getComputedStyle(input, "::placeholder").color, magnifier: getComputedStyle(magnifier).color };
      });
      expect(drawn).toEqual({ muted: drawn.muted, hint: drawn.muted, magnifier: drawn.muted });
    });

    test("the Markdown editor's buttons type their change, so Ctrl Z takes it back, and Preview draws the words", async ({ page }) => {
      await open(page, theme, canvas);
      const writing = page.locator('[data-kit="writing"]');
      const body = writing.getByRole("textbox", { name: "Page body" });
      const before = await body.inputValue();
      await body.evaluate((area: HTMLTextAreaElement) => {
        area.focus();
        area.setSelectionRange(area.value.length - 6, area.value.length - 1);
      });
      await writing.getByRole("button", { name: "Bold" }).click();
      await expect(body).toHaveValue(before.replace("music", "**music**"));
      await expect(body).toBeFocused();
      await page.keyboard.press("ControlOrMeta+z");
      await expect(body).toHaveValue(before);
      await body.evaluate((area: HTMLTextAreaElement) => {
        area.setSelectionRange(area.value.length - 6, area.value.length - 1);
      });
      await page.keyboard.press("ControlOrMeta+b");
      await expect(body).toHaveValue(before.replace("music", "**music**"));
      await writing.getByRole("tab", { name: "Preview" }).click();
      await expect(writing.getByRole("heading", { level: 2, name: "Who we are" })).toBeVisible();
      expect(await axe(page)).toEqual([]);
    });

    test("focus is the admin's ring, with a gap on a filled or pressed control, on every switch and over a selected tab's edge; the site keeps its outline", async ({ page }) => {
      await open(page, theme, canvas);
      const ring = await shadowOf(page, "--mf-shadow-focus-ring");
      const gap = await shadowOf(page, "--mf-shadow-focus-ring-gap");
      const tab = await shadowOf(page, "--mf-shadow-tab-current-focus");
      expect(ring).not.toBe("none");

      await page.getByRole("button", { name: "Discard" }).first().focus();
      await page.keyboard.press("Shift+Tab");
      await expect(page.getByRole("button", { name: "Save and go live" }).first()).toBeFocused();
      expect((await focusedShadow(page)).shadow).toBe(gap);
      await page.keyboard.press("Tab");
      const discard = await focusedShadow(page);
      expect(discard.shadow).toBe(ring);
      expect(discard.outline).toBe("solid rgba(0, 0, 0, 0)");

      await page.getByRole("button", { name: "Scheduled" }).focus();
      await page.keyboard.press("Shift+Tab");
      await expect(page.getByRole("button", { name: "Drafts" })).toBeFocused();
      expect((await focusedShadow(page)).shadow).toBe(gap);

      await page.getByRole("switch", { name: "Open sign-up" }).focus();
      await page.keyboard.press("Tab");
      await page.keyboard.press("Shift+Tab");
      expect((await focusedShadow(page)).shadow).toBe(gap);

      // An off switch too: in Vibrant Mindz its track meets the ring's line at 2.2:1 (VM Website Dev 05).
      const off = page.getByRole("switch", { name: "Direct messages" });
      await expect(off).toHaveAttribute("aria-checked", "false");
      await off.focus();
      await page.keyboard.press("Shift+Tab");
      await page.keyboard.press("Tab");
      await expect(off).toBeFocused();
      expect((await focusedShadow(page)).shadow).toBe(gap);

      // An admin field, a select and a text area too: the ring met a field's edge (#5C6584) at 2.2:1
      // in Vibrant Mindz (VM Website, the owner, 2026-11-21). The site's fields keep the outline, below.
      for (const name of ["Site name", "Time zone", "Description"]) {
        // The first: the search fields' Description comes later (decision 0055).
        const field = page.getByLabel(name, { exact: true }).first();
        await field.focus();
        await page.keyboard.press("Shift+Tab");
        await page.keyboard.press("Tab");
        await expect(field).toBeFocused();
        expect((await focusedShadow(page)).shadow, name).toBe(gap);
      }

      // A field drawn as a box round its control takes the ring on the box, the control inside none.
      for (const [name, box] of [["Search files", ".mf-search"], ["Page body", ".mf-editor-box"]] as const) {
        const control = page.getByRole(name === "Search files" ? "searchbox" : "textbox", { name, exact: true });
        await control.focus();
        await page.keyboard.press("Shift+Tab");
        await page.keyboard.press("Tab");
        await expect(control).toBeFocused();
        expect((await focusedShadow(page)).shadow, name).toBe("none");
        expect(await control.evaluate((element, selector) => getComputedStyle(element.closest(selector) as Element).boxShadow, box), name).toBe(gap);
      }

      await page.getByRole("tab", { name: "Site" }).focus();
      await page.keyboard.press("ArrowRight");
      await page.keyboard.press("ArrowLeft");
      await expect(page.getByRole("tab", { name: "Site" })).toBeFocused();
      expect((await focusedShadow(page)).shadow).toBe(tab);

      const siteFocus = () =>
        page.evaluate(() => {
          const style = getComputedStyle(document.activeElement as Element);
          const focus = getComputedStyle(document.documentElement).getPropertyValue("--mf-color-focus");
          const probe = document.createElement("div");
          probe.style.color = focus;
          document.body.append(probe);
          const colour = getComputedStyle(probe).color;
          probe.remove();
          return { outline: `${style.outlineStyle} ${style.outlineWidth} ${style.outlineColor}`, offset: style.outlineOffset, shadow: style.boxShadow, colour };
        });
      await page.getByRole("button", { name: "Use a passkey" }).focus();
      await page.keyboard.press("Shift+Tab");
      await expect(page.getByRole("button", { name: "Sign in", exact: true }).first()).toBeFocused();
      const site = await siteFocus();
      expect(site).toEqual({ outline: `solid 2px ${site.colour}`, offset: "3px", shadow: "none", colour: site.colour });

      // The site's own field keeps the outline, off its edge.
      const email = page.getByLabel("Email", { exact: true });
      await email.focus();
      await page.keyboard.press("Shift+Tab");
      await page.keyboard.press("Tab");
      await expect(email).toBeFocused();
      const field = await siteFocus();
      expect(field).toEqual({ outline: `solid 2px ${field.colour}`, offset: "3px", shadow: "none", colour: field.colour });
    });
  });
}

test.describe("at a phone's width", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("Tab brings a half-hidden button in a table's scroller fully into view, its ring clear of the edge", async ({ page }) => {
    await open(page, "vibrant-mindz", THEMES["vibrant-mindz"]);
    const scroller = page.locator('[data-kit="people"] .mf-table-scroll');
    const first = page.getByRole("button", { name: "Edit Ann Example" });
    // 30px of the button showing at the scroller's right edge: Chrome leaves
    // it as it is when 20px or more shows, so only the kit's handler can help.
    await scroller.evaluate((element, name) => {
      const button = [...element.querySelectorAll("button")].find((each) => each.textContent === name);
      if (!button) throw new Error("No such button.");
      element.scrollLeft = 0;
      const offset = button.getBoundingClientRect().left - element.getBoundingClientRect().left;
      element.scrollLeft = offset - element.clientWidth + 30;
    }, "Edit Ann Example");
    const before = await first.evaluate((button) => {
      const box = button.getBoundingClientRect();
      const frame = (button.closest(".mf-table-scroll") as HTMLElement).getBoundingClientRect();
      return frame.right - box.left;
    });
    expect(before).toBeGreaterThan(20);
    expect(before).toBeLessThan(40);

    await page.getByRole("heading", { name: /^History/ }).locator("..").focus();
    // The scroller first: it slides sideways here, so it's a tab stop of its own.
    await page.keyboard.press("Tab");
    await expect(scroller).toBeFocused();
    for (const name of ["Edit Ann Example", "Edit Bo Sample", "Edit Cy Placeholder"]) {
      await page.keyboard.press("Tab");
      const button = page.getByRole("button", { name });
      await expect(button).toBeFocused();
      const room = await button.evaluate((element) => {
        const box = element.getBoundingClientRect();
        const frame = (element.closest(".mf-table-scroll") as HTMLElement).getBoundingClientRect();
        return { left: box.left - frame.left, right: frame.right - box.right };
      });
      // Its 4px ring shows on both sides: scroll-padding-inline keeps it 10px in.
      expect(room.left).toBeGreaterThanOrEqual(4);
      expect(room.right).toBeGreaterThanOrEqual(4);
    }
  });

  test("a table's scroller that slides sideways is a tab stop named by its caption, its ring drawn inside", async ({ page }) => {
    await open(page, "machined-light", THEMES["machined-light"]);
    await page.getByRole("button", { name: "Edit Cy Placeholder" }).focus();
    await page.keyboard.press("Tab");
    const scroller = page.locator('[data-kit="plain"] .mf-table-scroll');
    await expect(scroller).toBeFocused();
    await expect(scroller).toHaveAccessibleName("Sign-ins");
    expect((await focusedShadow(page)).shadow).toBe(await shadowOf(page, "--mf-shadow-focus-ring-inset"));
  });
});

test("a note sits 16px from the window's top, a failure's too, and 8px parts the two kinds", async ({ page }) => {
  await open(page, "machined-light", THEMES["machined-light"]);
  const saved = page.locator(".mf-toast", { hasText: "Saved" });
  const failed = page.locator(".mf-toast", { hasText: "That didn't work" });
  const top = (note: typeof saved) => note.evaluate((element) => element.getBoundingClientRect().top);

  await page.getByRole("button", { name: "Show a failure note" }).click();
  await expect(failed).toBeVisible();
  expect(await top(failed)).toBeCloseTo(16, 0);

  // With a note of the other kind up, the failure's is under it.
  await page.getByRole("button", { name: "Show a note" }).click();
  await expect(saved).toBeVisible();
  expect(await top(saved)).toBeCloseTo(16, 0);
  const under = await saved.evaluate((element) => element.getBoundingClientRect().bottom);
  expect((await top(failed)) - under).toBeCloseTo(8, 0);
});

// KS15 (VM Website, 2026-12-24): a file's name with no space or hyphen in it is one word to the
// browser, and a note's words went no narrower than their longest word. So the name ran out of the
// note and the window, where its end couldn't be read, and it took the note's Close with it.
test("a note breaks a word that's wider than it is, and keeps its words and its Close inside it", async ({ page }) => {
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await open(page, "machined-light", THEMES["machined-light"]);
    await page.getByRole("button", { name: "Show a long name's note" }).click();
    const note = page.locator(".mf-toast", { hasText: "is in the library." });
    await expect(note).toBeVisible();
    const drawn = await note.evaluate((element) => {
      const words = element.querySelector(".mf-toast-text");
      const close = element.querySelector("button");
      if (!words || !close) throw new Error("The note has no words or no Close.");
      // The words line by line, as drawn: a range's boxes, one for each line.
      const range = document.createRange();
      range.selectNodeContents(words);
      const lines = [...range.getClientRects()];
      // The name alone, the words up to their first space: how many lines it's on.
      const text = words.firstChild;
      if (!(text instanceof Text)) throw new Error("The note's words aren't text.");
      const name = document.createRange();
      name.setStart(text, 0);
      name.setEnd(text, text.data.indexOf(" "));
      const box = element.getBoundingClientRect();
      const button = close.getBoundingClientRect();
      return {
        nameLines: new Set([...name.getClientRects()].map((line) => Math.round(line.top))).size,
        window: document.documentElement.clientWidth,
        left: box.left,
        right: box.right,
        wordsLeft: Math.min(...lines.map((line) => line.left)),
        wordsRight: Math.max(...lines.map((line) => line.right)),
        closeLeft: button.left,
        closeRight: button.right,
      };
    });
    const at = `at ${String(width)}px`;
    // The name is broken, not cut or drawn smaller: it's on more than one line.
    expect(drawn.nameLines, `the lines the name is on ${at}`).toBeGreaterThan(1);
    // The note keeps its place, 16px from the window's edge, and everything in it is inside it.
    expect(drawn.right, `the note's edge ${at}`).toBeCloseTo(drawn.window - 16, 0);
    expect(drawn.wordsLeft, `where its words start ${at}`).toBeGreaterThanOrEqual(drawn.left);
    expect(drawn.wordsRight, `where its words end ${at}`).toBeLessThanOrEqual(drawn.right);
    expect(drawn.closeRight, `its Close ${at}`).toBeLessThanOrEqual(drawn.right);
    expect(drawn.wordsRight, `its words, clear of its Close ${at}`).toBeLessThanOrEqual(drawn.closeLeft);
    await note.getByRole("button").click({ timeout: 5_000 });
    await expect(note).toHaveCount(0);
  }
});

test("a note opens over a site's own sticky header and what the site opens over that, and its Close can be pressed", async ({ page }) => {
  // The first site's layers (VM Website): its header at 50, a panel of its own at 60.
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await open(page, "machined-light", THEMES["machined-light"]);
    await page.getByRole("button", { name: "Show a note" }).click();
    await page.getByRole("button", { name: "Show a failure note" }).click();
    await page.evaluate(() => {
      for (const [layer, height] of [
        ["50", "88px"],
        ["60", "240px"],
      ] as const) {
        const site = document.createElement("div");
        site.style.cssText = `position: fixed; inset: 0 0 auto; height: ${height}; z-index: ${layer}; background: rgb(0 0 0)`;
        document.body.append(site);
      }
    });
    for (const words of ["Saved", "That didn't work"]) {
      const note = page.locator(".mf-toast", { hasText: words });
      const uncovered = await note.evaluate((element) => {
        const { left, top, width: wide, height } = element.getBoundingClientRect();
        return element.contains(document.elementFromPoint(left + wide / 2, top + height / 2));
      });
      expect(uncovered, `"${words}" at ${String(width)}px`).toBe(true);
      await note.getByRole("button").click({ timeout: 5_000 });
      await expect(note).toHaveCount(0);
    }
  }
});

test("a note shown while a dialog is open is drawn over it, at the window's top, and its Close can be pressed", async ({ page }) => {
  // A modal dialog sits in the browser's top layer, which no z-index reaches (M33's leftover).
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await open(page, "machined-light", THEMES["machined-light"]);
    await page.getByRole("button", { name: "Open a dialog" }).click();
    const dialog = page.getByRole("dialog", { name: "Delete this role?" });
    await dialog.getByRole("button", { name: "Try it" }).click();
    const note = page.locator(".mf-toast", { hasText: "It couldn't be deleted" });
    await expect(note).toBeVisible();
    const drawn = await note.evaluate((element) => {
      const { left, top, width: wide, height } = element.getBoundingClientRect();
      return { top, uncovered: element.contains(document.elementFromPoint(left + wide / 2, top + height / 2)) };
    });
    expect(drawn.uncovered, `at ${String(width)}px`).toBe(true);
    expect(drawn.top).toBeCloseTo(16, 0);
    await note.getByRole("button").click({ timeout: 5_000 });
    await expect(note).toHaveCount(0);
    await expect(dialog).toBeVisible();
  }
});

test("a note's Close in a dialog gives the focus back to where it came from there, not the page's body (KS13)", async ({ page }) => {
  // VM Website's KS13: the focus went with the note, to the body the dialog leaves inert.
  await open(page, "machined-light", THEMES["machined-light"]);
  await page.getByRole("button", { name: "Open a dialog" }).click();
  const dialog = page.getByRole("dialog", { name: "Delete this role?" });
  const tryIt = dialog.getByRole("button", { name: "Try it" });
  await tryIt.focus();
  await page.keyboard.press("Enter");
  const close = dialog.getByRole("button", { name: "Close: It couldn't be deleted. Try again." });
  await close.focus();
  await page.keyboard.press("Enter");
  await expect(close).toHaveCount(0);
  await expect(tryIt).toBeFocused();
});

test("the save bar keeps its room below what scrolls, so Tab never leaves a control under it (WCAG 2.4.11)", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 640 });
  await open(page, "machined-light", THEMES["machined-light"]);
  const bar = page.getByRole("region", { name: "Changes not saved" });
  await expect(bar).toBeVisible();
  const { padding, height } = await bar.evaluate((element) => ({
    padding: getComputedStyle(document.documentElement).scrollPaddingBottom,
    height: Math.ceil(element.getBoundingClientRect().height),
  }));
  expect(padding).toBe(`${String(height + 24)}px`);

  await page.evaluate(() => {
    window.scrollTo(0, 0);
  });
  await page.getByRole("textbox", { name: "Setting 1" }).focus();
  for (let at = 2; at <= 6; at += 1) {
    await page.keyboard.press("Tab");
    const field = page.getByRole("textbox", { name: `Setting ${String(at)}` });
    await expect(field).toBeFocused();
    const clear = await field.evaluate((element) => {
      const top = (document.querySelector(".mf-save-bar") as HTMLElement).getBoundingClientRect().top;
      return top - element.getBoundingClientRect().bottom;
    });
    expect(clear).toBeGreaterThanOrEqual(4);
  }
});
