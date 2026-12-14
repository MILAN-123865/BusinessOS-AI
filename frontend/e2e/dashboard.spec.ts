import { test, expect } from '@playwright/test'

test.describe('Dashboard Navigation & Workspaces', () => {
  test('should sign in and load the dashboard and navigation sidebar', async ({ page }) => {
    await page.goto('/login')

    // Enter Super Admin credentials (admin@example.com / Admin123!)
    await page.locator('input[type="email"]').fill('admin@example.com')
    await page.locator('input[type="password"]').fill('Admin123!')
    const submitBtn = page.locator('form button[type="submit"]').first()
    await submitBtn.click()

    await page.waitForURL('**/dashboard', { timeout: 25000 })

    // Check main layout container
    const main = page.locator('main, [role="main"]').first()
    await expect(main).toBeVisible()

    // Check sidebar navigation links
    const sidebar = page.locator('aside, nav').first()
    await expect(sidebar).toBeVisible()
  })
})
