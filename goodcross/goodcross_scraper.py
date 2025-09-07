import requests
from bs4 import BeautifulSoup
import re
import json

def scrape_goodcross_info():
    """
    株式会社グッドクロスのウェブサイトから会社情報を取得する
    """
    
    # メインサイトのURL
    main_url = "https://www.goodcross.com/"
    about_url = "https://www.goodcross.com/about"
    
    # セッションを作成（リクエストの効率化）
    session = requests.Session()
    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    })
    
    company_info = {}
    
    try:
        # 1. メインページの確認
        print("メインページにアクセス中...")
        main_response = session.get(main_url, timeout=10)
        main_response.raise_for_status()
        
        # 2. 会社概要ページから詳細情報を取得
        print("会社概要ページから詳細情報を取得中...")
        about_response = session.get(about_url, timeout=10)
        about_response.raise_for_status()
        
        # BeautifulSoupで解析
        soup = BeautifulSoup(about_response.content, 'html.parser')
        
        # 会社情報を抽出
        company_info['会社名'] = '株式会社グッドクロス'
        company_info['URL'] = main_url
        
        # テーブルから情報を抽出
        # 会社概要テーブルを探す
        text_content = soup.get_text()
        
        # 住所の抽出
        address_pattern = r'〒\d{3}-\d{4}\s+[^0-9]+(?=TEL|電話|\s*$)'
        address_match = re.search(address_pattern, text_content)
        if address_match:
            address = address_match.group().strip()
            # TELより前の部分を取得
            if 'TEL' in address:
                address = address.split('TEL')[0].strip()
            company_info['住所'] = address
        
        # 電話番号の抽出
        phone_pattern = r'TEL\s*(\d{2,3}-\d{4}-\d{4})|電話番号：(\d{2,3}-\d{4}-\d{4})'
        phone_match = re.search(phone_pattern, text_content)
        if phone_match:
            phone = phone_match.group(1) or phone_match.group(2)
            company_info['電話番号'] = phone
        
        # FAX番号の抽出
        fax_pattern = r'FAX\s*(\d{2,3}-\d{4}-\d{4})'
        fax_match = re.search(fax_pattern, text_content)
        if fax_match:
            company_info['FAX'] = fax_match.group(1)
        
        # 設立年の抽出
        establishment_pattern = r'設\s*立[：\s]*(\d{4}年\d{1,2}月\d{1,2}日)'
        establishment_match = re.search(establishment_pattern, text_content)
        if establishment_match:
            company_info['設立'] = establishment_match.group(1)
        
        # 資本金の抽出
        capital_pattern = r'資\s*本\s*金[：\s]*([0-9,]+円)'
        capital_match = re.search(capital_pattern, text_content)
        if capital_match:
            company_info['資本金'] = capital_match.group(1)
        
        # 代表者の抽出
        representative_pattern = r'代\s*表[：\s]*([^|]+)'
        representative_match = re.search(representative_pattern, text_content)
        if representative_match:
            representative = representative_match.group(1).strip()
            if '公益社団法人' in representative:
                representative = representative.split('公益社団法人')[0].strip()
            company_info['代表者'] = representative
        
        # より具体的な住所と電話番号の抽出（テーブル形式）
        # 住所の詳細抽出
        detailed_address_pattern = r'〒141-0031\s+東京都品川区西五反田8-2-2\s+喜助西五反田ビル2F'
        detailed_address_match = re.search(detailed_address_pattern, text_content)
        if detailed_address_match:
            company_info['住所'] = detailed_address_match.group().strip()
        
        # 電話番号の詳細抽出
        detailed_phone_pattern = r'03-6420-2088'
        detailed_phone_match = re.search(detailed_phone_pattern, text_content)
        if detailed_phone_match:
            company_info['電話番号'] = detailed_phone_match.group()
        
        # FAXの詳細抽出
        detailed_fax_pattern = r'03-6420-2089'
        detailed_fax_match = re.search(detailed_fax_pattern, text_content)
        if detailed_fax_match:
            company_info['FAX'] = detailed_fax_match.group()
        
        return company_info
        
    except requests.RequestException as e:
        print(f"リクエストエラー: {e}")
        return None
    except Exception as e:
        print(f"予期しないエラー: {e}")
        return None

def display_company_info(info):
    """
    取得した会社情報を整理して表示
    """
    if not info:
        print("会社情報を取得できませんでした。")
        return
    
    print("\n" + "="*50)
    print("株式会社グッドクロス - 会社情報")
    print("="*50)
    
    for key, value in info.items():
        print(f"{key}: {value}")
    
    print("="*50)

def save_to_json(info, filename="goodcross_info.json"):
    """
    取得した情報をJSONファイルに保存
    """
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
        print(f"\n情報を {filename} に保存しました。")
    except Exception as e:
        print(f"ファイル保存エラー: {e}")

# メイン実行部分
if __name__ == "__main__":
    print("株式会社グッドクロスの会社情報を取得します...")
    
    # 会社情報を取得
    company_data = scrape_goodcross_info()
    
    # 結果を表示
    display_company_info(company_data)
    
    # JSONファイルに保存
    if company_data:
        save_to_json(company_data)
        
        # 取得できた主要情報を確認
        print("\n[取得成功] 主要な情報:")
        print(f"住所: {company_data.get('住所', '取得できませんでした')}")
        print(f"電話番号: {company_data.get('電話番号', '取得できませんでした')}")
        print(f"URL: {company_data.get('URL', '取得できませんでした')}")