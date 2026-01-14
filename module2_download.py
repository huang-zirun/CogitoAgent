"""
功能2：模拟浏览器下载PDF文件
支持重试机制，计算MD5码，更新manuscripts.json
"""
import os
import time
import json
import platform
import re
from urllib.parse import urljoin
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import config
import utils
from module_logger import get_workflow_logger, create_paper_logger


def setup_driver(download_dir):
    """设置Chrome浏览器驱动"""
    
    chrome_options = Options()
    
    # 确保下载目录使用绝对路径（Windows需要）
    download_dir = os.path.abspath(download_dir)
    utils.ensure_dir(download_dir)
    
    # 设置下载目录（Windows路径需要转义）
    prefs = {
        "download.default_directory": download_dir,
        "download.prompt_for_download": False,
        "download.directory_upgrade": True,
        "safebrowsing.enabled": True,
        "plugins.always_open_pdf_externally": True,  # PDF直接下载，不在浏览器中打开
        "profile.default_content_settings.popups": 0  # 禁用弹窗
    }
    chrome_options.add_experimental_option("prefs", prefs)
    
    if config.HEADLESS:
        chrome_options.add_argument("--headless=new")  # 使用新的headless模式
    
    # Windows特定的选项
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--disable-software-rasterizer")
    chrome_options.add_argument("--disable-extensions")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option('useAutomationExtension', False)
    
    # 设置用户代理，避免被识别为自动化工具
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    
    try:
        # 尝试使用ChromeDriverManager自动管理驱动
        from webdriver_manager.chrome import ChromeDriverManager
        from selenium.webdriver.chrome.service import Service
        
        # 在Windows上，确保驱动路径正确
        if platform.system() == "Windows":
            driver_path = ChromeDriverManager().install()
            # 确保路径是.exe文件
            if not driver_path.endswith('.exe'):
                # 查找实际的exe文件
                import glob
                possible_paths = glob.glob(os.path.join(os.path.dirname(driver_path), "chromedriver*.exe"))
                if possible_paths:
                    driver_path = possible_paths[0]
            
            service = Service(driver_path)
        else:
            service = Service(ChromeDriverManager().install())
        
        driver = webdriver.Chrome(service=service, options=chrome_options)
        
        # 设置下载行为
        driver.execute_cdp_cmd('Page.setDownloadBehavior', {
            'behavior': 'allow',
            'downloadPath': download_dir
        })
        
        return driver
        
    except Exception as e:
        print(f"ChromeDriverManager失败：{e}")
        print("尝试使用系统PATH中的chromedriver...")
        
        # 回退到使用系统PATH中的chromedriver
        try:
            service = Service()  # 不指定路径，使用系统PATH
            driver = webdriver.Chrome(service=service, options=chrome_options)
            
            # 设置下载行为
            driver.execute_cdp_cmd('Page.setDownloadBehavior', {
                'behavior': 'allow',
                'downloadPath': download_dir
            })
            
            return driver
        except Exception as e2:
            raise Exception(f"无法启动Chrome浏览器：{e2}\n请确保已安装Chrome浏览器，并且chromedriver在系统PATH中或通过webdriver-manager可以下载。")


