"""Find available Search Option values after setting Search Type."""
from playwright.sync_api import sync_playwright
import time

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()

        page.goto('https://floridaucc.com/search', wait_until='domcontentloaded')
        time.sleep(3)

        # Accept terms
        print("Accepting terms...")
        checkbox = page.locator('input[type="checkbox"]').first
        if checkbox.is_visible():
            checkbox.check()
            time.sleep(1)

        next_btn = page.locator('button:has-text("Next")').first
        if next_btn.is_visible():
            next_btn.click()
            time.sleep(3)

        # Set Search Type
        print("\nSetting Search Type...")
        search_type = page.locator('div:has(> input[name="searchOptionType"])').first
        if search_type.is_visible():
            search_type.click()
            time.sleep(2)
            menu = page.locator('[role="listbox"]').first
            option = menu.locator('text="Organization/Individual Debtor Name"').first
            option.click()
            time.sleep(3)  # Extra time for form to update
            print("✓ Search Type set")

        # NOW open Search Option dropdown and list ALL options
        print("\nOpening Search Option dropdown...")
        search_option = page.locator('div:has(> input[name="searchOptionSubOption"])').first
        if search_option.is_visible():
            search_option.click()
            time.sleep(2)

            # Find the opened menu/listbox
            menu = page.locator('[role="listbox"]').first
            if menu.is_visible():
                print("\n✓ Search Option dropdown opened")

                # Get all option elements
                options = menu.locator('[role="option"]').all()
                print(f"\nFound {len(options)} options:")
                for i, opt in enumerate(options, 1):
                    text = opt.text_content().strip()
                    print(f"  {i}. '{text}'")

                # Also try getting the raw menu text
                menu_text = menu.text_content()
                print(f"\nFull menu text:\n{menu_text}")

        print("\n" + "="*70)
        print("Browser will stay open for 60 seconds for manual inspection")
        print("="*70)
        time.sleep(60)

        browser.close()


if __name__ == "__main__":
    main()
