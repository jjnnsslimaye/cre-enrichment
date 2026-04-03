"""Find the Result Set Selection widget on Florida UCC form."""
from playwright.sync_api import sync_playwright
import time

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()

        print("="*70)
        print("FINDING RESULT SET SELECTION WIDGET")
        print("="*70)

        page.goto('https://floridaucc.com/search', wait_until='domcontentloaded')
        time.sleep(3)

        # Accept terms
        print("\nStep 1: Accepting terms...")
        checkbox = page.locator('input[type="checkbox"]').first
        if checkbox.is_visible():
            checkbox.check()
            time.sleep(1)

        next_btn = page.locator('button:has-text("Next")').first
        if next_btn.is_visible():
            next_btn.click()
            time.sleep(3)
            print("   ✓ Terms accepted")

        #Set Search Type
        print("\nStep 2: Setting Search Type...")
        search_type = page.locator('div:has(> input[name="searchOptionType"])').first
        if search_type.is_visible():
            search_type.click()
            time.sleep(2)
            menu = page.locator('[role="listbox"]').first
            if menu.is_visible():
                option = menu.locator('text="Organization/Individual Debtor Name"').first
                option.click()
                time.sleep(3)  # Wait for form to update
                print("   ✓ Search Type set")

        # Set Search Option
        print("\nStep 3: Setting Search Option...")
        search_option = page.locator('div:has(> input[name="searchOptionSubOption"])').first
        if search_option.is_visible():
            search_option.click()
            time.sleep(2)
            option = page.locator('text="Filed/Lapsed Actual Debtor Name List"').first
            option.click()
            time.sleep(3)  # Wait for form to update/reveal more options
            print("   ✓ Search Option set")

        # Now look for Result Set Selection
        print("\nStep 4: Looking for Result Set Selection widget...")
        print("\nChecking for text containing 'Result Set', 'Standard', or 'Proximity'...")

        body_text = page.locator('body').text_content()
        if 'Result Set' in body_text:
            print("   ✓ Found 'Result Set' text on page!")

        # Look for all visible labels, headers, and text elements
        all_text_elements = page.locator('label, h1, h2, h3, h4, h5, h6, span, div').all()
        result_set_elements = []
        for elem in all_text_elements:
            if elem.is_visible():
                text = elem.text_content().strip()
                if 'Result Set' in text or 'result set' in text.lower():
                    result_set_elements.append((elem, text))

        if result_set_elements:
            print(f"\nFound {len(result_set_elements)} elements with 'Result Set':")
            for i, (elem, text) in enumerate(result_set_elements[:5]):
                print(f"  {i+1}. {text[:100]}")

        # Look for radio buttons or dropdowns near "Result Set"
        print("\nLooking for form controls (radio/select/dropdown)...")

        # Radio buttons
        radios = page.locator('input[type="radio"]').all()
        visible_radios = [r for r in radios if r.is_visible()]
        print(f"\nFound {len(visible_radios)} visible radio buttons:")
        for i, radio in enumerate(visible_radios):
            name = radio.get_attribute('name') or '(no name)'
            value = radio.get_attribute('value') or '(no value)'
            checked = radio.is_checked()
            # Try to find associated label
            radio_id = radio.get_attribute('id')
            label_text = ""
            if radio_id:
                label = page.locator(f'label[for="{radio_id}"]').first
                if label.is_visible():
                    label_text = label.text_content().strip()
            print(f"  {i+1}. name={name}, value={value}, checked={checked}, label='{label_text}'")

        # Check for additional dropdowns
        print("\nLooking for additional select/dropdown widgets...")
        all_inputs = page.locator('input[name]').all()
        for inp in all_inputs:
            if inp.is_visible():
                name = inp.get_attribute('name')
                if name and ('search' in name.lower() or 'category' in name.lower() or 'result' in name.lower()):
                    print(f"  Input found: name='{name}'")

        print("\n" + "="*70)
        print("MANUAL INSPECTION")
        print("="*70)
        print("Please look for 'Result Set Selection' widget in the browser")
        print("It should have options like 'Standard' and 'Proximity'")
        print("\nBrowser will stay open for 60 seconds...")
        time.sleep(60)

        browser.close()


if __name__ == "__main__":
    main()
