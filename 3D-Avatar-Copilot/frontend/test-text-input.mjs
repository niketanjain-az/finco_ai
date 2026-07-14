import { chromium } from 'playwright';

async function testTextInput() {
  let browser = null;
  try {
    browser = await chromium.launch();
    const page = await browser.newPage();

    console.log('Navigating to localhost:5173...');
    await page.goto('http://localhost:5173', { waitUntil: 'networkidle' });

    // Click Start button
    console.log('Clicking Start button...');
    const startBtn = page.locator('button:has-text("Start")').first();
    await startBtn.click();

    // Wait for the app to initialize
    console.log('Waiting for app to initialize...');
    await page.waitForTimeout(2000);

    // Look for text input - we might need to click text input toggle
    console.log('Looking for text input field...');

    // Try clicking text input toggle button
    const toggleBtn = page.locator('button[title*="ext"], button[aria-label*="ext"]').first();
    const isToggleVisible = await toggleBtn.isVisible({ timeout: 500 }).catch(() => false);

    if (isToggleVisible) {
      console.log('Clicking text input toggle...');
      await toggleBtn.click();
      await page.waitForTimeout(500);
    }

    // Test queries
    const queries = ['hello', 'hi', 'some junk'];

    for (const query of queries) {
      console.log(`\nTesting query: "${query}"`);

      // Find the input field
      const input = page.locator('input[type="text"]').first();
      await input.focus();
      await input.fill(query);

      console.log(`  Typed: "${query}"`);
      await page.waitForTimeout(300);

      // Press Enter to send
      await input.press('Enter');
      console.log(`  Sent query`);

      // Wait for response
      await page.waitForTimeout(3000);

      // Take screenshot
      const filename = `/tmp/claude-1002/-home-niketanjain-Downloads-cortex-rag-admin-panel/68046da3-7c5c-463a-b6ba-3e3c4920710b/scratchpad/screenshot-${query}.png`;
      await page.screenshot({ path: filename });
      console.log(`  Screenshot saved: screenshot-${query}.png`);
    }

    console.log('\nTest complete!');

  } catch (error) {
    console.error('Error:', error);
  } finally {
    if (browser) {
      await browser.close();
    }
  }
}

testTextInput();
