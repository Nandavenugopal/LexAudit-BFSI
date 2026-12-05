import { mkdirSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, test, type Page } from '@playwright/test'

import { cleanupAudit, seedAudit, signInAsReviewer, type SeededAudit } from './support'

let audit: SeededAudit

test.beforeAll(() => {
  audit = seedAudit()
})

test.afterAll(() => {
  if (audit) cleanupAudit(audit)
})

const screenshotDirectory = process.env.LEXAUDIT_E2E_SCREENSHOT_DIR
  ? resolve(process.env.LEXAUDIT_E2E_SCREENSHOT_DIR)
  : resolve(dirname(fileURLToPath(import.meta.url)), '..', 'screenshots', 'ui-redesign')
const screenNames = [
  'Overview',
  'Live complaints',
  'Outcome estimate',
  'Regulatory analysis',
  'Review queue',
  'Reports',
]

async function openScreen(page: Page, name: string, mobile: boolean) {
  if (mobile) {
    await page.getByRole('button', { name: 'Open navigation' }).click()
  }
  const navigationButton = name === 'Review queue'
    ? page.locator('.sidebar').getByRole('button', { name: /^Review queue(?:\s+\d+)?$/ })
    : page.locator('.sidebar').getByRole('button', { name, exact: true })
  await navigationButton.click()
  await expect(page.locator('h1')).toHaveText(name)
}

test('captures desktop and mobile views of all six workspace screens', async ({ page }) => {
  mkdirSync(screenshotDirectory, { recursive: true })
  await page.setViewportSize({ width: 1440, height: 1000 })
  await signInAsReviewer(page, audit)

  for (const name of screenNames) {
    await openScreen(page, name, false)
    await page.screenshot({ path: resolve(screenshotDirectory, `desktop-${name.toLowerCase().replaceAll(' ', '-')}.png`) })
  }

  await page.setViewportSize({ width: 390, height: 844 })
  for (const name of screenNames) {
    await openScreen(page, name, true)
    const widths = await page.evaluate(() => ({
      document: document.documentElement.scrollWidth,
      viewport: document.documentElement.clientWidth,
    }))
    expect(widths.document).toBeLessThanOrEqual(widths.viewport)
    await page.screenshot({ path: resolve(screenshotDirectory, `mobile-${name.toLowerCase().replaceAll(' ', '-')}.png`) })
  }
})
