import asyncio
import random
import time
from loguru import logger
from playwright.async_api import async_playwright
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_exponential
import os
import warnings
from selectolax.parser import HTMLParser
from retrievers import search_linkedin_profiles

warnings.filterwarnings("ignore", category=ResourceWarning)

# Config
logger.add(
    "scraper_debug.log",
    rotation="1 MB",
    encoding="utf-8",
    level="DEBUG",
    backtrace=True,
    diagnose=True,
)
UNIVERSITY_NAME = "Sri Krishna College of Engineering and Technology"
# UPDATED: Use Keyword Search (Broad) + Verification (Strict)
# "schoolFilter" was returning 0 results. Keywords is more reliable.
SCHOOL_PEOPLE_URL = 'https://www.linkedin.com/search/results/people/?keywords=Sri%20Krishna%20College%20of%20Engineering%20and%20Technology&origin=GLOBAL_SEARCH_HEADER'
MAX_PROFILES_TO_COLLECT = 50
MAX_CONCURRENT_PAGES = 3
BASE_DELAY_MS = 3000
SESSION_STATE_PATH = "linkedin_session.json"
RETRIEVER_PROVIDER = os.getenv("RETRIEVER_PROVIDER", "linkedin").strip().lower()
RETRIEVER_FALLBACK_ORDER = ["duckduckgo", "serper", "serpapi", "exa", "tavily"]

async def setup_browser():
    playwright = await async_playwright().start()
    # UPDATED: Headless=False to avoid detection
    browser = await playwright.chromium.launch(headless=False)
    
    if os.path.exists(SESSION_STATE_PATH):
        logger.info(f"Loading session from {SESSION_STATE_PATH}")
        context = await browser.new_context(storage_state=SESSION_STATE_PATH)
    else:
        logger.warning("Manual login required")
        context = await browser.new_context()
        page = await context.new_page()
        await page.goto("https://www.linkedin.com/login")
        print("Please log in manually, then press Enter here...")
        input()
        await context.storage_state(path=SESSION_STATE_PATH)
        await page.close()
    
    return context

async def collect_profile_urls_from_linkedin_search(page, base_search_url, max_profiles):
    seen_urls = set()
    page_num = 1
    logger.info(
        f"[Playwright Fallback] Starting LinkedIn search pagination | target={max_profiles}"
    )
    
    while len(seen_urls) < max_profiles:
        url = f"{base_search_url}&page={page_num}"
        logger.info(f"Navigating to Page {page_num}: {url}")
        
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_timeout(random.uniform(3000, 5000))
            
            # Scroll to ensure all elements render
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await page.wait_for_timeout(2000)
            
            # Robust Selectors for Search Results
            potential_selectors = [
                "li.reusable-search__result-container a.app-aware-link",
                "div[data-view-name='people-search-result'] > a",  # New structure seen in debug
                "div.entity-result__item a.app-aware-link"
            ]
            
            links = []
            for sel in potential_selectors:
                found = await page.query_selector_all(sel)
                if found:
                    links.extend(found)
                    logger.info(f"Found {len(found)} links using selector: {sel}")
            
            if not links:
                logger.warning(f"No results found on page {page_num}. Stopping.")
                
                # Debug dump if first page fails
                if page_num == 1:
                    with open("debug_search_page.html", "w", encoding="utf-8") as f:
                        f.write(await page.content())
                break
            
            new_found = 0
            for link in links:
                href = await link.get_attribute("href")
                if href and "/in/" in href:
                    clean_url = href.split("?")[0]
                    if clean_url not in seen_urls:
                        seen_urls.add(clean_url)
                        new_found += 1
                        
            logger.info(f"Page {page_num}: Found {new_found} new profiles. Total: {len(seen_urls)}")
            
            if new_found == 0:
                logger.info("No new unique profiles found on this page. Stopping.")
                break
                
            page_num += 1
            await asyncio.sleep(random.uniform(2, 5))
            
        except Exception as e:
            logger.error(f"Error on page {page_num}: {e}")
            break
    
    logger.info(
        f"[Playwright Fallback] Completed LinkedIn search fallback | total_urls={len(seen_urls)}"
    )
    return list(seen_urls)[:max_profiles]


def collect_profile_urls_from_retriever(provider, university_name, max_profiles):
    start = time.perf_counter()
    logger.info(
        f"[Retriever:{provider}] Starting query for '{university_name}' | max={max_profiles}"
    )
    try:
        urls = search_linkedin_profiles(
            university_name=university_name,
            provider=provider,
            max_results=max_profiles,
        )
        elapsed = time.perf_counter() - start
        logger.info(
            f"[Retriever:{provider}] Completed | urls={len(urls)} | elapsed={elapsed:.2f}s"
        )
        return urls
    except Exception as e:
        elapsed = time.perf_counter() - start
        logger.error(
            f"[Retriever:{provider}] Failed after {elapsed:.2f}s | reason={e}"
        )
        return []


