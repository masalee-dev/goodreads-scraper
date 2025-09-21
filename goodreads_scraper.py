from importlib.metadata import metadata

import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
import random
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import re
import json
from urllib.parse import urljoin, urlparse
import logging

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class GoodreadsAutobiographyScraper:
    def __init__(self, use_selenium=True):
        """
        Inirialize the scraper with optional Selenium WebDriver
        :param use_selenium: True or False
        """
        self.base_url = "https://www.goodreads.com"
        self.autobiography_url = "https://www.goodreads.com/shelf/show/autobiography"
        self.use_selenium = use_selenium
        self.driver = None
        self.session = requests.Session()

        # Headers to mimic a real browser
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connecting': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        }

        if self.use_selenium:
            self.setup_selenium()

    def setup_selenium(self):
        """Setup Selenium WebDriver with Chrome options"""
        try:
            chrome_options = Options()
            chrome_options.add_argument('--headless') # Run in background
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            chrome_options.add_argument('--disable-blink-features=AutomationControlked')
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)
            chrome_options.add_argument(f'user-agent={self.headers["User-Agent"]}')

            self.driver = webdriver.Chrome(options=chrome_options)
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined}")
            logger.info("Selenium WebDriver initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Selenium: {e}")
            self.use_selenium = False

    def get_page_with_selenium(self, url, wait_time=10):
        """Get page content using Selenium"""
        if not self.driver:
            return None
        try:
            self.driver.get(url)
            time.sleep(random.uniform(2, 4)) # Random delay

            # Wait for books to load
            WebDriverWait(self.driver, wait_time).until(
                EC.presence_of_element_located((By.CLASS_NAME, "bookTitle"))
            )

            return self.driver.page_source
        except TimeoutException:
            logger.warning(f"Timeout loading page: {url}")
            return None
        except Exception as e:
            logger.error(f"Error loading page with Selenium: {e}")
            return None

    def get_page_with_requests(self, url):
        """Get page content using requests"""
        try:
            response = self.session.get(url, headers=self.headers, timeout=10)
            response.raise_for_status()
            time.sleep(random.uniform(1, 3)) # Random delay
            return response.text
        except Exception as e:
            logger.error(f"Error fetching page with requests {e}")
            return None

    def extract_book_links(self, html_content):
        """Extract book links from shelf page"""
        soup = BeautifulSoup(html_content, 'html.parser')
        book_links = []

        # Find all book title links
        book_elements = soup.find_all('a', class_='bookTitle')

        for element in book_elements:
            if element and element.get('href'):
                full_url = urljoin(self.base_url, element['href'])
                book_links.append(full_url)

        logger.info(f"Found {len(book_links)} book links")
        return book_links

    def get_all_book_links(self, max_pages=10):
        """Get all book links from multiple pages"""
        all_links = []
        page = 1

        while page <= max_pages:
            url = f"{self.autobiography_url}?page={page}"
            logger.info(f"Scraping page {page}: {url}")

            if self.use_selenium:
                html_content = self.get_page_with_selenium(url)
            else:
                html_content = self.get_page_with_requests(url)

            if not html_content:
                logger.warning(f"No content retrieved for page {page}")
                break

            links = self.extract_book_links(html_content)

            if not links:
                logger.info(f"No more books found on page {page}")
                break

            all_links.extend(links)
            page += 1

            # Random delay between pages
            time.sleep(random.uniform(2, 5))

        # Remove duplicates
        unique_links = list(set(all_links))
        logger.info(f"Total unique book links found: {len(unique_links)}")
        return unique_links

    def extract_book_metadata(self, book_url):
        """Extract detailed metadata from a book page"""
        logger.info(f"Extracting metadata from: {book_url}")

        if self.use_selenium:
            html_content = self.get_page_with_selenium(book_url)
        else:
            html_content = self.get_page_with_requests(book_url)

        if not html_content:
            return None

        soup = BeautifulSoup(html_content, 'html.parser')

        # Initialized metadata dictionary
        metadata = {
            'Book Title': '',
            'Original Title': '',
            'Author': '',
            'First Publish Date': '',
            'Number of Ratings': 0,
            'Number of Reviews': 0,
            'Average Rating Score': 0.0,
            'Short Description': '',
            'Language': '',
            'ISBN': '',
            'URL': book_url
        }

        try:
            # Book Title
            title_elem = soup.find('h1', {'data-testid': 'bookTitle'}) or soup.find('h1', class_='gr-h1')
            if title_elem:
                metadata['Book Title'] = title_elem.get_text(strip=True)

            # Author
            author_elem = soup.find('span', {'data-testid': 'name'}) or soup.find('a', class_='authorName')
            if author_elem:
                metadata['Author'] = author_elem.get_text(strip=True)

            # Ratings and Reviews
            rating_elem = soup.find('div', {'data-testid': 'RatingStatistics'})
            if rating_elem:
                # Average rating
                avg_rating = rating_elem.find('div', class_='RatingStatistics_rating')
                if avg_rating:
                    rating_text = avg_rating.get_text(strip=True)
                    rating_match = re.search(r'(\d+\.?\d*)', rating_text)
                    if rating_match:
                        metadata['Average Rating Score'] = float(rating_match.group(1))

                # Number of ratings and reviews
                stats_text = rating_elem.get_text()
                ratings_match = re.search(r'([\d,]+)\s+ratings?', stats_text)
                reviews_match = re.search(r'([\d,]+)\s+reviews?', stats_text)

                if ratings_match:
                    metadata['Number of Ratings'] = int(ratings_match.group(1).replace(',', ''))
                if reviews_match:
                    metadata['Number of Reviews'] = int(reviews_match.group(1).replace(',', ''))

            # Publication date
            pub_date_elem = soup.find('p', {'data-testid': 'publicationInfo'})
            if pub_date_elem:
                pub_text = pub_date_elem.get_text(strip=True)
                date_match = re.search(r'(\d{4})', pub_text)
                if date_match:
                    metadata['First Publish Date'] = date_match.group(1)

            # Description
            desc_elem = soup.fin('div', {'data-testid': 'description'}) or soup.find('div', id='description')
            if desc_elem:
                desc_spans = desc_elem.fing_all('span')
                if desc_spans:
                    description = desc_spans[0].get_text(strip=True)[:500] # Limit to 500 character
                    metadata['Short Description'] = description

            # ISBN
            isbn_elem = soup.find('span', string=re.compile(r'ISBN'))
            if isbn_elem:
                isbn_parent = isbn_elem.find_parent()
                if isbn_parent:
                    isbn_text = isbn_parent.get_text()
                    isbn_match = re.search(r'(\d{10,13})', isbn_text)
                    if isbn_match:
                        metadata['ISBN'] = isbn_match.group(1)

            # Language (if available)
            lang_elem = soup.find('div', string=re.compile(r'Language'))
            if lang_elem:
                lang_parent = lang_elem.find_parent()
                if lang_parent:
                    lang_text = lang_parent.get_text()
                    if 'English' in lang_text:
                        metadata['Language'] = 'English'

        except Exception as e:
            logger.error(f"Error extracting metadata from {book_url}: {e}")

        return metadata

    def scrape_all_books(self, max_pages=5, max_books=None):
        """Main method to scrape all autobiography books"""
        logger.info("Starting Goodreads autobiography scraping...")

        # Gett all book links
        book_links = self.get_all_book_links(max_pages)

        if max_books:
            book_links = book_links[:max_books]

        # Extract metadata for each book
        all_books_data = []

        for i, link in enumerate(book_links, 1):
            logger.info(f"Processing book {i}/{len(book_links)}")

            metadata = self.extract_book_metadata(link)

            if metadata:
                all_books_data.append(metadata)

            # Longer delay between book requests to be respectful
            time.sleep(random.uniform(3, 6))

            # Save progress every 10 books
            if i % 10 == 0:
                self.save_to_csv(all_books_data, f'autobiography_books_progress_{i}.csv')

        logger.info(f"Scraping completed. Total books collected: {len(all_books_data)}")
        return all_books_data

    def save_to_csv(self, books_data, filename='autobiography_books.csv'):
        """Save books data to CSV file"""
        if not books_data:
            logger.warning("No data to save")
            return

        df = pd.DataFrame(books_data)
        df.to_csv(filename, index=False, encoding='utf-8')
        logger.info(f"Data saved to {filename}")

        # Print summary statistics
        print(f"\nData Summary:")
        print(f"Total books: {len(df)}")
        print(f"Books with ratings: {len(df[df['Number of Ratings'] > 0])}")
        print(f"Average rating: {df[df['Average Rating Score'] > 0]['Average Rating Score'].mean():.2f}")
        print(f"Books with ISBN: {len(df[df['ISBN'] != ''])}")

    def cleanup(self):
        """Close Selenium driver"""
        if self.driver:
            self.driver.quit()
            logger.info("Selenium driver closed")

def main():
    """Main execution function"""
    # Initialize scraper (set use_selenium=False if you don't have ChromeDriver)
    scraper = GoodreadsAutobiographyScraper(use_selenium=True)

    try:
        # Scrape books (adjust max_pages and max books as needed)
        books_data = scraper.scrape_all_books(max_pages=2, max_books=10) # Limit for testing

        # Save final results
        scraper.save_to_csv(books_data, 'goodreads_autobiography_books.csv')

    except KeyboardInterrupt:
        logger.info("Scraping interrupted by user")
    except Exception as e:
        logger.error(f"An error occurred: {e}")
    finally:
        scraper.cleanup()

if __name__ == "__main__":
    main()