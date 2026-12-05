import { expect, test } from '@playwright/test'

test('public landing, sign-in and sign-up pages use the responsive design system', async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 768 })
  await page.goto('/')

  await expect(page.getByRole('heading', { name: /From complaint signals/ })).toBeVisible()
  const landingLayout = await page.evaluate(() => ({
    header: getComputedStyle(document.querySelector('.public-header')!).display,
    hero: getComputedStyle(document.querySelector('.public-hero')!).gridTemplateColumns,
    cardWidth: document.querySelector('.public-hero-card')!.getBoundingClientRect().width,
    kickerColor: getComputedStyle(document.querySelector('.hero-kicker')!).color,
  }))
  expect(landingLayout.header).toBe('flex')
  expect(landingLayout.hero.split(' ').length).toBe(2)
  expect(landingLayout.cardWidth).toBeGreaterThan(300)
  expect(landingLayout.kickerColor).toBe('rgb(29, 101, 93)')

  await page.locator('.public-header-actions').getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Welcome back' })).toBeVisible()
  const signInLayout = await page.evaluate(() => {
    const card = document.querySelector('.auth-card')!.getBoundingClientRect()
    const input = document.querySelector('.auth-form input')!.getBoundingClientRect()
    return { cardWidth: card.width, inputWidth: input.width, inputHeight: input.height }
  })
  expect(signInLayout.cardWidth).toBeGreaterThan(400)
  expect(signInLayout.cardWidth).toBeLessThan(500)
  expect(signInLayout.inputWidth).toBeLessThan(signInLayout.cardWidth)
  expect(signInLayout.inputHeight).toBeGreaterThanOrEqual(44)
  expect(signInLayout.inputHeight).toBeLessThanOrEqual(47)

  await page.locator('.auth-switch').getByRole('button', { name: 'Create an account' }).click()
  await expect(page.getByRole('heading', { name: 'Create your account' })).toBeVisible()
  await expect(page.locator('.auth-form input')).toHaveCount(3)

  await page.setViewportSize({ width: 390, height: 844 })
  const mobileLayout = await page.evaluate(() => ({
    documentWidth: document.documentElement.scrollWidth,
    viewportWidth: document.documentElement.clientWidth,
    cardWidth: document.querySelector('.auth-card')!.getBoundingClientRect().width,
  }))
  expect(mobileLayout.documentWidth).toBeLessThanOrEqual(mobileLayout.viewportWidth)
  expect(mobileLayout.cardWidth).toBeLessThanOrEqual(mobileLayout.viewportWidth - 24)

  await page.locator('.public-header .brand').click()
  await expect(page.getByRole('heading', { name: /From complaint signals/ })).toBeVisible()
  const mobileHero = await page.evaluate(() => ({
    documentWidth: document.documentElement.scrollWidth,
    viewportWidth: document.documentElement.clientWidth,
    cardWidth: document.querySelector('.public-hero-card')!.getBoundingClientRect().width,
  }))
  expect(mobileHero.documentWidth).toBeLessThanOrEqual(mobileHero.viewportWidth)
  expect(mobileHero.cardWidth).toBeLessThanOrEqual(mobileHero.viewportWidth - 24)
})
