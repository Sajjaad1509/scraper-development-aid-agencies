import csv
from time import sleep
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup


class DevelopmentAidScraper:
    def __init__(self, url, csv_filename="donors.csv"):
        """
        Initializes the scraper with the target URL and the output CSV filename.
        """
        self.url = url
        self.csv_filename = csv_filename
        self.csv_writer = None
        self.csv_file = None
        self.driver = None # <<< Initialize driver attribute
        self.csv_headers = [
            "title", "url", "office", "address", "website",
            "sector", "description", "eligible_countries"
        ]

    def setup_csv(self):
        """
        Opens the CSV file in write mode and creates a DictWriter.
        Writes the header row.
        """
        # Using 'with' is a safer way to handle files.
        self.csv_file = open(self.csv_filename, 'w', newline='', encoding='utf-8')
        self.csv_writer = csv.DictWriter(self.csv_file, fieldnames=self.csv_headers)
        self.csv_writer.writeheader()
        print(f"CSV file '{self.csv_filename}' created and header written.")

    def write_donor_to_csv(self, donor_info):
        """
        Writes a single donor's information to the CSV file.
        """
        if donor_info.get("eligible_countries"):
            donor_info["eligible_countries"] = "; ".join(donor_info["eligible_countries"])
        self.csv_writer.writerow(donor_info)

    def run_chrome(self):
        """
        Sets up and returns a Selenium WebDriver instance.
        """
        chrome_options = Options()
        chrome_options.add_argument("--headless")
        chrome_options.add_argument('--ignore-certificate-errors')
        chrome_options.add_argument('--ignore-ssl-errors')
        chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36")
        self.driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)

    def close(self):
        """
        Cleans up resources by closing the CSV file and the web driver.
        """
        if self.csv_file:
            self.csv_file.close()
            print(f"CSV file '{self.csv_filename}' closed.")
        if self.driver:
            self.driver.quit()

    def fetch_data(self):
        self.run_chrome()
        self.setup_csv()

        donor_count = 0
        page_number = 1

        try:
            while True:
                if page_number == 1:
                    current_url = self.url
                else:
                    current_url = f"{self.url}?pageNr={page_number}"

                print(f"\n--- Scraping Page {page_number}: {current_url} ---")
                self.driver.get(current_url)

                wait = WebDriverWait(self.driver, 10)
                try:
                    donors = wait.until(EC.presence_of_all_elements_located((By.CSS_SELECTOR, 'da-search-card.ng-star-inserted')))
                    print(f"Found {len(donors)} donor cards on this page.")
                except TimeoutException:
                    print("No donor cards found on this page or page timed out. Assuming it's the end.")
                    donors = []

                if not donors:
                    print("No more donors found. Scraping complete.")
                    break

                # <<< MAJOR CHANGE: Collect URLs first to avoid navigation errors >>>
                donor_urls = []
                for donor_card in donors:
                    url = self.extract_donor_url(donor_card)
                    if url:
                        donor_urls.append(url)

                print(f"Collected {len(donor_urls)} donor URLs from this page.")

                # Now iterate through the collected URLs
                for donor_url in donor_urls:
                    try:
                        donor_info = self.fetch_donor_detail_scraper(donor_url)
                        self.write_donor_to_csv(donor_info)
                        donor_count += 1
                        print(f"  Scraped ({donor_count}): {donor_info.get('title', 'N/A')}")
                        sleep(1) # Be polite to the server
                    except Exception as e:
                        print(f"An error occurred while processing a donor at {donor_url}: {e}")
                        continue
                # <<< END OF MAJOR CHANGE >>>

                page_number += 1
        finally:
            self.close()

    def extract_donor_url(self, donor_element):
        try:
            title_element = donor_element.find_element(By.CSS_SELECTOR, '.search-card__title')
            return title_element.get_attribute('href')
        except NoSuchElementException:
            print("  Warning: Could not find title element in a donor card.")
            return None

    def fetch_donor_detail_scraper(self, donor_url):
        self.driver.get(donor_url)
        wait = WebDriverWait(self.driver, 10)

        # view_all_button = wait.until(
        #     EC.presence_of_element_located((By.CSS_SELECTOR, ".view-all-button"))
        #     EC.element_to_be_clickable((By.CSS_SELECTOR, ".view-all-button"))
        # )
        # see_more_button = wait.until(
        #     EC.presence_of_element_located((By.CSS_SELECTOR, ".text-folding-button"))
        #     EC.element_to_be_clickable((By.CSS_SELECTOR, ".text-folding-button"))
        # )
        # view_all_button.click()
        # see_more_button.click()

        def get_text_safely(by, value):
            try:
                return wait.until(EC.presence_of_element_located((by, value))).text
            except (NoSuchElementException, TimeoutException):
                return None

        title = get_text_safely(By.CSS_SELECTOR, 'h1.name span')
        office = get_text_safely(By.XPATH, "//span[text()='Office:']/following-sibling::span")
        address = get_text_safely(By.XPATH, "//span[text()='Address:']/following-sibling::span")



        # print(view_all_button.text)
        # print(see_more_button)
        sector = None
        try:
            sector_element = self.driver.find_element(By.XPATH, "//span[text()='Sectors:']/following-sibling::span")
            # print(sector_element)
            sector_outer_html = sector_element.get_attribute("outerHTML")
            sector_html = BeautifulSoup(sector_outer_html, "html.parser")
            sector = sector_html.select_one(".show-on-print").text
            # sector = sector_html.get_text_safely(By.CSS_SELECTOR, "show-on-print")
            # .get_text_safely(By.CSS_SELECTOR, "folded-text")
        except NoSuchElementException:
            sector = None

        try:
            website_element = wait.until(EC.presence_of_element_located((By.XPATH, "//span[text()='Website:']/following-sibling::span/a")))
            website = website_element.get_attribute('href')
        except (NoSuchElementException, TimeoutException):
            website = None

        description = None
        try:
            description_container = self.driver.find_element(By.CSS_SELECTOR, "div.details.description div.view-description")
            paragraphs = description_container.find_elements(By.TAG_NAME, "p")
            description = " ".join(p.text for p in paragraphs)
        except NoSuchElementException:
            description = None

        eligible_countries = None
        try:
            eligible_countries_element = self.driver.find_element(By.CSS_SELECTOR,"div.view-description.eligible-items-container")
            eligible_countries_outer_html = eligible_countries_element.get_attribute("outerHTML")
            eligible_countries_html = BeautifulSoup(eligible_countries_outer_html, "html.parser")
            eligible_countries = eligible_countries_html.select_one(".show-on-print").text
        except NoSuchElementException:
            eligible_countries = None


        return {
            "title": title, "url": donor_url, "office": office, "address": address,
            "website": website, "sector": sector, "description": description,
            "eligible_countries": eligible_countries
        }

        # Add this method inside the DevelopmentAidScraper class
    def run_test(self, number_of_donors_to_test=3):
        """
        Runs a limited test scrape to verify logic.
        It scrapes a few donors from the first page and prints the result.
        """
        print("--- RUNNING IN TEST MODE ---")
        self.run_chrome()

        # We will not write to the main CSV, but we can print the data
        # If you want to test CSV writing, call self.setup_csv() here.

        print(f"Navigating to the main donors page: {self.url}")
        self.driver.get(self.url)

        donor_urls_to_test = []
        try:
            # Wait for the main container of donor cards to be present
            wait = WebDriverWait(self.driver, 15)
            donor_cards = wait.until(EC.presence_of_all_elements_located((By.CSS_SELECTOR, 'da-search-card.ng-star-inserted')))

            print(f"Found {len(donor_cards)} donor cards on the first page.")

            # Get URLs for the first few donors
            for i in range(min(number_of_donors_to_test, len(donor_cards))):
                url = self.extract_donor_url(donor_cards[i])
                if url:
                    donor_urls_to_test.append(url)

            print(f"Will test scraping for these {len(donor_urls_to_test)} URLs: {donor_urls_to_test}")

            # Now, scrape the details for each test URL
            for url in donor_urls_to_test:
                print(f"\n--- Testing URL: {url} ---")
                donor_info = self.fetch_donor_detail_scraper(url)

                # Pretty-print the dictionary for easy reading
                print("--- SCRAPED DATA ---")
                for key, value in donor_info.items():
                    print(f"  {key}: {value}")
                print("--------------------")

        except Exception as e:
            print(f"An error occurred during the test run: {e}")
        finally:
            print("\n--- TEST MODE FINISHED ---")
            self.close()

def start_scraping_process():
    url = 'https://www.developmentaid.org/donors'
    output_filename = 'development_aid_donors.csv'
    scraper = DevelopmentAidScraper(url, csv_filename=output_filename)

    print("Starting the scraper...")
    scraper.fetch_data()
    print(f"Process finished. Data saved to {output_filename}")

# This is the original function for the full scrape
def start_scraping_process():
    url = 'https://www.developmentaid.org/donors'
    output_filename = 'development_aid_donors.csv'
    scraper = DevelopmentAidScraper(url, csv_filename=output_filename)

    print("Starting the full scraper...")
    scraper.fetch_data()
    print(f"Process finished. Data saved to {output_filename}")

# <<< NEW: This is the function to run our test >>>
def run_scraper_in_test_mode():
    url = 'https://www.developmentaid.org/donors'
    # We don't need to specify a CSV file unless we want to test writing
    scraper = DevelopmentAidScraper(url)
    scraper.run_test(number_of_donors_to_test=3) # Test with 3 donors

if __name__ == "__main__":
    start_scraping_process()
    # run_scraper_in_test_mode()