def _load_linkedin_cookies_for_selenium(driver):
    if not os.path.exists(SESSION_STATE_PATH):
        logger.warning("[Selenium Fallback] No session state found. Cookie injection skipped.")
        return

    try:
        import json

        with open(SESSION_STATE_PATH, "r", encoding="utf-8") as f:
            storage_state = json.load(f)

        cookies = storage_state.get("cookies", [])
        linkedin_cookies = [c for c in cookies if "linkedin.com" in c.get("domain", "")]

        if not linkedin_cookies:
            logger.warning("[Selenium Fallback] No LinkedIn cookies in session state.")
            return

        driver.get("https://www.linkedin.com/")
        injected = 0
        for cookie in linkedin_cookies:
            cookie_payload = {
                "name": cookie.get("name"),
                "value": cookie.get("value"),
                "domain": cookie.get("domain"),
                "path": cookie.get("path", "/"),
            }

            expires = cookie.get("expires")
            if isinstance(expires, (int, float)) and expires > 0:
                cookie_payload["expiry"] = int(expires)

            same_site = cookie.get("sameSite")
            if same_site in {"Strict", "Lax", "None"}:
                cookie_payload["sameSite"] = same_site

            try:
                driver.add_cookie(cookie_payload)
                injected += 1
            except Exception:
                continue

        logger.info(f"[Selenium Fallback] Injected LinkedIn cookies: {injected}")
    except Exception as e:
        logger.warning(f"[Selenium Fallback] Cookie injection failed: {e}")


def collect_profile_urls_with_selenium(base_search_url, max_profiles):
    start = time.perf_counter()
    logger.info(
        f"[Selenium Fallback] Starting Selenium-based collection | target={max_profiles}"
    )

    try:
        from selenium import webdriver
        from selenium.webdriver.common.by import By
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        from webdriver_manager.chrome import ChromeDriverManager
    except Exception as e:
        logger.error(f"[Selenium Fallback] Selenium dependencies unavailable: {e}")
        return []

    seen_urls = set()
    page_num = 1
    driver = None

    try:
        options = Options()
        options.add_argument("--start-maximized")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)

        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)

        _load_linkedin_cookies_for_selenium(driver)

        while len(seen_urls) < max_profiles:
            url = f"{base_search_url}&page={page_num}"
            logger.info(f"[Selenium Fallback] Navigating page {page_num}: {url}")
            driver.get(url)
            time.sleep(random.uniform(3, 5))

            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(2)

            links = driver.find_elements(By.CSS_SELECTOR, "a[href*='/in/']")
            logger.info(f"[Selenium Fallback] Page {page_num} raw links={len(links)}")

            new_found = 0
            for link in links:
                href = link.get_attribute("href")
                if href and "/in/" in href:
                    clean_url = href.split("?")[0].rstrip("/")
                    if clean_url not in seen_urls:
                        seen_urls.add(clean_url)
                        new_found += 1

            logger.info(
                f"[Selenium Fallback] Page {page_num} new={new_found} total={len(seen_urls)}"
            )

            if new_found == 0:
                logger.warning(
                    "[Selenium Fallback] No new URLs on current page. Stopping selenium fallback."
                )
                break

            page_num += 1

        elapsed = time.perf_counter() - start
        logger.info(
            f"[Selenium Fallback] Completed | urls={len(seen_urls)} | elapsed={elapsed:.2f}s"
        )
        return list(seen_urls)[:max_profiles]
    except Exception as e:
        elapsed = time.perf_counter() - start
        logger.error(f"[Selenium Fallback] Failed after {elapsed:.2f}s | reason={e}")
        return []
    finally:
        if driver:
            driver.quit()


async def collect_profile_urls(context, base_search_url, max_profiles):
    preferred_provider = RETRIEVER_PROVIDER
    fallback_chain = []

    if preferred_provider and preferred_provider not in {"all", "linkedin"}:
        fallback_chain.append(preferred_provider)

    for provider in RETRIEVER_FALLBACK_ORDER:
        if provider not in fallback_chain:
            fallback_chain.append(provider)

    logger.info(f"Fallback chain (retrievers): {fallback_chain}")

    for provider in fallback_chain:
        urls = collect_profile_urls_from_retriever(provider, UNIVERSITY_NAME, max_profiles)
        if urls:
            logger.success(
                f"URL collection succeeded via retriever '{provider}' | collected={len(urls)}"
            )
            return urls

    logger.warning("All retrievers failed/empty. Falling back to Playwright LinkedIn search.")
    page = await context.new_page()
    try:
        urls = await collect_profile_urls_from_linkedin_search(page, base_search_url, max_profiles)
    finally:
        await page.close()

    if urls:
        logger.success(f"URL collection succeeded via Playwright fallback | collected={len(urls)}")
        return urls

    logger.warning("Playwright fallback returned no URLs. Falling back to Selenium (last fallback).")
    urls = await asyncio.to_thread(collect_profile_urls_with_selenium, base_search_url, max_profiles)
    if urls:
        logger.success(f"URL collection succeeded via Selenium fallback | collected={len(urls)}")
        return urls

    logger.error("All URL collection strategies failed. No profile URLs collected.")
    return []

