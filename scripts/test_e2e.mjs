import { chromium } from "playwright";
import { spawn, execSync } from "child_process";

function killPid(pid) {
  try {
    if (process.platform === "win32") {
      execSync(`taskkill /PID ${pid} /T /F`, { stdio: "ignore" });
    } else {
      process.kill(pid, "SIGKILL");
    }
  } catch {}
}

async function waitForHttp(url, timeoutMs = 25000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(url);
      if (res.status === 200) return true;
    } catch {}
    await new Promise((r) => setTimeout(r, 600));
  }
  throw new Error(`Timeout waiting for ${url} after ${timeoutMs}ms`);
}

async function runE2E() {
  console.log("==================================================");
  console.log("=== RUNNING REAL PLAYWRIGHT END-TO-END TEST ===");
  console.log("==================================================");

  console.log("[1/6] Starting FastAPI backend on :8000...");
  const pythonCmd = process.platform === "win32" ? "python.exe" : "python";
  const backend = spawn(
    pythonCmd,
    ["-m", "uvicorn", "app.main:app", "--port", "8000"],
    {
      cwd: "./backend",
      // "testing" enables the test-only endpoint that returns verification codes.
      env: { ...process.env, APP_ENV: "testing" },
    },
  );

  console.log("[2/6] Starting Next.js production server on :3000...");
  const frontend = spawn(process.execPath, [
    "./node_modules/next/dist/bin/next",
    "start",
  ]);

  let browser;
  try {
    console.log("[3/6] Waiting for backend (/health) and frontend (/login)...");
    await waitForHttp("http://localhost:8000/health", 25000);
    console.log("  -> Backend is healthy.");
    await waitForHttp("http://localhost:3000/login", 25000);
    console.log("  -> Frontend is ready.");

    // Launch Playwright browser
    console.log("[4/6] Launching Playwright browser...");
    try {
      browser = await chromium.launch({ channel: "msedge", headless: true });
    } catch {
      browser = await chromium.launch({ headless: true });
    }

    const context = await browser.newContext();
    const page = await context.newPage();

    // CSP and Console Event Tracking across entire journey
    const consoleLogs = [];
    const ignoredConsoleErrors = [];
    const unexpectedErrors = [];
    const cspViolations = [];

    // Inject securitypolicyviolation DOM listener
    await page.addInitScript(() => {
      window.__cspViolations = [];
      document.addEventListener("securitypolicyviolation", (e) => {
        window.__cspViolations.push({
          blockedURI: e.blockedURI,
          violatedDirective: e.violatedDirective,
          originalPolicy: e.originalPolicy,
          sourceFile: e.sourceFile,
          lineNumber: e.lineNumber,
        });
      });
    });

    page.on("console", (msg) => {
      const text = msg.text();
      consoleLogs.push(`[${msg.type().toUpperCase()}] ${text}`);
      if (msg.type() === "error") {
        if (
          text.includes("Content Security Policy") ||
          text.includes("violates") ||
          text.includes("CSP")
        ) {
          cspViolations.push(`Console CSP Error: ${text}`);
        } else if (text.includes("401") || text.includes("Unauthorized")) {
          // Expected: on initial unauthenticated mount, AuthContext invokes silent refresh
          ignoredConsoleErrors.push({
            message: text,
            reason:
              "Expected unauthenticated 401 on initial mount before session cookie is established.",
          });
        } else {
          unexpectedErrors.push(text);
        }
      }
    });

    page.on("pageerror", (err) => {
      if (
        err.message.includes("Content Security Policy") ||
        err.message.includes("violates") ||
        err.message.includes("CSP")
      ) {
        cspViolations.push(`PageError CSP: ${err.message}`);
      } else {
        unexpectedErrors.push(err.message);
      }
    });

    const testTimestamp = Date.now();
    const testEmail = `e2e_user_${testTimestamp}@test.com`;
    const testPassword = "Password123456!";
    const testName = `Playwright User ${testTimestamp.toString().slice(-4)}`;

    // STEP 1: Registration
    console.log(`[5/6] Step 1: Registering new user (${testEmail})...`);
    await page.goto("http://localhost:3000/register", { waitUntil: "load" });
    await page.fill('input[type="text"]', testName);
    await page.fill('input[type="email"]', testEmail);
    await page.fill('input[type="password"]', testPassword);
    await page.click('button[type="submit"]');

    // Wait for redirect to dashboard
    await page.waitForURL("http://localhost:3000/", { timeout: 10000 });
    console.log("  -> Registered and redirected to dashboard successfully.");

    // STEP 2: Verify Dashboard renders
    console.log(
      "  -> Step 2: Verifying dashboard render and profile display...",
    );
    await page.waitForSelector(`text=${testName}`, { timeout: 8000 });
    console.log("  -> User profile confirmed on dashboard.");

    // STEP 2.5: Email Verification Flow
    console.log(
      "  -> Step 2.5: Verifying email verification banner and confirmation flow...",
    );
    const banner = page.locator('div[data-testid="verification-banner"]');
    await banner.waitFor({ state: "visible", timeout: 8000 });
    console.log(
      "  -> 'Verify your email' banner is displayed for unverified user.",
    );

    // Open email verification modal
    await page.click('button[data-testid="verify-email-banner-btn"]');
    await page.waitForSelector('div[role="dialog"]', { timeout: 5000 });

    // Request code
    console.log("  -> Requesting email verification code...");
    await page.click('button:has-text("Send code")');
    await page.waitForSelector("text=Code sent", {
      timeout: 8000,
    });

    // Read code via test-only mechanism
    console.log("  -> Reading code via test-only helper endpoint...");
    const codeRes = await fetch(
      `http://localhost:8000/api/v1/verification/test-last-code?channel=email&email=${encodeURIComponent(testEmail)}`,
    );
    if (!codeRes.ok) {
      throw new Error(
        `Failed to retrieve test code from backend: ${codeRes.statusText}`,
      );
    }
    const { code } = await codeRes.json();
    console.log(`  -> Retrieved test verification code: ${code}`);

    // Enter code and submit
    await page.fill('input[data-testid="verification-code-input"]', code);
    await page.click('button[data-testid="confirm-verification-btn"]');

    // Wait for modal to close and verification banner to disappear
    await banner.waitFor({ state: "detached", timeout: 8000 });
    console.log(
      "  -> Email successfully verified and banner disappeared from dashboard!",
    );

    // STEP 3: Logout to test login flow
    console.log("  -> Step 3: Testing logout...");
    await page.click('button[title="Sign out"]');
    await page.waitForURL("http://localhost:3000/login", { timeout: 8000 });
    console.log("  -> Successfully logged out and redirected to /login.");

    // STEP 4: Login with newly created credentials
    console.log("  -> Step 4: Logging back in with credentials...");
    await page.fill('input[type="email"]', testEmail);
    await page.fill('input[type="password"]', testPassword);
    await page.click('button[type="submit"]');
    await page.waitForURL("http://localhost:3000/", { timeout: 10000 });
    await page.waitForSelector(`text=${testName}`, { timeout: 8000 });
    console.log("  -> Successfully logged in and landed on dashboard.");

    // STEP 5: Add a personal bill
    console.log("  -> Step 5: Adding a personal bill...");
    await page.click('button:has-text("Add bill")');
    await page.waitForSelector('div[role="dialog"]', { timeout: 5000 });

    const billTitle = `E2E Internet ${testTimestamp.toString().slice(-4)}`;
    const billAmount = "1200.00";
    await page.fill('input[placeholder="Electricity"]', billTitle);
    await page.fill('input[placeholder="2450"]', billAmount);
    await page.fill(
      'input[placeholder="https://..."]',
      "https://www.netflix.com/youraccount",
    );
    await page.click('div[role="dialog"] button[type="submit"]');

    // Wait for modal to close and bill to appear in list
    await page.waitForSelector(`text=${billTitle}`, { timeout: 8000 });
    console.log(`  -> Bill '${billTitle}' added and visible in the list.`);

    // STEP 6: Open Pay link and confirm "Did you pay?"
    console.log("  -> Step 6: Opening Pay link and confirming payment...");
    // Keep external test offline-safe if a popup tab opens.
    await context.route("https://www.netflix.com/**", (route) =>
      route.abort("blockedbyclient"),
    );
    context.on("page", (popup) => {
      popup.close().catch(() => {});
    });

    const billCard = page.locator("li", { hasText: billTitle });
    const payLink = billCard.locator('a:has-text("Pay")');
    await payLink.waitFor({ state: "visible", timeout: 5000 });
    await payLink.click();

    await page.waitForSelector('div[role="dialog"]:has-text("Did you pay?")', {
      timeout: 8000,
    });

    // Paste a receipt, extract details, and attach a small PNG proof image
    await page.click('div[role="dialog"] button:has-text("Paste receipt")');
    await page.fill(
      'div[role="dialog"] textarea',
      "Paid ₹1,200.00 on 02 Jan 2027\nUPI transaction ID: E2ETXN99887766",
    );
    await page.click('div[role="dialog"] button:has-text("Read receipt")');
    await page.waitForSelector("text=E2ETXN99887766", { timeout: 4000 });
    const tinyPng = Buffer.from([
      0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0x00, 0x00, 0x00, 0x0d,
      0x49, 0x48, 0x44, 0x52, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01,
      0x08, 0x02, 0x00, 0x00, 0x00, 0x90, 0x77, 0x53, 0xde,
    ]);
    await page.setInputFiles('div[role="dialog"] input[type="file"]', {
      name: "receipt.png",
      mimeType: "image/png",
      buffer: tinyPng,
    });

    await page.click('div[role="dialog"] button:has-text("Yes, I paid")');
    await page.waitForSelector('div[role="dialog"]', {
      state: "detached",
      timeout: 8000,
    });

    // Switch to the "All" filter to see paid and next-period bills too
    console.log(
      "  -> Switching to 'All' bills view to inspect settled state...",
    );
    await page.click('button:text-is("All")');
    await page.waitForTimeout(500);

    // Verify paid bill card now shows Marked paid + proof reference and opens stored image
    const paidCard = billCard.filter({ hasText: "Marked paid" });
    await paidCard.waitFor({ state: "visible", timeout: 8000 });
    await paidCard.locator("text=E2ETXN99887766").waitFor({ state: "visible" });
    await paidCard.locator('button:has-text("View receipt")').click();
    await page.waitForSelector('div[role="dialog"] img[src^="blob:"]', {
      timeout: 8000,
    });
    await page.click('div[role="dialog"] button[aria-label="Close"]');
    await page.waitForSelector('div[role="dialog"]', { state: "detached" });
    console.log("  -> Bill card updated to 'Marked paid', reference and receipt image verified.");

    // STEP 6.5: Family Members screen (invite + WhatsApp link + cancel)
    console.log("  -> Step 6.5: Verifying Family Members screen and invite flow...");
    await page.click('header button:has-text("Family")');
    await page.click('nav button:has-text("Members")');
    await page.waitForSelector('[data-testid="members-list"]', { timeout: 8000 });
    await page.fill('input[aria-label="Email to invite"]', "friend.e2e@example.com");
    await page.click('button:has-text("Invite")');
    await page.waitForSelector('[data-testid="invite-link"]', { timeout: 8000 });
    const waHref = await page.locator('a:has-text("Share on WhatsApp")').getAttribute("href");
    if (!waHref || !waHref.startsWith("https://wa.me/?text=")) {
      throw new Error(`Unexpected WhatsApp link: ${waHref}`);
    }
    page.once("dialog", (d) => d.accept());
    await page.click('button:has-text("Cancel")');
    await page.waitForSelector("text=Pending invites", { state: "detached" });
    console.log("  -> Members list, WhatsApp share link, and invite cancellation verified.");

    // STEP 7: Final Logout
    console.log("  -> Step 7: Final sign out...");
    await page.click('button[title="Sign out"]');
    await page.waitForURL("http://localhost:3000/login", { timeout: 8000 });
    console.log("  -> Successfully signed out at end of scenario.");

    // Retrieve any DOM securitypolicyviolation events captured
    const domCspEvents = await page.evaluate(
      () => window.__cspViolations || [],
    );
    for (const evt of domCspEvents) {
      cspViolations.push(
        `DOM CSP Violation: directive=${evt.violatedDirective}, blockedURI=${evt.blockedURI}, file=${evt.sourceFile}:${evt.lineNumber}`,
      );
    }

    console.log("\n=== CSP & JOURNEY INTEGRITY AUDIT ===");
    console.log(`Total Console Messages Captured: ${consoleLogs.length}`);
    console.log(
      `Total Ignored Errors (Allowed): ${ignoredConsoleErrors.length}`,
    );
    ignoredConsoleErrors.forEach((item, idx) => {
      console.log(
        `  [Ignored #${idx + 1}] "${item.message}" -> Reason: ${item.reason}`,
      );
    });
    console.log(`Total Unexpected Errors: ${unexpectedErrors.length}`);
    if (unexpectedErrors.length > 0) {
      unexpectedErrors.forEach((e) =>
        console.log(`  [Unexpected Error]: ${e}`),
      );
    }
    console.log(`Total CSP Violations Detected: ${cspViolations.length}`);

    if (cspViolations.length > 0) {
      console.error(
        "\n❌ CRITICAL: CSP VIOLATIONS DETECTED DURING USER JOURNEY:",
      );
      cspViolations.forEach((v) => console.error(`  - ${v}`));
      throw new Error(
        `Test failed with ${cspViolations.length} CSP violation(s)`,
      );
    } else {
      console.log(
        "✅ ZERO CSP VIOLATIONS across entire end-to-end user journey!",
      );
    }

    console.log("\n==================================================");
    console.log("🎉 ALL E2E USER JOURNEY STEPS PASSED SUCCESSFULLY!");
    console.log("==================================================");
  } finally {
    if (browser) await browser.close();
    console.log("[6/6] Shutting down child backend and frontend processes...");
    killPid(backend.pid);
    killPid(frontend.pid);
  }
}

runE2E().catch((err) => {
  console.error("\n❌ E2E TEST FAILED:", err);
  process.exit(1);
});
