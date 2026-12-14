import { test, expect } from '@playwright/test'

test.describe('Authentication Flows', () => {
  test('should render the login interface with credentials form', async ({ page }) => {
    await page.goto('/login')
    
    // Verify inputs exist
    const emailInput = page.locator('input[type="email"]')
    const passwordInput = page.locator('input[type="password"]')
    const submitButton = page.locator('button[type="submit"]')
    
    await expect(emailInput).toBeVisible()
    await expect(passwordInput).toBeVisible()
    await expect(submitButton).toBeVisible()
  })

  test('should display validation feedback on empty submission', async ({ page }) => {
    await page.goto('/login')
    const submitButton = page.locator('button[type="submit"]')
    await submitButton.click()
    
    // Page should remain on /login and not crash
    expect(page.url()).toContain('/login')
  })

  test('should render forgot-password and reset-password routes cleanly', async ({ page }) => {
    await page.goto('/forgot-password')
    await expect(page.locator('input[type="email"]')).toBeVisible()

    await page.goto('/reset-password')
    await expect(page.locator('input[type="password"]').first()).toBeVisible()
  })

  test('should register a new email/password, sign out, and sign back in', async ({ page }) => {
    test.setTimeout(90000)
    const unique = `${Date.now()}_${Math.floor(Math.random() * 1000)}`
    const newEmail = `newuser_${unique}@example.com`
    const newPassword = 'NewUserPass123!'

    await page.goto('/login')
    await page.getByRole('button', { name: /Create New Account/i }).click()

    await page.getByPlaceholder('Jane Doe').fill('New Tester')
    await page.getByPlaceholder('jane@organization.com').fill(newEmail)
    await page.getByPlaceholder('Acme Enterprise Technologies').fill(`New Workspace ${unique}`)
    await page.locator('input[type="password"]').fill(newPassword)
    await page.getByRole('button', { name: /Create Account & Launch/i }).click()

    await expect(page).toHaveURL(/\/dashboard/, { timeout: 30000 })
    await expect(page.getByRole('heading', { name: /Dashboard Overview/i })).toBeVisible({ timeout: 25000 })

    // Sign out cleanly and confirm return to /login
    const logoutPromise = page.waitForResponse(
      (resp) => resp.url().includes('/auth/logout') && resp.request().method() === 'POST'
    )
    await page.getByRole('button', { name: /Sign Out/i }).click()
    const logoutResp = await logoutPromise
    expect(logoutResp.status()).toBe(200)
    await expect(page).toHaveURL(/\/login/, { timeout: 15000 })

    // Sign back in manually with the newly created email & password
    await page.locator('input[type="email"]').fill(newEmail.toUpperCase())
    await page.locator('input[type="password"]').fill(newPassword)
    await page.locator('form button[type="submit"]').click()

    await expect(page).toHaveURL(/\/dashboard/, { timeout: 30000 })
    await expect(page.getByRole('heading', { name: /Dashboard Overview/i })).toBeVisible({ timeout: 25000 })
  })
})