def find_download_link(driver, url):
    """在页面中查找下载链接"""
    try:
        # 等待页面加载
        WebDriverWait(driver, 10).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )
        time.sleep(2)
        
        # 首先检查当前页面是否已经是PDF
        current_url = driver.current_url
        if current_url.endswith('.pdf') or '.pdf' in current_url:
            return current_url
        
        # 检查页面内容中是否有PDF
        page_source = driver.page_source
        if 'application/pdf' in page_source or 'type="application/pdf"' in page_source:
            # 尝试从页面中提取PDF URL
            try:
                pdf_urls = driver.execute_script("""
                    var links = [];
                    var anchors = document.querySelectorAll('a[href*=".pdf"], a[href*="pdf"], iframe[src*=".pdf"], embed[src*=".pdf"]');
                    for (var i = 0; i < anchors.length; i++) {
                        var href = anchors[i].href || anchors[i].src;
                        if (href && (href.includes('.pdf') || href.includes('pdf'))) {
                            links.push(href);
                        }
                    }
                    return links;
                """)
                if pdf_urls:
                    return pdf_urls[0]
            except:
                pass
        
        # 常见的下载链接选择器（按优先级排序）
        download_selectors = [
            # CSS选择器
            ("css", "a[href*='.pdf']"),
            ("css", "a[href*='download'][href*='pdf']"),
            ("css", "a[href*='Download'][href*='pdf']"),
            ("css", "a[class*='download']"),
            ("css", "a[id*='download']"),
            ("css", "button[onclick*='download']"),
            ("css", "a[href*='download']"),
            ("css", "a[href*='Download']"),
            # XPath选择器
            ("xpath", "//a[contains(@href, '.pdf')]"),
            ("xpath", "//a[contains(@href, 'pdf')]"),
            ("xpath", "//a[contains(text(), 'Download PDF')]"),
            ("xpath", "//a[contains(text(), 'Download')]"),
            ("xpath", "//a[contains(text(), '下载')]"),
            ("xpath", "//button[contains(text(), 'Download')]"),
            ("xpath", "//button[contains(text(), '下载')]"),
            ("xpath", "//iframe[contains(@src, '.pdf')]"),
            ("xpath", "//embed[contains(@src, '.pdf')]"),
        ]
        
        for selector_type, selector in download_selectors:
            try:
                if selector_type == "xpath":
                    elements = driver.find_elements(By.XPATH, selector)
                else:
                    elements = driver.find_elements(By.CSS_SELECTOR, selector)
                
                if elements:
                    for element in elements:
                        href = element.get_attribute("href")
                        src = element.get_attribute("src")
                        onclick = element.get_attribute("onclick")
                        
                        # 优先返回href
                        if href:
                            # 如果是相对URL，转换为绝对URL
                            if href.startswith('/'):
                                href = urljoin(url, href)
                            return href
                        
                        # 其次返回src（用于iframe/embed）
                        if src:
                            if src.startswith('/'):
                                src = urljoin(url, src)
                            return src
                        
                        # 尝试从onclick中提取URL
                        if onclick and '.pdf' in onclick:
                            match = re.search(r'["\']([^"\']*\.pdf[^"\']*)["\']', onclick)
                            if match:
                                pdf_url = match.group(1)
                                if pdf_url.startswith('/'):
                                    pdf_url = urljoin(url, pdf_url)
                                return pdf_url
            except Exception as e:
                continue
        
        # 如果没找到，尝试通过JavaScript查找
        try:
            js_result = driver.execute_script("""
                var links = document.querySelectorAll('a, button, iframe, embed');
                for (var i = 0; i < links.length; i++) {
                    var href = links[i].href || links[i].src || '';
                    var text = links[i].textContent || links[i].innerText || '';
                    if (href.includes('.pdf') || href.includes('pdf') || 
                        text.toLowerCase().includes('download') && href) {
                        return href || links[i].src;
                    }
                }
                return null;
            """)
            if js_result:
                if js_result.startswith('/'):
                    js_result = urljoin(url, js_result)
                return js_result
        except:
            pass
        
        # 如果没找到，尝试直接访问URL（可能是直接PDF链接）
        if url.endswith('.pdf') or '.pdf' in url:
            return url
        
        return None
    except Exception as e:
        print(f"查找下载链接时出错：{e}")
        return None


def wait_for_download_complete(download_dir, timeout=config.DOWNLOAD_TIMEOUT):
    """等待下载完成"""
    start_time = time.time()
    
    while time.time() - start_time < timeout:
        # 检查是否有.crdownload文件（Chrome下载中）
        files = os.listdir(download_dir)
        crdownload_files = [f for f in files if f.endswith('.crdownload')]
        
        if not crdownload_files:
            # 检查是否有PDF文件
            pdf_files = [f for f in files if f.endswith('.pdf')]
            if pdf_files:
                # 等待一小段时间确保文件完全写入
                time.sleep(1)
                return True
        
        time.sleep(0.5)
    
    return False


