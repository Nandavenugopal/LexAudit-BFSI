import { expect, test } from '@playwright/test'

import {
  cleanupAudit,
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

test('rejects invalid access and persists a reviewer decision across reload and sign-out', async ({ page }) => {
  await signInAsReviewer(page, audit, true)
  await expect(page.getByText(`Audit #${audit.id}`)).toBeVisible()
  await recordDecision(page, audit, 'escalated', 'Escalated by the E2E test.')

  await page.reload()
  await page.locator('.sidebar').getByRole('button', { name: /Review queue/ }).click()
  await expect(page.getByText('Decision: escalated')).toBeVisible()
  await page.locator('.sidebar').getByRole('button', { name: /Sign out/ }).click()

  const protectedStatus = await page.evaluate(async () => {
    const response = await fetch('/api/reviews/decisions', { credentials: 'include' })
    return response.status
  })
  expect(protectedStatus).toBe(401)
  await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible()
})
