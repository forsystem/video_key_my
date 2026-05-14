from playwright.sync_api import sync_playwright
from urllib.parse import urljoin
import random
import string
import requests
import re
import time
import os


# =========================
# 基础配置
# =========================

TARGET_URL = "https://yun.blueshirtmap.com/pastel/#/register"  # CTF 注册页面地址

BASE_URL = "https://zizhu.shanyouxiang.com/"

# 邮箱接口参数
CARD = "Z934P5NV70G7TIUD2WKIS9DGH404QVREZU6VNMV0UEKACQG5"        # 填你的 card
FOLDER = "junkemail"

# 注册信息
PASSWORD = "qqq123456"

# 账号信息保存路径
ACCOUNT_FILE = "./data/1.txt"


# =========================
# 随机用户名
# =========================

def random_username():
    """
    生成用户名：
    前 3 位小写字母 + 后 4 位随机数字
    例如：abc1234
    """
    letters = ''.join(random.choices(string.ascii_lowercase, k=3))
    numbers = ''.join(random.choices(string.digits, k=4))
    return letters + numbers


# =========================
# 账号信息保存
# =========================

def save_account_info(username, password, email, file_path=ACCOUNT_FILE):
    """
    将注册账号信息追加保存到文件。
    """
    dir_name = os.path.dirname(file_path)

    if dir_name:
        os.makedirs(dir_name, exist_ok=True)

    with open(file_path, "a", encoding="utf-8") as f:
        f.write(f"用户名: {username}\n")
        f.write(f"密码: {password}\n")
        f.write(f"邮箱: {email}\n")
        f.write(f"时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("-" * 30 + "\n")


# =========================
# 通用请求封装
# =========================

def request_json(endpoint, params=None, timeout=15):
    """
    只适用于明确返回 JSON 的接口：
    /kucun
    /yue
    /getFirstMail
    """
    url = urljoin(BASE_URL, endpoint.lstrip("/"))

    res = requests.get(
        url,
        params=params,
        timeout=timeout
    )

    res.raise_for_status()

    try:
        return res.json()
    except Exception:
        raise RuntimeError(f"接口返回的不是 JSON：{res.text}")


def request_text_or_json(endpoint, params=None, timeout=15):
    """
    兼容返回 JSON 或纯文本的接口。

    /huoqu 成功时可能直接返回纯文本：
    xxx@outlook.com----password----xxxx
    """
    url = urljoin(BASE_URL, endpoint.lstrip("/"))

    res = requests.get(
        url,
        params=params,
        timeout=timeout
    )

    res.raise_for_status()

    raw_text = res.text.strip()

    try:
        return res.json()
    except Exception:
        return raw_text


# =========================
# 邮箱平台接口封装
# =========================

def query_stock():
    """
    查询库存接口：
    GET https://zizhu.shanyouxiang.com/kucun
    """
    return request_json("/kucun")


def query_balance(card):
    """
    查询余额接口：
    GET https://zizhu.shanyouxiang.com/yue?card=xxx
    """
    data = request_json(
        "/yue",
        params={
            "card": card
        }
    )

    return int(data.get("num", 0))


def parse_first_account(data):
    """
    兼容不同格式的提取邮箱接口返回结果。

    只有包含 outlook.com 或 hotmail.com 邮箱地址时,
    才认为提取成功。
    """
    if not data:
        return None

    # 字符串情况
    if isinstance(data, str):
        text = data.strip()

        if not text:
            return None

        # 多行时逐行查找邮箱
        lines = re.split(r"[\r\n]+", text)

        for line in lines:
            line = line.strip()

            if re.search(
                r"[A-Za-z0-9._%+-]+@(?:outlook|hotmail)\.com",
                line,
                re.I
            ):
                return line

        return None

    # 列表情况
    if isinstance(data, list):
        for item in data:
            result = parse_first_account(item)

            if result:
                return result

    # 字典情况
    if isinstance(data, dict):
        possible_keys = [
            "data",
            "account",
            "email",
            "mail",
            "result",
            "list",
            "msg"
        ]

        for key in possible_keys:
            if key in data:
                result = parse_first_account(data[key])

                if result:
                    return result

    return None


def extract_email_account(card, leixing):
    """
    提取一个邮箱账号。

    leixing:
    - outlook
    - hotmail

    注意：
    /huoqu 接口成功时可能返回纯文本,不一定是 JSON。
    """
    data = request_text_or_json(
        "/huoqu",
        params={
            "card": card,
            "shuliang": 1,
            "leixing": leixing
        }
    )

    account = parse_first_account(data)

    if account:
        return account

    print(f"{leixing} 接口返回内容无法解析为邮箱：{data}")
    return None


def extract_email_address(account):
    """
    从完整 account 中提取邮箱地址。

    例如:
    xxx@outlook.com----password----xxxx

    提取为:
    xxx@outlook.com
    """
    if not account:
        return None

    match = re.search(
        r"[A-Za-z0-9._%+-]+@(?:outlook|hotmail)\.com",
        account,
        re.I
    )

    if match:
        return match.group(0)

    return None


def get_available_account(card, retry_times=30, interval=3):
    """
    总流程:

    1. 查询库存
    2. 查询余额
    3. 优先提取 outlook
    4. 如果 outlook 没有,再提取 hotmail
    5. 如果两个都没有,就等待后继续循环
    6. 直到成功提取任意一个邮箱为止
    7. 返回提取到的完整 account
    """
    if not card:
        raise ValueError("CARD 不能为空")

    stock = query_stock()
    print(f"当前库存：{stock}")

    balance = query_balance(card)
    print(f"当前余额：{balance}")

    if balance <= 0:
        raise RuntimeError("余额不足,无法提取邮箱")

    for i in range(retry_times):
        print(f"\n第 {i + 1} 次尝试提取邮箱...")

        try:
            stock = query_stock()
        except Exception as e:
            print(f"查询库存失败：{e}")
            time.sleep(interval)
            continue

        outlook_count = int(stock.get("outlook", 0) or 0)
        hotmail_count = int(stock.get("hotmail", 0) or 0)

        print(f"outlook 库存：{outlook_count}")
        print(f"hotmail 库存：{hotmail_count}")

        # 优先提取 outlook
        if outlook_count > 0:
            try:
                account = extract_email_account(card, "outlook")

                if account:
                    print(f"成功提取 outlook：{account}")
                    return account

                print("outlook 有库存,但本次未提取到有效账号")

            except Exception as e:
                print(f"提取 outlook 失败：{e}")

        # outlook 没有或者失败,再提取 hotmail
        if hotmail_count > 0:
            try:
                account = extract_email_account(card, "hotmail")

                if account:
                    print(f"成功提取 hotmail：{account}")
                    return account

                print("hotmail 有库存,但本次未提取到有效账号")

            except Exception as e:
                print(f"提取 hotmail 失败：{e}")

        print(f"本轮没有提取到邮箱,{interval} 秒后重试...")
        time.sleep(interval)

    raise TimeoutError("多次重试后仍然没有提取到邮箱")


# =========================
# 获取验证码
# =========================

def get_mail_code(card, account, folder):
    """
    从邮箱接口读取第一封邮件并提取验证码。
    """
    url = "https://zizhu.shanyouxiang.com/getFirstMail"

    params = {
        "card": card,
        "account": account,
        "folder": folder
    }

    res = requests.get(
        url,
        params=params,
        timeout=15
    )

    res.raise_for_status()

    try:
        data = res.json()
    except Exception:
        raise RuntimeError(f"验证码接口返回的不是 JSON：{res.text}")

    text = data.get("data", {}).get("Text", "")

    if not text:
        return None

    # 优先匹配"验证码 / 验证代码 / 校验码"附近的 6 位数字
    match = re.search(
        r"(?:验证码|验证代码|校验码)[^\d]{0,50}(\d{6})|(\d{6})[^\d]{0,50}(?:验证码|验证代码|校验码)",
        text,
        re.S
    )

    if match:
        return match.group(1) or match.group(2)

    # 兜底:提取邮件中的任意 6 位数字
    fallback = re.search(r"\b\d{6}\b", text)

    if fallback:
        return fallback.group(0)

    return None


def wait_mail_code(card, account, folder, retry_times=10, interval=3):
    """
    轮询邮箱验证码。
    """
    for i in range(retry_times):
        try:
            code = get_mail_code(card, account, folder)

            if code:
                print(f"已获取邮箱验证码：{code}")
                return code

            print(f"第 {i + 1} 次未获取到验证码,继续等待...")

        except Exception as e:
            print(f"第 {i + 1} 次获取验证码失败：{e}")

        time.sleep(interval)

    return None


# =========================
# Playwright 注册流程
# =========================

def fill_register_form_without_code(page, username, email):
    """
    填写注册表单中除验证码以外的基础信息。
    """
    page.locator("form.el-form").wait_for(
        state="visible",
        timeout=10000
    )

    page.locator("input[placeholder='请输入用户名']").fill(username)
    print(f"已填写用户名：{username}")

    page.locator("input[placeholder='请输入邮箱']").fill(email)
    print(f"已填写邮箱：{email}")

    page.locator("input[placeholder='请输入密码']").fill(PASSWORD)
    print("已填写密码")

    print("注册表单基础信息填写完成,等待获取验证码。")


def fill_mail_code(page, code):
    """
    填写验证码。
    """
    if not code:
        raise ValueError("验证码为空,无法填写")

    page.locator("input[placeholder='请输入验证码']").fill(code)
    print(f"已填写验证码：{code}")


def main():
    if not TARGET_URL:
        raise ValueError("请先填写 TARGET_URL")

    if not CARD:
        raise ValueError("请先填写 CARD")

    # 1. 先从接口提取一个可用邮箱账号
    account = get_available_account(
        card=CARD,
        retry_times=30,
        interval=3
    )

    # 2. 从完整 account 中提取注册页面要填写的邮箱地址
    email = extract_email_address(account)

    if not email:
        raise RuntimeError(f"无法从 account 中解析邮箱地址：{account}")

    print("\n========== 邮箱提取结果 ==========")
    print(f"完整 account：{account}")
    print(f"注册邮箱 email：{email}")
    print("=================================\n")

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            slow_mo=300
        )

        context = browser.new_context(
            viewport={
                "width": 1366,
                "height": 768
            }
        )

        page = context.new_page()

        try:
            # 3. 打开注册页面
            page.goto(
                TARGET_URL,
                wait_until="domcontentloaded",
                timeout=30000
            )

            page.wait_for_timeout(1500)

            # 4. 生成并填写用户名、邮箱、密码
            username = random_username()

            fill_register_form_without_code(
                page=page,
                username=username,
                email=email
            )

            # 5. 点击"获取验证码"
            get_code_button = page.locator(
                ".send-verification-code:has-text('获取')"
            )

            get_code_button.wait_for(
                state="visible",
                timeout=10000
            )

            get_code_button.click()
            print("已点击：获取验证码")

            # 6. 从邮箱接口轮询验证码
            mail_code = wait_mail_code(
                card=CARD,
                account=account,
                folder=FOLDER,
                retry_times=100,
                interval=3
            )

            if not mail_code:
                raise TimeoutError("未获取到邮箱验证码")

            # 7. 填写验证码
            fill_mail_code(
                page=page,
                code=mail_code
            )

            page.wait_for_timeout(500)

            # 8. 点击提交
            submit_button = page.locator(
                "button.submit-btn:has-text('提交')"
            )

            submit_button.wait_for(
                state="visible",
                timeout=10000
            )

            submit_button.click()
            print("已点击：提交")

            # 9. 输出注册结果 + 保存到文件
            print("\n流程执行完毕,浏览器保持打开。")
            print(f"用户名: {username}")
            print(f"密码: {PASSWORD}")

            save_account_info(
                username=username,
                password=PASSWORD,
                email=email
            )
            print(f"账号信息已追加保存到 {ACCOUNT_FILE}\n")

            input("按 Enter 关闭浏览器...")

        finally:
            browser.close()


if __name__ == "__main__":
    main()