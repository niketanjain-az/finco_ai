import { chromium } from 'playwright';

async function testTextInput() {
  let browser = null;
  try {
    browser = await chromium.launch();
    const page = await browser.newPage();

    console.log('Navigating to localhost:5173...');
    await page.goto('http://localhost:5173', { waitUntil: 'networkidle' });
    await page.screenshot({ path: '/tmp/screenshot-1-landing.png' });
    console.log('Screenshot 1: landing page');

    // Click Start button
    console.log('Clicking Start button...');
    const startBtn = page.locator('button:has-text("Start")').first();
    await startBtn.click();

    // Wait for the app to initialize
    console.log('Waiting for app to initialize...');
    await page.waitForTimeout(2000);
    await page.screenshot({ path: '/tmp/screenshot-2-after-start.png' });
    console.log('Screenshot 2: after Start');

    // Try clicking text input toggle button
    console.log('Looking for toggle buttons...');
    const allButtons = page.locator('button');
    const count = await allButtons.count();
    console.log(`Found ${count} buttons`);

    // List button texts
    for (let i = 0; i < Math.min(count, 10); i++) {
      const text = await allButtons.nth(i).textContent();
      const title = await allButtons.nth(i).getAttribute('title');
      console.log(`  Button ${i}: text="${text}" title="${title}"`);
    }

    // Try to find the text toggle more specifically
    const textToggle = page.locator('button').filter({ has: page.locator('text=/Text.*Only|text.*input/i') });
    const isVisible = await textToggle.isVisible({ timeout: 1000 }).catch(() => false);
    console.log(`Text toggle visible: ${isVisible}`);

    // Just click the second button (likely the text toggle)
    const button2 = allButtons.nth(1);
    await button2.click({ timeout: 5000 });
    await page.waitForTimeout(500);
    await page.screenshot({ path: '/tmp/screenshot-3-after-toggle.png' });
    console.log('Screenshot 3: after toggle');

    // Look for input fields
    const inputs = page.locator('input[type="text"]');
    const inputCount = await inputs.count();
    console.log(`Found ${inputCount} text inputs`);

    if (inputCount > 0) {
      const input = inputs.first();
      console.log('Typing "hello"...');
      await input.fill('hello');
      await page.waitForTimeout(300);
      await page.screenshot({ path: '/tmp/screenshot-4-typed-hello.png' });
      console.log('Screenshot 4: typed hello');

      await input.press('Enter');
      await page.waitForTimeout(3000);
      await page.screenshot({ path: '/tmp/screenshot-5-response.png' });
      console.log('Screenshot 5: response');
    } else {
      console.log('No input fields found! Checking page structure...');
      const html = await page.content();
      console.log(html.substring(0, 500));
    }

  } catch (error) {
    console.error('Error:', error.message);
  } finally {
    if (browser) {
      await browser.close();
    }
  }
}

testTextInput();
