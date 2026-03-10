# LinkedIn University Profile Scraper

This script scrapes LinkedIn profiles of university alumni, verifies their education, and exports the data to a CSV file.

It supports pluggable retriever backends (`duckduckgo`, `serper`, `serpapi`, `exa`, `tavily`) for collecting LinkedIn profile URLs before profile scraping.

URL collection fallback chain is now:
1. Preferred retriever from `RETRIEVER_PROVIDER` (if set to one of retrievers)
2. Remaining retrievers (`duckduckgo`, `serper`, `serpapi`, `exa`, `tavily`)
3. Playwright LinkedIn people search
4. Selenium LinkedIn people search (last fallback)

## Setup

1.  **Install dependencies:**
    ```bash
    pip install -r requirements.txt
    ```

2.  **Install Playwright browsers:**
    ```bash
    playwright install chromium
    ```

3.  **(Optional) Configure retriever API keys:**
    - `SERPER_API_KEY` for `serper`
    - `SERPAPI_API_KEY` for `serpapi`
    - `EXA_API_KEY` for `exa`
    - `TAVILY_API_KEY` for `tavily`

    `duckduckgo` does not require an API key.

## Usage

1.  **Configure the script:**
    Open `linkedin_university_scraper.py` and modify the configuration section at the top of the file to match your target university.

2.  **Choose retriever mode (optional):**
        - Default is fallback mode with all retrievers + browser fallbacks.
        - To prioritize one retriever first:
      ```bash
      set RETRIEVER_PROVIDER=serper
      ```
            Supported values: `all`, `linkedin`, `duckduckgo`, `serper`, `serpapi`, `exa`, `tavily`

3.  **Run the script:**
    ```bash
    python linkedin_university_scraper.py
    ```

4.  **First-time login:**
    The first time you run the script, a browser window will open. You need to log in to your LinkedIn account manually. After you log in, press Enter in the terminal to continue. The script will save your session information in `linkedin_session.json` for future runs.

5.  **Output:**
    The script will generate a `profiles.csv` file containing the scraped and verified profiles.
