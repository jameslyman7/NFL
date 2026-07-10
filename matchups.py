import os
import time
import pandas as pd
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException
from selenium.webdriver.common.by import By
from selenium.webdriver.edge.service import Service
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

# Specify the path to the Edge WebDriver
service = Service('C:/Webdrivers/msedgedriver.exe')
driver = webdriver.Edge(service=service)

driver.get('https://www.vegasinsider.com/nfl/schedules/')
wait = WebDriverWait(driver, 10)

time.sleep(7)

results = []

# Identify elements to scrape
elements = driver.find_elements(By.XPATH, "//html/body/section/section/article/div[2]/div/div/div")
num_elements = len(elements)

i = 1
while i <= num_elements:
    try:
        # Wait for the element to be visible before grabbing data
        wait.until(EC.visibility_of_element_located((By.XPATH, f"//html/body/section/section/article/div[2]/div/div/div[{i}]")))

        data = {
            "date": driver.find_element(By.XPATH, f"/html/body/section/section/article/div[2]/div/div/div[{i}]/div[1]/a").text,
            "team_name": driver.find_element(By.XPATH, f"/html/body/section/section/article/div[2]/div/div/div[{i}]/div[2]/div[1]/div/span/a/span").text,
            "home_team": driver.find_element(By.XPATH, f"/html/body/section/section/article/div[2]/div/div/div[{i}]/div[3]/div[1]/div/span/a/span").text,
            "value1": driver.find_element(By.XPATH, f"/html/body/section/section/article/div[2]/div/div/div[{i}]/div[2]/div[2]/span").text,
            "value2": driver.find_element(By.XPATH, f"/html/body/section/section/article/div[2]/div/div/div[{i}]/div[3]/div[2]/span").text,
        }
        results.append(data)
        print(f"Successfully scraped: {data['team_name']} on {data['date']}")
    except Exception as e:
        print(f"Error scraping index {i}: {e}")

    i += 1

# Create the DataFrame
df = pd.DataFrame(results)

# Clean up values (remove extra spaces/formatting symbols often found in sports data)
df['value1'] = df['value1'].str.replace(r'[^0-9.\+\-/]', '', regex=True)
df['value2'] = df['value2'].str.replace(r'[^0-9.\+\-/]', '', regex=True)

print("\n--- Final DataFrame ---")
print(df.head())

# You can uncomment the line below to save it automatically as a CSV
df.to_csv("matchup_data.csv", index=False)

driver.quit()
