"""
Download service for PDF files using Selenium
Refactored from module2_download.py
"""

import glob
import hashlib
import json
import os
import platform
import re
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse

import requests

from core.config import config
from core.state import DownloadResult
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.wait import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager
from webdriver_manager.core.driver_cache import DriverCacheManager

# Project-local cache directory — avoids touching C:\Users\<user>\.wdm and
# eliminates [WinError 5] 拒绝访问 errors when the server CWD lacks write
# permission on the user-home dot-folder.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_WDM_CACHE_DIR = _PROJECT_ROOT / ".wdm_cache"
_WDM_CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _get_chromedriver_path() -> str:
    """Return the path to a working chromedriver executable.

    webdriver-manager 4.0.1 has a known bug on Chrome 115+ where the cached
    ``binary_path`` in ``drivers.json`` can point to
    ``THIRD_PARTY_NOTICES.chromedriver`` instead of ``chromedriver.exe``
    because the archive layout changed and the filename-matching heuristic
    in ``DriverCacheManager.__get_binary`` matches the notices file first.

    This function:
    1. Uses a project-local ``DriverCacheManager`` so the cache never touches
       ``~/.wdm`` (fixing the WinError 5 permission issue).
    2. Falls back to searching for ``chromedriver*.exe`` in the same directory
       when the returned path is not an executable.
    3. Patches the corrupted ``drivers.json`` entry in both the project cache
       and the legacy ``~/.wdm`` cache so subsequent calls return the right
       path immediately.
    """
    cache_manager = DriverCacheManager(root_dir=str(_WDM_CACHE_DIR))
    raw_path = ChromeDriverManager(cache_manager=cache_manager).install()

    # Normalise Windows path separators
    raw_path = str(Path(raw_path))

    if platform.system() == "Windows" and not raw_path.lower().endswith(".exe"):
        driver_dir = os.path.dirname(raw_path)
        exe_candidates = glob.glob(os.path.join(driver_dir, "chromedriver*.exe"))
        if exe_candidates:
            fixed_path = exe_candidates[0]
            _patch_wdm_cache(cache_manager, fixed_path)
            return fixed_path

    return raw_path