def download_pdf_with_retry(url, date_dir, max_retries=config.MAX_RETRIES, paper_logger=None):
    """下载PDF文件，支持重试
    
    返回值:
        tuple: (filename, md5_hash, size_bytes, duration_seconds, retries)
    """
    download_dir = os.path.abspath(config.DOWNLOAD_DIR)
    start_time = time.time()
    utils.ensure_dir(download_dir)
    utils.ensure_dir(date_dir)
    
    driver = None
    
    for attempt in range(max_retries):
        try:
            print(f"尝试下载 {url} (第 {attempt + 1}/{max_retries} 次)")
            
            # 清理之前的下载文件
            if attempt > 0:
                # 清理可能残留的下载文件
                for f in os.listdir(download_dir):
                    if f.endswith('.pdf') or f.endswith('.crdownload'):
                        try:
                            os.remove(os.path.join(download_dir, f))
                        except:
                            pass
            
            driver = setup_driver(download_dir)
            
            # 访问页面
            print(f"正在访问页面...")
            driver.get(url)
            
            # 等待页面加载
            time.sleep(3)
            
            # 检查当前URL是否是PDF文件
            current_url = driver.current_url
            if current_url.endswith('.pdf') or 'application/pdf' in driver.page_source[:1000]:
                print("检测到直接PDF链接，开始下载...")
                # 直接下载PDF
                import requests
                from selenium.webdriver.common.desired_capabilities import DesiredCapabilities
                
                # 获取cookies
                cookies = driver.get_cookies()
                session = requests.Session()
                for cookie in cookies:
                    session.cookies.set(cookie['name'], cookie['value'])
                
                # 获取headers
                headers = {
                    'User-Agent': driver.execute_script("return navigator.userAgent;"),
                    'Referer': url
                }
                
                response = session.get(current_url, headers=headers, stream=True, timeout=60)
                if response.status_code == 200:
                    filename = utils.get_pdf_filename_from_url(current_url)
                    if not filename.endswith('.pdf'):
                        filename += '.pdf'
                    file_path = os.path.join(date_dir, filename)
                    
                    # 如果文件已存在，添加序号
                    counter = 1
                    base_name = filename
                    while os.path.exists(file_path):
                        name, ext = os.path.splitext(base_name)
                        file_path = os.path.join(date_dir, f"{name}_{counter}{ext}")
                        counter += 1
                    
                    with open(file_path, 'wb') as f:
                        for chunk in response.iter_content(chunk_size=8192):
                            if chunk:
                                f.write(chunk)
                    
                    driver.quit()
                    md5_hash = utils.calculate_md5(file_path)
                    size_bytes = os.path.getsize(file_path)
                    duration = time.time() - start_time
                    print(f"下载成功：{filename}")
                    return filename, md5_hash, size_bytes, duration, attempt
            
            # 查找下载链接或按钮
            print("正在查找下载链接...")
            download_url = find_download_link(driver, url)
            
            if download_url:
                print(f"找到下载链接：{download_url}")
                # 如果是完整URL，直接访问
                if download_url.startswith('http'):
                    driver.get(download_url)
                else:
                    # 相对URL，需要点击
                    try:
                        element = driver.find_element(By.XPATH, f"//a[@href='{download_url}']")
                        element.click()
                    except:
                        driver.get(download_url)
            else:
                # 尝试查找并点击下载按钮
                print("未找到下载链接，尝试查找下载按钮...")
                download_buttons = [
                    "//button[contains(text(), 'Download')]",
                    "//button[contains(text(), '下载')]",
                    "//a[contains(text(), 'Download')]",
                    "//a[contains(text(), '下载')]",
                    "//button[contains(@class, 'download')]",
                    "//a[contains(@class, 'download')]",
                ]
                
                clicked = False
                for button_xpath in download_buttons:
                    try:
                        button = driver.find_element(By.XPATH, button_xpath)
                        button.click()
                        clicked = True
                        print(f"点击了下载按钮：{button_xpath}")
                        break
                    except:
                        continue
                
                if not clicked:
                    # 尝试直接触发PDF下载（通过JavaScript）
                    print("尝试通过JavaScript触发下载...")
                    try:
                        driver.execute_script("""
                            var links = document.querySelectorAll('a[href*=".pdf"], a[href*="download"]');
                            if (links.length > 0) {
                                window.location.href = links[0].href;
                            }
                        """)
                    except:
                        pass
            
            # 等待下载完成
            print("等待下载完成...")
            if wait_for_download_complete(download_dir, config.DOWNLOAD_TIMEOUT):
                # 查找下载的文件
                files = os.listdir(download_dir)
                pdf_files = [f for f in files if f.endswith('.pdf') and not f.endswith('.crdownload')]
                
                if pdf_files:
                    # 获取最新的PDF文件
                    pdf_files.sort(key=lambda x: os.path.getmtime(os.path.join(download_dir, x)), reverse=True)
                    downloaded_file = pdf_files[0]
                    
                    # 移动到目标目录
                    src_path = os.path.join(download_dir, downloaded_file)
                    dst_path = os.path.join(date_dir, downloaded_file)
                    
                    # 如果目标文件已存在，添加序号
                    counter = 1
                    base_name = downloaded_file
                    while os.path.exists(dst_path):
                        name, ext = os.path.splitext(base_name)
                        dst_path = os.path.join(date_dir, f"{name}_{counter}{ext}")
                        counter += 1
                    
                    os.rename(src_path, dst_path)
                    
                    # 计算MD5
                    md5_hash = utils.calculate_md5(dst_path)
                    size_bytes = os.path.getsize(dst_path)
                    duration = time.time() - start_time
                    
                    driver.quit()
                    print(f"下载成功：{downloaded_file}")
                    return downloaded_file, md5_hash, size_bytes, duration, attempt
                else:
                    driver.quit()
                    raise Exception("下载完成但未找到PDF文件")
            else:
                driver.quit()
                raise Exception("下载超时")
                
        except Exception as e:
            print(f"下载失败：{e}")
            if driver:
                try:
                    driver.quit()
                except:
                    pass
            
            if attempt < max_retries - 1:
                print(f"等待 {config.RETRY_DELAY} 秒后重试...")
                time.sleep(config.RETRY_DELAY)
            else:
                print(f"达到最大重试次数，放弃下载：{url}")
                return None, None, None, None, max_retries
    
    return None, None, None, None, 0


