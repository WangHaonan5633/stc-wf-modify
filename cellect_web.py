import os
import time
import random
import signal
import subprocess
from pathlib import Path
from typing import Dict, Optional

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By


# =========================
# 1. 数据集配置
# =========================

WEBSITES = [
    {"name": "bilibili", "url": "https://www.bilibili.com/", "type": "Video"},
    {"name": "爱奇艺", "url": "https://www.iqiyi.com/", "type": "Video"},
    {"name": "腾讯视频", "url": "https://v.qq.com/", "type": "Video"},

    {"name": "斗鱼", "url": "https://www.douyu.com/", "type": "Webcast"},
    {"name": "虎牙", "url": "https://www.huya.com/", "type": "Webcast"},

    {"name": "凤凰网", "url": "https://www.ifeng.com/", "type": "News"},
    {"name": "新华网", "url": "http://xinhuanet.com/", "type": "News"},
    {"name": "今日头条", "url": "https://www.toutiao.com/", "type": "News"},
    {"name": "新浪", "url": "https://www.sina.com.cn", "type": "News"},
    {"name": "搜狐", "url": "https://www.sohu.com/", "type": "News"},
    {"name": "腾讯门户", "url": "https://www.qq.com/", "type": "News"},

    {"name": "淘宝", "url": "https://www.taobao.com/", "type": "Shopping"},
    {"name": "京东", "url": "https://www.jd.com/", "type": "Shopping"},

    {"name": "CSDN", "url": "https://www.csdn.net/", "type": "Blog"},
    {"name": "简书", "url": "https://www.jianshu.com/", "type": "Blog"},

    {"name": "网易云音乐", "url": "https://music.163.com/", "type": "Music"},
    {"name": "QQ音乐", "url": "https://y.qq.com/", "type": "Music"},

    {"name": "汽车之家", "url": "https://www.autohome.com.cn/", "type": "Others"},
    {"name": "豆瓣", "url": "https://www.douban.com/", "type": "Others"},
    {"name": "喜马拉雅", "url": "https://www.ximalaya.com/", "type": "Others"},
    {"name": "东方财富", "url": "https://www.eastmoney.com/", "type": "Others"},
]

# 每个网站样本数
SAMPLES_PER_SITE = 5

# 随机浏览时长（秒）
BROWSE_DURATIONS = [10, 30, 60]

# 输出目录
OUTPUT_DIR = Path("dataset_output")
PCAP_DIR = OUTPUT_DIR / "pcaps"
LOG_DIR = OUTPUT_DIR / "logs"

# ChromeDriver 路径
CHROMEDRIVER_PATH = r"D:\Undergraduate_study\Project\LiveTafficCapture\chromedriver-win64\chromedriver-win64\chromedriver.exe"
CHROME_BINARY_PATH = r"D:\Undergraduate_study\Project\LiveTafficCapture\chrome-win64\chrome.exe"

# 是否无头浏览
HEADLESS = False

# =========================
# 2. tshark 配置
# =========================
TSHARK_PATH = r"D:\Wireshark\tshark.exe"

# 指定抓包网卡
TSHARK_INTERFACE = "WLAN"

# 是否启用 tshark
ENABLE_TSHARK = True

# 抓包过滤器（可选）
CAPTURE_FILTER = None

# 是否把 tshark 输出写到单独日志
SAVE_TSHARK_STDERR = True


def ensure_directories() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PCAP_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)


def sanitize_filename(name: str) -> str:
    return "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in name)


# =========================
# 3. Selenium 浏览器
# =========================
def build_driver() -> webdriver.Chrome:
    options = Options()

    if HEADLESS:
        options.add_argument("--headless=new")

    options.binary_location = CHROME_BINARY_PATH
    options.add_argument("--start-maximized")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    print("[DEBUG] 正在启动 Chrome...")
    print("[DEBUG] Chrome binary =", CHROME_BINARY_PATH)
    print("[DEBUG] ChromeDriver =", CHROMEDRIVER_PATH)

    service = Service(CHROMEDRIVER_PATH)
    driver = webdriver.Chrome(service=service, options=options)

    print("[DEBUG] Chrome 启动成功")
    return driver


# =========================
# 4. tshark 抓包控制
# =========================
def start_tshark_capture(
    pcap_path: Path,
    stderr_log_path: Optional[Path] = None
) -> Optional[subprocess.Popen]:
    """
    启动 tshark 抓包。
    注意：tshark 是按网卡抓，不是按浏览器 PID 抓。
    """
    if not ENABLE_TSHARK:
        return None

    cmd = [
        TSHARK_PATH,
        "-i", str(TSHARK_INTERFACE),
        "-w", str(pcap_path),
    ]

    if CAPTURE_FILTER:
        cmd += ["-f", CAPTURE_FILTER]

    print(f"[TSHARK] start: {' '.join(cmd)}")

    try:
        stderr_target = subprocess.DEVNULL
        stderr_file = None

        if SAVE_TSHARK_STDERR and stderr_log_path is not None:
            stderr_file = open(stderr_log_path, "w", encoding="utf-8")
            stderr_target = stderr_file

        creationflags = 0
        if os.name == "nt":
            creationflags = subprocess.CREATE_NEW_PROCESS_GROUP

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=stderr_target,
            creationflags=creationflags
        )

        # 把文件句柄挂到对象上，便于 stop 时关闭
        proc._stderr_file = stderr_file  # type: ignore[attr-defined]

        time.sleep(2)

        if proc.poll() is not None:
            print("[WARN] tshark 启动后立即退出，请检查网卡编号、权限、Npcap、路径配置。")
            if stderr_file:
                stderr_file.close()
            return None

        return proc

    except FileNotFoundError:
        print("[WARN] 未找到 tshark，请检查 TSHARK_PATH。")
        return None
    except Exception as e:
        print(f"[WARN] 启动 tshark 失败: {e}")
        return None


