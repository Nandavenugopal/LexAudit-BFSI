import { readFileSync } from 'node:fs'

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

test('exports persisted audit and review data as JSON and CSV', async ({ page }) => {
  await signInAsReviewer(page, audit)
  await recordDecision(page, audit, 'needs_information', 'Please add the missing dates.')
  await page.reload()
  await page.locator('.sidebar').getByRole('button', { name: /Review queue/ }).click()
  await expect(page.getByText('Decision: needs_information')).toBeVisible()

  await page.getByRole('button', { name: 'Reports' }).click()

  const jsonDownload = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export JSON' }).click()
  const jsonFile = await jsonDownload
  const json = readFileSync(await jsonFile.path() as string, 'utf8')
  expect(json).toContain(audit.marker)
  expect(json).toContain('needs_information')
  expect(json).toContain('Please add the missing dates.')

  const csvDownload = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export CSV' }).click()
  const csvFile = await csvDownload
  const csv = readFileSync(await csvFile.path() as string, 'utf8')
  expect(csv).toContain(audit.marker)
  expect(csv).toContain('needs_information')
  expect(csv).toContain('Please add the missing dates.')
})