def download_all_pdfs(date_str, links):
    """下载所有PDF文件"""
    date_dir = date_str
    utils.ensure_dir(date_dir)
    
    # 获取工作流日志
    workflow_logger = get_workflow_logger(date_str)
    
    manuscripts_data = utils.load_manuscripts_json(date_str)
    
    # 初始化链接信息结构
    if "links" not in manuscripts_data:
        manuscripts_data["links"] = []
    if "files" not in manuscripts_data:
        manuscripts_data["files"] = {}
    
    files_info = manuscripts_data["files"]
    
    print(f"开始下载 {len(links)} 个文件...")
    
    for i, link in enumerate(links, 1):
        print(f"\n[{i}/{len(links)}] 处理链接：{link}")
        
        # 检查是否已下载
        if link in files_info and "filename" in files_info[link]:
            print(f"文件已存在，跳过：{files_info[link]['filename']}")
            continue
        
        # 创建论文详细日志
        paper_logger = create_paper_logger(date_str, i, f"paper_{i}")
        
        filename, md5_hash, size_bytes, duration, retries = download_pdf_with_retry(link, date_dir, paper_logger=paper_logger)
        
        if filename and md5_hash:
            files_info[link] = {
                "filename": filename,
                "md5": md5_hash
            }
            # 实时保存到日期文件夹
            utils.save_manuscripts_json(manuscripts_data, date_str)
            print(f"已更新JSON：{link} -> {filename}")
            
            # 记录日志
            size_mb = size_bytes / (1024 * 1024) if size_bytes else None
            workflow_logger.log_download(filename, success=True, size_mb=size_mb, duration_s=duration, retries=retries, md5=md5_hash)
            paper_logger.log_download(link, success=True, filename=filename, size_bytes=size_bytes, duration_s=duration, retries=retries, md5=md5_hash)
        else:
            print(f"下载失败：{link}")
            workflow_logger.log_download(f"链接{i}", success=False, retries=retries)
            paper_logger.log_download(link, success=False, retries=retries, error="下载失败")
    
    print("\n所有文件下载完成！")
    return manuscripts_data


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 3:
        date_str = sys.argv[1]
        links = sys.argv[2].split(',')
        download_all_pdfs(date_str, links)
