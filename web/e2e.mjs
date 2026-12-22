import { chromium } from "playwright";
import { randomUUID } from "node:crypto";
const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL || "chrome",
});
try {
  const p = await browser.newPage();
  p.setDefaultTimeout(15000);
  const click = (name) => p.getByRole("button", { name, exact: true }).click();
  await p.goto(process.env.CORTEX_WEB_URL || "http://localhost:3000");
  await click("Create account");
  const email = randomUUID() + "@example.com",
    password = randomUUID();
  await p.getByLabel("Email address").fill(email);
  await p.getByLabel("Password").fill(password);
  await p.locator('form button[type="button"]').first().waitFor();
  await p.locator("form .primary").click();
  await click("New project");
  await p.getByLabel("Name", { exact: true }).fill("Atlas");
  await click("Save project");
  await click("Projects");
  await p.locator("strong").filter({ hasText: "Atlas" }).waitFor();
  await click("Memory explorer");
  await click("New memory");
  await p.getByLabel("Content").fill("Atlas uses PostgreSQL.");
  await click("Save memory");
  await p.getByText("Atlas uses PostgreSQL.").first().waitFor();
  await click("Upload");
  await p.locator("input[type=file]").setInputFiles({
    name: "plan.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Atlas uses Redis." + " ".repeat(110000)),
  });
  await click("Extract memories");
  await click("Done");
  await p.getByText("Atlas uses Redis.").first().waitFor();
  await click("Cortex chat");
  await p.getByLabel("Question").fill("What database does Atlas use?");
  await click("Ask");
  await p.getByText(/supporting memories/).waitFor();
  await click("Dashboard");
  await click("Cortex chat");
  await p.getByText(/supporting memories/).waitFor();
  p.once("dialog", (dialog) => dialog.accept());
  await click("Clear chat history");
  await p.getByText(/supporting memories/).waitFor({ state: "detached" });
  await click("Knowledge graph");
  await p.locator(".react-flow").first().waitFor();
  await click("Integrations");
  await p.getByLabel("Client name").fill("QA");
  await p.locator("select").first().selectOption({ label: "Atlas" });
  await p.getByLabel("Read shared memories").check();
  await click("Generate key");
  await click("Done");
  await click("Import & export");
  const downloaded = p.waitForEvent("download");
  await click("Download");
  const file = await downloaded;
  await p.locator("input[type=file]").setInputFiles(await file.path());
  await click("Preview import");
  await p.getByText(/Ready to import/).waitFor();
  await click("Sign out");
  await p.getByText("Welcome back").waitFor();
  await p.setViewportSize({ width: 390, height: 820 });
  await p.getByLabel("Email address").fill(email);
  await p.getByLabel("Password").fill(password);
  await p.locator("form .primary").click();
  await p.getByRole("heading", { name: "Dashboard" }).waitFor();
  await click("Switch theme");
  await click("Navigation");
  await click("Memory explorer");
  await p.getByText("Atlas uses PostgreSQL.").first().waitFor();
  if (await p.evaluate(() => document.documentElement.scrollWidth > innerWidth))
    throw new Error("Mobile layout overflow");
  console.log(
    "Registration, project, memory, upload, chat, graph, integration, backup preview, logout and mobile login passed",
  );
} finally {
  await browser.close();
}