def _patch_wdm_cache(cache_manager: DriverCacheManager, correct_path: str) -> None:
    """Overwrite the stale binary_path entry in drivers.json files."""

    def _fix_json(json_path: str) -> None:
        if not os.path.exists(json_path):
            return
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            changed = False
            for key, meta in data.items():
                if "chromedriver" in key and meta.get("binary_path", "").endswith(
                    "THIRD_PARTY_NOTICES.chromedriver"
                ):
                    meta["binary_path"] = correct_path
                    changed = True
            if changed:
                with open(json_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
        except Exception:
            pass  # Non-fatal — next run will just re-resolve

    # Fix the project-local cache
    _fix_json(cache_manager._drivers_json_path)
    # Also fix the legacy user-home cache if it exists
    legacy_json = os.path.join(os.path.expanduser("~"), ".wdm", "drivers.json")
    _fix_json(legacy_json)


class DownloadService:
    """Service for downloading PDFs using Selenium with retry mechanism"""

    def __init__(
        self, headless: Optional[bool] = None, download_dir: Optional[str] = None
    ):
        self.headless = headless if headless is not None else config.headless
        self.download_dir = download_dir or str(config.download_dir)
        self.timeout = config.download_timeout
        self.driver: Optional[webdriver.Chrome] = None

    def setup_driver(self) -> webdriver.Chrome:
        """Setup Chrome WebDriver with download configurations."""
        chrome_options = Options()

        # Ensure absolute path
        download_dir = os.path.abspath(self.download_dir)
        Path(download_dir).mkdir(parents=True, exist_ok=True)

        # Download preferences
        prefs = {
            "download.default_directory": download_dir,
            "download.prompt_for_download": False,
            "download.directory_upgrade": True,
            "safebrowsing.enabled": True,
            "plugins.always_open_pdf_externally": True,
            "profile.default_content_settings.popups": 0,
        }
        chrome_options.add_experimental_option("prefs", prefs)

        if self.headless:
            chrome_options.add_argument("--headless=new")

        # Additional Chrome options
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--disable-software-rasterizer")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option("useAutomationExtension", False)
        chrome_options.add_argument(
            "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )

        # Resolve driver path via project-local cache (avoids WinError 5 on ~/.wdm)
        driver_path = _get_chromedriver_path()
        service = Service(driver_path)
        driver = webdriver.Chrome(service=service, options=chrome_options)

        # Allow CDP-controlled downloads (works even in headless mode)
        driver.execute_cdp_cmd(
            "Page.setDownloadBehavior",
            {"behavior": "allow", "downloadPath": download_dir},
        )
        return driver

    def wait_for_download_complete(
        self, expected_filename: Optional[str] = None
    ) -> Optional[str]:
        """Wait for download to complete and return filename"""
        start_time = time.time()

        while time.time() - start_time < self.timeout:
            files = os.listdir(self.download_dir)

            # Check for .crdownload files (Chrome incomplete downloads)
            if any(f.endswith(".crdownload") for f in files):
                time.sleep(1)
                continue

            # Look for PDF files
            pdf_files = [f for f in files if f.endswith(".pdf")]
            if pdf_files:
                # Return the most recently modified PDF
                pdf_files.sort(
                    key=lambda f: os.path.getmtime(os.path.join(self.download_dir, f)),
                    reverse=True,
                )
                return pdf_files[0]

            time.sleep(1)

        return None

    def calculate_md5(self, file_path: str) -> str:
        """Calculate MD5 hash of file"""
        hash_md5 = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()

    def _is_direct_pdf_url(self, url: str) -> bool:
        """Check if URL directly returns PDF content by examining Content-Type header."""
        try:
            # Try HEAD request first (lightweight)
            response = requests.head(url, timeout=10, allow_redirects=True)
            content_type = response.headers.get("Content-Type", "").lower()
            if "application/pdf" in content_type:
                return True
        except Exception:
            pass

        try:
            # Fallback to GET request if HEAD fails
            response = requests.get(url, timeout=10, stream=True)
            content_type = response.headers.get("Content-Type", "").lower()
            if "application/pdf" in content_type:
                return True
        except Exception:
            pass

        return False

    def _extract_filename_from_response(
        self, response: requests.Response, original_url: str
    ) -> str:
        """Extract filename from response headers or URL."""
        filename = None

        # 1. Try Content-Disposition header
        content_disp = response.headers.get("Content-Disposition", "")
        if "filename=" in content_disp:
            match = re.search(r'filename="?([^"]+)"?', content_disp)
            if match:
                filename = match.group(1)

        # 2. Try URL path
        if not filename:
            parsed = urlparse(original_url)
            path = parsed.path
            if path:
                basename = os.path.basename(path)
                if basename and "." in basename:
                    filename = basename

        # 3. Generate default filename from URL hash
        if not filename:
            url_hash = hashlib.md5(original_url.encode()).hexdigest()[:8]
            filename = f"download_{url_hash}.pdf"

        # Ensure .pdf extension
        if not filename.lower().endswith(".pdf"):
            filename += ".pdf"

        return filename

    def _download_direct_pdf(
        self, url: str, destination_dir: str, start_time: float
    ) -> DownloadResult:
        """Download PDF directly using requests with Selenium cookies for authentication."""
        try:
            # Setup driver to get cookies (some PDFs require authentication)
            self.driver = self.setup_driver()

            # Navigate to URL to establish session/cookies
            self.driver.get(url)

            # Wait for potential redirects
            time.sleep(2)
            current_url = self.driver.current_url

            # Get cookies for requests session
            cookies = self.driver.get_cookies()
            session = requests.Session()
            for cookie in cookies:
                session.cookies.set(cookie["name"], cookie["value"])

            # Get User-Agent from browser
            user_agent = self.driver.execute_script("return navigator.userAgent;")

            # Close driver early - we don't need it anymore
            self.driver.quit()
            self.driver = None

            # Build headers to mimic browser
            headers = {
                "User-Agent": user_agent,
                "Referer": url,
                "Accept": "application/pdf,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            }

            # Download PDF content
            response = session.get(current_url, headers=headers, stream=True, timeout=60)

            if response.status_code != 200:
                return DownloadResult(
                    success=False,
                    file_path=None,
                    md5=None,
                    size_bytes=None,
                    duration=time.time() - start_time,
                    retries_used=0,
                    error=f"HTTP {response.status_code}",
                )

            # Ensure destination directory exists
            Path(destination_dir).mkdir(parents=True, exist_ok=True)

            # Extract filename
            filename = self._extract_filename_from_response(response, current_url)
            file_path = os.path.join(destination_dir, filename)

            # Save file
            with open(file_path, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)

            # Calculate metadata
            md5_hash = self.calculate_md5(file_path)
            file_size = os.path.getsize(file_path)
            duration = time.time() - start_time

            return DownloadResult(
                success=True,
                file_path=file_path,
                md5=md5_hash,
                size_bytes=file_size,
                duration=duration,
                retries_used=0,
                error=None,
            )

        except Exception as e:
            # Cleanup driver if still open
            if self.driver:
                try:
                    self.driver.quit()
                except Exception:
                    pass
                self.driver = None

            return DownloadResult(
                success=False,
                file_path=None,
                md5=None,
                size_bytes=None,
                duration=time.time() - start_time,
                retries_used=0,
                error=str(e),
            )

    def _download_editorial_manager(
        self, url: str, destination_dir: str, start_time: float
    ) -> DownloadResult:
        """Download PDF from Editorial Manager using Selenium auto-download."""
        try:
            # Clean download directory
            if os.path.exists(self.download_dir):
                for f in os.listdir(self.download_dir):
                    os.remove(os.path.join(self.download_dir, f))

            # Setup driver
            self.driver = self.setup_driver()

            # Navigate to URL - Chrome will auto-download PDF due to prefs configuration
            self.driver.get(url)

            # Wait for download to complete
            filename = self.wait_for_download_complete()
            if not filename:
                raise Exception("Download timeout - no PDF file detected")

            # Move file to destination
            source_path = os.path.join(self.download_dir, filename)
            dest_path = os.path.join(destination_dir, filename)

            Path(destination_dir).mkdir(parents=True, exist_ok=True)

            # Calculate MD5 before moving
            md5_hash = self.calculate_md5(source_path)
            file_size = os.path.getsize(source_path)

            # Move file (handle existing file)
            if os.path.exists(dest_path):
                os.remove(dest_path)
            os.rename(source_path, dest_path)

            duration = time.time() - start_time

            return DownloadResult(
                success=True,
                file_path=dest_path,
                md5=md5_hash,
                size_bytes=file_size,
                duration=duration,
                retries_used=0,
                error=None,
            )

        except Exception as e:
            return DownloadResult(
                success=False,
                file_path=None,
                md5=None,
                size_bytes=None,
                duration=time.time() - start_time,
                retries_used=0,
                error=str(e),
            )

        finally:
            if self.driver:
                self.driver.quit()
                self.driver = None

    def download_pdf(self, url: str, destination_dir: str) -> DownloadResult:
        """
        Download PDF from URL

        Returns DownloadResult with success status and metadata
        """
        start_time = time.time()
        retries = 0

        # Special handling for Editorial Manager - use Selenium auto-download
        if "editorialmanager.com" in url:
            return self._download_editorial_manager(url, destination_dir, start_time)

        # Step 1: Check if this is a direct PDF URL (e.g., Editorial Manager links)
        # These URLs return Content-Type: application/pdf directly
        if self._is_direct_pdf_url(url):
            return self._download_direct_pdf(url, destination_dir, start_time)

        try:
            # Clean download directory
            if os.path.exists(self.download_dir):
                for f in os.listdir(self.download_dir):
                    os.remove(os.path.join(self.download_dir, f))

            # Setup driver
            self.driver = self.setup_driver()

            # Navigate to URL
            self.driver.get(url)

            # Wait for page to fully load
            try:
                WebDriverWait(self.driver, 15).until(
                    lambda d: (
                        d.execute_script("return document.readyState") == "complete"
                    )
                )
            except Exception:
                pass
            time.sleep(3)  # Additional wait for dynamic content

            # Try to find and trigger PDF download using comprehensive strategies
            if not self._find_and_trigger_download(url):
                raise Exception(
                    "Failed to trigger download: No download link or button found"
                )

            # Wait for download to complete
            filename = self.wait_for_download_complete()
            if not filename:
                raise Exception("Download timeout")

            # Move file to destination
            source_path = os.path.join(self.download_dir, filename)
            dest_path = os.path.join(destination_dir, filename)

            Path(destination_dir).mkdir(parents=True, exist_ok=True)

            # Calculate MD5 before moving
            md5_hash = self.calculate_md5(source_path)
            file_size = os.path.getsize(source_path)

            # Move file (handle existing file)
            if os.path.exists(dest_path):
                os.remove(dest_path)
            os.rename(source_path, dest_path)

            duration = time.time() - start_time

            return DownloadResult(
                success=True,
                file_path=dest_path,
                md5=md5_hash,
                size_bytes=file_size,
                duration=duration,
                retries_used=retries,
                error=None,
            )

        except Exception as e:
            duration = time.time() - start_time
            return DownloadResult(
                success=False,
                file_path=None,
                md5=None,
                size_bytes=None,
                duration=duration,
                retries_used=retries,
                error=str(e),
            )

        finally:
            if self.driver:
                self.driver.quit()
                self.driver = None

    def _find_and_trigger_download(self, original_url: str) -> bool:
        """
        Try multiple strategies to find and trigger a PDF download.
        Returns True if a download was successfully triggered, False otherwise.
        Mirrors and extends the comprehensive find_download_link logic from module2_download.py.
        """
        if self.driver is None:
            return False
        driver: webdriver.Chrome = self.driver

        # ── Strategy 0: Current URL is already a PDF ─────────────────────────
        current_url = driver.current_url
        if current_url.endswith(".pdf") or ".pdf" in current_url:
            return True

        # ── Strategy 1: application/pdf detected in page source ──────────────
        try:
            page_source = driver.page_source[:3000]
            if (
                "application/pdf" in page_source
                or 'type="application/pdf"' in page_source
            ):
                pdf_urls = driver.execute_script("""
                    var links = [];
                    var els = document.querySelectorAll(
                        'a[href*=".pdf"], iframe[src*=".pdf"], embed[src*=".pdf"]');
                    for (var i = 0; i < els.length; i++) {
                        var u = els[i].href || els[i].src;
                        if (u) links.push(u);
                    }
                    return links;
                """)
                if pdf_urls:
                    driver.get(pdf_urls[0])
                    return True
        except Exception:
            pass

        # ── Strategy 2: Ordered CSS / XPath selectors (main frame) ───────────
        selectors = [
            ("css", "a[href*='.pdf']"),
            ("css", "a[href*='download'][href*='pdf']"),
            ("css", "a[href*='Download'][href*='pdf']"),
            ("css", "a[class*='download']"),
            ("css", "a[id*='download']"),
            ("css", "button[onclick*='download']"),
            ("css", "a[href*='download']"),
            ("css", "a[href*='Download']"),
            ("xpath", "//a[contains(@href, '.pdf')]"),
            ("xpath", "//a[contains(@href, 'pdf')]"),
            ("xpath", "//a[contains(text(), 'Download PDF')]"),
            ("xpath", "//a[contains(text(), 'Download')]"),
            ("xpath", "//a[contains(text(), 'download')]"),
            ("xpath", "//a[contains(text(), 'PDF')]"),
            ("xpath", "//a[contains(text(), 'View Manuscript')]"),
            ("xpath", "//button[contains(text(), 'Download')]"),
            ("xpath", "//button[contains(text(), 'download')]"),
            ("xpath", "//a[@title and contains(@title, 'Download')]"),
            ("xpath", "//a[@title and contains(@title, 'PDF')]"),
            ("xpath", "//input[@type='button' and contains(@value, 'Download')]"),
            ("xpath", "//iframe[contains(@src, '.pdf')]"),
            ("xpath", "//embed[contains(@src, '.pdf')]"),
        ]

        for sel_type, sel in selectors:
            try:
                if sel_type == "css":
                    elements = driver.find_elements(By.CSS_SELECTOR, sel)
                else:
                    elements = driver.find_elements(By.XPATH, sel)

                if not elements:
                    continue

                for el in elements:
                    href = el.get_attribute("href") or ""
                    src = el.get_attribute("src") or ""
                    onclick = el.get_attribute("onclick") or ""

                    if href.startswith("http"):
                        driver.get(href)
                        return True
                    elif href.startswith("/"):
                        driver.get(urljoin(original_url, href))
                        return True
                    elif src.startswith("http"):
                        driver.get(src)
                        return True
                    elif src.startswith("/"):
                        driver.get(urljoin(original_url, src))
                        return True
                    elif ".pdf" in onclick:
                        m = re.search(r'["\']([^"\']*\.pdf[^"\']*)["\']', onclick)
                        if m:
                            pdf_url = m.group(1)
                            if not pdf_url.startswith("http"):
                                pdf_url = urljoin(original_url, pdf_url)
                            driver.get(pdf_url)
                            return True
                    else:
                        # No href/src — try clicking the element directly
                        try:
                            el.click()
                            return True
                        except Exception:
                            continue
            except Exception:
                continue

        # ── Strategy 3: Search inside iframes ────────────────────────────────
        try:
            iframes = driver.find_elements(By.TAG_NAME, "iframe")
            for iframe in iframes:
                try:
                    driver.switch_to.frame(iframe)
                    for sel_type, sel in selectors:
                        try:
                            if sel_type == "css":
                                elements = driver.find_elements(By.CSS_SELECTOR, sel)
                            else:
                                elements = driver.find_elements(By.XPATH, sel)

                            if not elements:
                                continue

                            for el in elements:
                                href = el.get_attribute("href") or ""
                                src = el.get_attribute("src") or ""

                                if href.startswith("http"):
                                    driver.switch_to.default_content()
                                    driver.get(href)
                                    return True
                                elif src.startswith("http"):
                                    driver.switch_to.default_content()
                                    driver.get(src)
                                    return True
                                else:
                                    try:
                                        el.click()
                                        driver.switch_to.default_content()
                                        return True
                                    except Exception:
                                        continue
                        except Exception:
                            continue
                    driver.switch_to.default_content()
                except Exception:
                    try:
                        driver.switch_to.default_content()
                    except Exception:
                        pass
        except Exception:
            pass

        # ── Strategy 4: JavaScript broad sweep ───────────────────────────────
        try:
            js_url = driver.execute_script("""
                var els = document.querySelectorAll('a, button, iframe, embed');
                for (var i = 0; i < els.length; i++) {
                    var href = els[i].href || els[i].src || '';
                    var text = (els[i].textContent || els[i].innerText || '').toLowerCase();
                    if (href.includes('.pdf') || (text.includes('download') && href)) {
                        return href;
                    }
                }
                return null;
            """)
            if js_url:
                driver.get(js_url)
                return True
        except Exception:
            pass

        # ── Strategy 5: Original URL itself contains pdf hint ─────────────────
        if original_url.endswith(".pdf") or ".pdf" in original_url:
            return True

        return False

    def download_with_retry(
        self, url: str, destination_dir: str, max_retries: Optional[int] = None
    ) -> DownloadResult:
        """Download with automatic retry mechanism"""
        max_retries = max_retries or config.max_retries
        retry_delay = config.retry_delay

        last_result = None
        for attempt in range(max_retries):
            result = self.download_pdf(url, destination_dir)

            if result["success"]:
                result["retries_used"] = attempt
                return result

            last_result = result

            if attempt < max_retries - 1:
                time.sleep(retry_delay)

        # All retries failed
        if last_result:
            last_result["retries_used"] = max_retries
            return last_result

        return DownloadResult(
            success=False,
            file_path=None,
            md5=None,
            size_bytes=None,
            duration=0.0,
            retries_used=max_retries,
            error="All retry attempts failed",
        )