def stop_tshark_capture(proc: Optional[subprocess.Popen]) -> None:
    if proc is None:
        return

    try:
        if proc.poll() is None:
            if os.name == "nt":
                try:
                    proc.send_signal(signal.CTRL_BREAK_EVENT)
                    proc.wait(timeout=10)
                except Exception:
                    proc.terminate()
                    proc.wait(timeout=10)
            else:
                proc.send_signal(signal.SIGINT)
                proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    except Exception as e:
        print(f"[WARN] 停止 tshark 失败: {e}")
    finally:
        stderr_file = getattr(proc, "_stderr_file", None)
        if stderr_file:
            try:
                stderr_file.close()
            except Exception:
                pass


# =========================
# 5. 模拟真实浏览行为
# =========================
def random_scroll(driver: webdriver.Chrome, duration: int) -> None:
    end_time = time.time() + duration
    last_height = 1000

    while time.time() < end_time:
        try:
            page_height = driver.execute_script(
                "return Math.max(document.body.scrollHeight, document.documentElement.scrollHeight);"
            )
            if not page_height:
                page_height = last_height
            last_height = page_height

            target_y = random.randint(0, max(0, int(page_height) - 800))
            driver.execute_script(
                f"window.scrollTo({{top: {target_y}, behavior: 'smooth'}});"
            )

            time.sleep(random.uniform(1.0, 3.0))

        except Exception as e:
            print(f"[WARN] 滚动阶段异常: {e}")
            time.sleep(2)


def browse_website(driver: webdriver.Chrome, website: Dict[str, str], duration: int) -> None:
    url = website["url"]
    print(f"[INFO] Opening {website['name']} -> {url}")
    driver.get(url)
    time.sleep(random.uniform(3.0, 6.0))
    random_scroll(driver, duration)


# =========================
# 6. 单次采集逻辑
# =========================
def collect_one_sample(website: Dict[str, str], sample_idx: int) -> None:
    """
    单次采样流程：
    1. 启动浏览器
    2. 启动抓包
    3. 浏览网页
    4. 停止抓包
    5. 关闭浏览器
    """
    site_name = sanitize_filename(website["name"])
    duration = random.choice(BROWSE_DURATIONS)

    pcap_filename = f"{site_name}_sample_{sample_idx:03d}_{duration}s.pcapng"
    pcap_path = PCAP_DIR / pcap_filename

    log_filename = f"{site_name}_sample_{sample_idx:03d}_{duration}s.txt"
    log_path = LOG_DIR / log_filename

    tshark_log_filename = f"{site_name}_sample_{sample_idx:03d}_{duration}s_tshark.log"
    tshark_log_path = LOG_DIR / tshark_log_filename

    driver = None
    tshark_proc = None

    try:
        # 1) 每个样本单独启动浏览器
        driver = build_driver()

        # 2) 开始抓包
        tshark_proc = start_tshark_capture(pcap_path, tshark_log_path)

        # 3) 浏览网站
        browse_website(driver, website, duration)

        # 4) 先停止抓包，确保 pcap 写盘完成
        stop_tshark_capture(tshark_proc)
        tshark_proc = None

        # 5) 写日志
        with open(log_path, "w", encoding="utf-8") as f:
            f.write(f"site_name={website['name']}\n")
            f.write(f"url={website['url']}\n")
            f.write(f"type={website['type']}\n")
            f.write(f"sample_idx={sample_idx}\n")
            f.write(f"duration={duration}\n")
            f.write(f"pcap_path={pcap_path}\n")
            f.write(f"tshark_interface={TSHARK_INTERFACE}\n")
            f.write(f"capture_filter={CAPTURE_FILTER}\n")
            f.write(f"timestamp={time.strftime('%Y-%m-%d %H:%M:%S')}\n")

        print(f"[OK] Sample done: {website['name']} #{sample_idx} ({duration}s)")

    except Exception as e:
        print(f"[ERROR] 采集失败 {website['name']} #{sample_idx}: {e}")

    finally:
        # 防止异常时 tshark 没停
        stop_tshark_capture(tshark_proc)

        # 每个样本结束后关闭浏览器
        if driver is not None:
            try:
                driver.quit()
                print(f"[INFO] Browser closed for {website['name']} #{sample_idx}")
            except Exception as e:
                print(f"[WARN] 关闭浏览器失败: {e}")


# =========================
# 7. 主流程
# =========================
def main() -> None:
    ensure_directories()

    for website in WEBSITES:
        site_name = website["name"]
        print(f"\n========== Start collecting: {site_name} ==========")

        for sample_idx in range(1, SAMPLES_PER_SITE + 1):
            collect_one_sample(website, sample_idx)

            # 两次采样间随机等待
            sleep_gap = random.uniform(2.0, 6.0)
            time.sleep(sleep_gap)


if __name__ == "__main__":
    main()