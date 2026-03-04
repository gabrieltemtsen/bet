from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import os

def debug():
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--window-size=1440,900")
    opts.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=opts)
    try:
        print("Navigating to PinUp Africa...")
        driver.get("https://pinup.africa/")
        time.sleep(5)
        
        driver.save_screenshot("screenshots/debug_landing.png")
        print("Saved debug_landing.png")
        
        try:
            xpath = "//*[contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),'log in') or contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),'login') or contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),'sign in')]"
            buttons = driver.find_elements(By.XPATH, xpath)
            for b in buttons:
                print(f"Found login-like element: tag={b.tag_name}, text={b.text}, class={b.get_attribute('class')}")
            
            # Click Login button to open modal
            btn = WebDriverWait(driver, 5).until(EC.element_to_be_clickable((By.XPATH, xpath)))
            driver.execute_script("arguments[0].scrollIntoView(true);", btn)
            time.sleep(1)
            driver.execute_script("arguments[0].click();", btn)
            print("Clicked login button")
            time.sleep(3)
        except Exception as e:
            print("No login button found or click failed:", e)

        driver.save_screenshot("screenshots/debug_modal.png")
        print("Saved debug_modal.png")
        with open("screenshots/page_source.html", "w") as f:
            f.write(driver.page_source)
        print("Saved page_source.html")
        
    finally:
        driver.quit()

if __name__ == "__main__":
    os.makedirs("screenshots", exist_ok=True)
    debug()