def parse_education(html_content, target_university):
    parser = HTMLParser(html_content)
    target_lower = target_university.lower()
    
    found_affiliation = False
    matched_schools = []
    
    # Robust search: find section.artdeco-card where text starts with "Education" or "Experience"
    for section in parser.css("section.artdeco-card"):
        # Check first 100 chars for title
        header_text = section.text(strip=True)[:100].lower()
        
        is_relevant_section = "education" in header_text or "experience" in header_text
        
        if is_relevant_section:
            section_text = section.text(strip=True)
            section_text_lower = section_text.lower()
            
            # Check for target university in this section
            if target_lower in section_text_lower or "skcet" in section_text_lower:
                found_affiliation = True
                matched_schools.append(target_university) # simplified, we just know it matched
                # We could extract exact substring but verification is binary for now
    
    if not found_affiliation:
        return {'has_match': False, 'matched_schools': [], 'raw_education': "No matching affiliation found"}

    return {
        'has_match': True,
        'matched_schools': matched_schools,
        'raw_education': "Found match in Education or Experience"
    }

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10))
async def scrape_profile(page, url):
    await page.goto(url, wait_until="domcontentloaded", timeout=45000)
    await page.wait_for_timeout(3000)
    return await page.content()

async def scrape_and_verify_profiles(context, profile_urls):
    results = []
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_PAGES)
    
    async def process_url(url):
        async with semaphore:
            page = await context.new_page()
            try:
                html = await scrape_profile(page, url)
                if not html:
                    return
                
                if not results:
                    with open("debug_profile.html", "w", encoding="utf-8") as f:
                        f.write(html)
                
                education_data = parse_education(html, UNIVERSITY_NAME)
                
                parser = HTMLParser(html)
                
                # FIXED: Use css() not css_select()
                name = parser.css_first("h1.text-heading-xlarge") or parser.css_first("h1")
                name = name.text(strip=True) if name else "Unknown"
                
                headline = parser.css_first(".text-body-medium.break-words")
                headline = headline.text(strip=True) if headline else ""
                
                # Save ALL profiles, even if no match found (as per user request)
                # We trust the source (School People Page) implies affiliation, verification confirms it.
                
                results.append({
                    "profile_url": url,
                    "full_name": name,
                    "headline": headline,
                    "has_university_match": education_data['has_match'],
                    "matched_schools": ", ".join(education_data['matched_schools']),
                    "raw_education_text": education_data['raw_education'],
                    "scraped_at": pd.Timestamp.now().isoformat()
                })
                
                if education_data['has_match']:
                    logger.success(f"✓ {name}")
                else:
                    logger.warning(f"⚠️ {name} - Saved (No explicit text match)")
                
            except Exception as e:
                logger.error(f"Failed {url}: {e}")
            finally:
                await page.close()
                await asyncio.sleep(random.uniform(1, 2))
    
    await asyncio.gather(*(process_url(url) for url in profile_urls))
    return results

def save_to_csv(results):
    if not results:
        logger.warning("No verified profiles")
        return
    
    df = pd.DataFrame(results)
    filename = "skcet_profiles.csv"
    
    try:
        df.to_csv(filename, index=False)
        logger.success(f"Saved {len(results)} SKCET alumni → {filename}")
    except PermissionError:
        timestamp = int(pd.Timestamp.now().timestamp())
        new_filename = f"skcet_profiles_{timestamp}.csv"
        logger.warning(f"⚠️ Could not write to {filename} (File open?). Saving to {new_filename} instead.")
        df.to_csv(new_filename, index=False)
        logger.success(f"Saved {len(results)} SKCET alumni → {new_filename}")

async def main():
    logger.info("=== SKCET Alumni Scraper ===")
    logger.info(f"Retriever mode preference: {RETRIEVER_PROVIDER}")
    
    context = await setup_browser()
    
    urls = await collect_profile_urls(context, SCHOOL_PEOPLE_URL, MAX_PROFILES_TO_COLLECT)
    
    logger.info(f"📋 Collected {len(urls)} URLs")
    
    if urls:
        results = await scrape_and_verify_profiles(context, urls)
        save_to_csv(results)
    
    await context.close()
    logger.success("✅ Done")

if __name__ == "__main__":
    asyncio.run(main())
