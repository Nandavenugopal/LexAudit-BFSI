import { expect, test } from '@playwright/test'

import {
  cleanupAudit,
  enterReviewQueue,
  recordDecision,
  seedAudit,
  signInAsReviewer,
  type SeededAudit,
} from './support'

let audit: SeededAudit

test.beforeAll(() => {
  audit = seedAudit()
})

test.afterAll(() => {
  if (audit) cleanupAudit(audit)
})

test('keeps historical data out of live operations and supports a live review journey', async ({ page }) => {
  await signInAsReviewer(page, audit)
  await page.locator('.sidebar').getByRole('button', { name: 'Overview', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
  await expect(page.getByText('Historical CFPB data is not included in operational totals.')).toBeVisible()
  await expect(page.getByText('19,495,305')).toHaveCount(0)

  await page.locator('.sidebar').getByRole('button', { name: 'Historical analytics', exact: true }).click()
  await expect(page.getByText('19,495,305')).toBeVisible()
  await expect(page.getByText('Historical reference data only')).toBeVisible()

  await page.locator('.sidebar').getByRole('button', { name: 'Live complaints', exact: true }).click()
  await expect(page.locator('tbody tr').filter({ hasText: audit.marker })).toBeVisible()

  await page.locator('.sidebar').getByRole('button', { name: 'Outcome estimate', exact: true }).click()
  await page.getByLabel('Date received').fill('2025-01-15')
  await page.getByLabel('Product', { exact: true }).fill('Credit card')
  await page.getByLabel('Issue', { exact: true }).fill('Billing dispute')
  await page.getByRole('button', { name: 'Estimate response timeliness' }).click()
  await expect(page.getByText('M5_V2')).toBeVisible()

  await enterReviewQueue(page)
  await recordDecision(page, audit, 'approved', 'Reviewed in the browser acceptance flow.')
  await page.reload()
  await enterReviewQueue(page)
  await expect(page.getByText('Decision: approved')).toBeVisible()
})
