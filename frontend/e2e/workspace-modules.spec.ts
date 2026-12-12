import { test, expect, Page } from '@playwright/test'

async function signInAsAdmin(page: Page) {
  await page.goto('/login')
  await page.locator('button[type="submit"]').first().click()
  await page.waitForURL('**/dashboard', { timeout: 25000 })
}

test.describe('Team Chat, Workflows & Settings End-to-End', () => {
  test('should connect Team Chat WebSocket and send a real-time message', async ({ page }) => {
    await signInAsAdmin(page)
    await page.goto('/chat')

    // Wait for channel list to hydrate and WebSocket badge inside ChatWindow header to connect
    await expect(page.getByText(/participants/i).first()).toBeVisible({ timeout: 20000 })
    await expect(page.locator('main').getByText('Live', { exact: true })).toBeVisible({ timeout: 15000 })

    const msgInput = page.getByPlaceholder('Type a message...')
    const testMsg = `E2E Live WS Message ${Date.now()}`
    await msgInput.fill(testMsg)
    await msgInput.press('Enter')

    await expect(page.getByText(testMsg).first()).toBeVisible({ timeout: 15000 })
  })

  test('should render Workflows builder and Settings tabs smoothly', async ({ page }) => {
    await signInAsAdmin(page)

    await page.goto('/workflows')
    await expect(page.getByText(/Active Automation Pipelines/i)).toBeVisible({ timeout: 20000 })
    await expect(page.getByText(/High-Value Order Auto-Dispatch/i).first()).toBeVisible()

    await page.goto('/settings')
    await expect(page.getByRole('heading', { name: /System Settings/i })).toBeVisible({ timeout: 20000 })
    await page.getByRole('button', { name: /Security/i }).first().click()
    await expect(page.getByRole('button', { name: /General/i }).first()).toBeVisible()
  })
})
