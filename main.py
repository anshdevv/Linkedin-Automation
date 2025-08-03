import os
import time
import requests
import re
import pyperclip

from selenium import webdriver
from selenium.webdriver.edge.service import Service as EdgeService
from selenium.webdriver.edge.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import NoSuchElementException

from google.oauth2 import service_account
from googleapiclient.discovery import build

# CONFIG
GEMINI_API_KEY = 'your api'
SPREADSHEET_ID = '1dhgm9Jy78yZaWmYZ-your google sheets id(can be found from the url)'
SERVICE_ACCOUNT_FILE = './google_api.json'
TRACKER_FILE = 'last_row.txt'

# Gemini prompt base
MESSAGE = (
    "Assume you are me and you want to write a LinkedIn post that I will post on my personal LinkedIn. "
    "Use hashtags. Return only the caption of the post that I will directly copy and paste. "
    "If any information is not provided don't discuss it."
)

def remove_non_bmp(text):
    return re.sub(r'[^\u0000-\uFFFF]', '', text)

def get_sheet_data():
    SCOPES = ['https://www.googleapis.com/auth/spreadsheets.readonly']
    if os.path.exists(TRACKER_FILE):
        with open(TRACKER_FILE, 'r') as f:
            row_num = int(f.read().strip())
    else:
        row_num = 2

    credentials = service_account.Credentials.from_service_account_file(
        SERVICE_ACCOUNT_FILE, scopes=SCOPES)
    sheets_service = build('sheets', 'v4', credentials=credentials)

    range_name = f'Sheet1!A{row_num}:C{row_num}'
    result = sheets_service.spreadsheets().values().get(
        spreadsheetId=SPREADSHEET_ID,
        range=range_name
    ).execute()

    row = result.get('values', [])
    if row and len(row[0]) >= 1:
        text_prompt = row[0][0]
        image_link = row[0][1] if len(row[0]) > 1 else ""
        tags_raw = row[0][2] if len(row[0]) > 2 else ""
        tag_list = [t.strip() for t in tags_raw.split(",") if t.strip()]

        with open(TRACKER_FILE, 'w') as f:
            f.write(str(row_num + 1))

        return text_prompt, image_link, tag_list
    else:
        print(f"No data found in row {row_num}")
        return "", "", []

def call_gemini_api(prompt, api_key):
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
    headers = {"Content-Type": "application/json"}
    params = {"key": api_key}
    data = {
        "contents": [{"parts": [{"text": prompt}]}]
    }
    response = requests.post(url, headers=headers, params=params, json=data)
    response = response.json()
    return response["candidates"][0]["content"]["parts"][0]["text"]

def download_drive_image(drive_link, save_path="post.jpg"):
    try:
        file_id = drive_link.split("/d/")[1].split("/")[0]
        download_url = f"https://drive.google.com/uc?export=download&id={file_id}"
        r = requests.get(download_url)
        with open(save_path, "wb") as f:
            f.write(r.content)
        return save_path
    except Exception as e:
        print("Error downloading image:", e)
        return None

def insert_tags(driver, tag_list):
    editor = driver.find_element(By.CLASS_NAME, "ql-editor")
    for name in tag_list:
        editor.send_keys(Keys.ENTER)  # move to new line
        editor.send_keys("@")
        time.sleep(1.2)
        editor.send_keys(name)
        time.sleep(2.2)
        editor.send_keys(Keys.ARROW_DOWN)
        time.sleep(0.5)
        editor.send_keys(Keys.ENTER)
        time.sleep(1)


def start_posting(driver):
    post_btn = driver.find_element(By.CLASS_NAME, 'cgGVlqIgvdtNaAmqWgBxkfXJFNxoAfrM')
    post_btn.click()
    time.sleep(3)
    # print(get_sheet_data())

    raw_prompt, image_link, tag_list = get_sheet_data()
    final_prompt = MESSAGE + " Now consider the following: " + raw_prompt
    caption = call_gemini_api(final_prompt, GEMINI_API_KEY)
    caption = remove_non_bmp(caption)
    print("Generated caption:\n", caption)

    # Paste caption
    editor = driver.find_element(By.CLASS_NAME, "ql-editor")
    editor.click()
    pyperclip.copy(caption)
    editor.send_keys(Keys.CONTROL, 'v')
    time.sleep(1)

    # Insert tags
    if tag_list:
        insert_tags(driver, tag_list)

    # Upload image
    if image_link:
        image_path = download_drive_image(image_link)
        if image_path:
            photo_btn = driver.find_element(By.XPATH, "//button[@aria-label='Add media']")
            photo_btn.click()
            time.sleep(2)
            upload_input = driver.find_element(By.XPATH, "//input[@type='file']")
            upload_input.send_keys(os.path.abspath(image_path))
            time.sleep(5)
            try:
                next_btn = driver.find_element(By.XPATH, "//button[@aria-label='Next']")
                next_btn.click()
                time.sleep(3)
            except:
                pass

    # Click Post
    post_button = driver.find_element(By.CLASS_NAME, "share-actions__primary-action")
    time.sleep(2)
    # post_button.click()
    print("Post submitted.")

def open_linkedin():
    os.system("taskkill /F /IM msedge.exe >nul 2>&1")
    options = Options()
    options.add_argument(r"--user-data-dir=you browser directory")
    options.add_argument("--profile-directory=Default")
    options.binary_location = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    options.add_experimental_option("excludeSwitches", ["enable-logging"])
    options.add_argument("--disable-notifications")

    driver = webdriver.Edge(options=options)
    driver.get('https://www.linkedin.com')
    time.sleep(5)

    try:
        start_posting(driver)
    except Exception as e:
        print("Error during posting:", e)
    input("Press Enter to close the browser...")
    driver.quit()

if __name__ == "__main__":
    open_linkedin()
