import requests
from bs4 import BeautifulSoup
import re
import json
import csv
from urllib.parse import urljoin, urlparse

def scrape_ccaj_members():
    """
    一般社団法人日本コンタクトセンター協会の会員企業リストから
    企業名とホームページURLを取得する
    """
    
    url = "https://ccaj.or.jp/profile/list.html"
    
    # セッションを作成
    session = requests.Session()
    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    })
    
    members_data = []
    
    try:
        print(f"アクセス中: {url}")
        response = session.get(url, timeout=10)
        response.raise_for_status()
        
        # BeautifulSoupで解析
        soup = BeautifulSoup(response.content, 'html.parser')
        
        # テキスト全体を取得
        text_content = soup.get_text()
        
        # 会員企業の情報を抽出
        # パターン1: [会社名](URL) の形式
        pattern1 = r'\[([^\]]+)\]\(([^)]+)\)'
        matches1 = re.findall(pattern1, text_content)
        
        for company_name, url in matches1:
            if url.startswith('http'):  # 有効なURLのみ
                members_data.append({
                    '会社名': company_name.strip(),
                    'ホームページURL': url.strip(),
                    '種別': '取得成功'
                })
        
        # HTMLのaタグからも抽出
        links = soup.find_all('a', href=True)
        for link in links:
            href = link.get('href')
            text = link.get_text(strip=True)
            
            if href and href.startswith('http') and text:
                # 重複チェック
                existing = any(member['ホームページURL'] == href for member in members_data)
                if not existing:
                    members_data.append({
                        '会社名': text,
                        'ホームページURL': href,
                        '種別': 'HTMLリンクから取得'
                    })
        
        # 追加の正規表現パターンで企業情報を抽出
        # 企業名とURLが分離されている場合のパターン
        lines = text_content.split('\n')
        company_info = {}
        
        for i, line in enumerate(lines):
            line = line.strip()
            
            # 企業名らしきパターン
            if ('株式会社' in line or '有限会社' in line or '合同会社' in line or 
                'Corporation' in line or '一般社団法人' in line):
                company_name = line
                
                # 次の数行でURLを探す
                for j in range(i+1, min(i+5, len(lines))):
                    next_line = lines[j].strip()
                    url_match = re.search(r'(https?://[^\s]+)', next_line)
                    if url_match:
                        url = url_match.group(1)
                        # 重複チェック
                        existing = any(member['ホームページURL'] == url for member in members_data)
                        if not existing:
                            members_data.append({
                                '会社名': company_name,
                                'ホームページURL': url,
                                '種別': '正規表現で抽出'
                            })
                        break
        
        # 重複を削除
        unique_members = []
        seen_urls = set()
        
        for member in members_data:
            url = member['ホームページURL']
            if url not in seen_urls:
                seen_urls.add(url)
                unique_members.append(member)
        
        return unique_members
        
    except requests.RequestException as e:
        print(f"リクエストエラー: {e}")
        return None
    except Exception as e:
        print(f"予期しないエラー: {e}")
        return None

def clean_and_validate_urls(members_data):
    """
    URLの整形と検証を行う
    """
    cleaned_data = []
    
    for member in members_data:
        url = member['ホームページURL']
        
        # URLの整形
        if url:
            # 末尾の余分な文字を削除
            url = re.sub(r'[)\]}\s]+$', '', url)
            
            # 先頭の余分な文字を削除
            url = re.sub(r'^[(\[{]+', '', url)
            
            # URLの有効性チェック
            try:
                parsed = urlparse(url)
                if parsed.scheme and parsed.netloc:
                    member['ホームページURL'] = url
                    cleaned_data.append(member)
            except:
                continue
    
    return cleaned_data

def display_members_info(members_data):
    """
    取得した会員企業情報を表示
    """
    if not members_data:
        print("会員企業情報を取得できませんでした。")
        return
    
    print("\n" + "="*80)
    print("一般社団法人日本コンタクトセンター協会 - 会員企業一覧")
    print("="*80)
    print(f"取得件数: {len(members_data)}社")
    print("-"*80)
    
    for i, member in enumerate(members_data, 1):
        print(f"{i:3d}. {member['会社名']}")
        print(f"     URL: {member['ホームページURL']}")
        print(f"     取得方法: {member['種別']}")
        print("-"*80)

def save_to_csv(members_data, filename="ccaj_members.csv"):
    """
    会員企業情報をCSVファイルに保存
    """
    try:
        with open(filename, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=['会社名', 'ホームページURL', '種別'])
            writer.writeheader()
            writer.writerows(members_data)
        print(f"\n会員企業情報を {filename} に保存しました。")
    except Exception as e:
        print(f"CSVファイル保存エラー: {e}")

def save_to_json(members_data, filename="ccaj_members.json"):
    """
    会員企業情報をJSONファイルに保存
    """
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(members_data, f, ensure_ascii=False, indent=2)
        print(f"会員企業情報を {filename} に保存しました。")
    except Exception as e:
        print(f"JSONファイル保存エラー: {e}")

def extract_domains(members_data):
    """
    ドメイン情報を抽出してサマリーを作成
    """
    domains = {}
    
    for member in members_data:
        url = member['ホームページURL']
        try:
            parsed = urlparse(url)
            domain = parsed.netloc.lower()
            
            # www.を除去
            if domain.startswith('www.'):
                domain = domain[4:]
            
            if domain in domains:
                domains[domain].append(member['会社名'])
            else:
                domains[domain] = [member['会社名']]
        except:
            continue
    
    print(f"\n=== ドメイン分析 ===")
    print(f"ユニークドメイン数: {len(domains)}")
    
    # 複数企業が同じドメインを使用している場合
    multi_company_domains = {domain: companies for domain, companies in domains.items() if len(companies) > 1}
    
    if multi_company_domains:
        print("\n同一ドメインを使用している企業:")
        for domain, companies in multi_company_domains.items():
            print(f"  {domain}: {', '.join(companies)}")

def analyze_url_patterns(members_data):
    """
    URLパターンの分析
    """
    patterns = {
        'https': 0,
        'http': 0,
        'co.jp': 0,
        'com': 0,
        'jp': 0,
        'その他': 0
    }
    
    for member in members_data:
        url = member['ホームページURL']
        
        if url.startswith('https://'):
            patterns['https'] += 1
        elif url.startswith('http://'):
            patterns['http'] += 1
        
        if '.co.jp' in url:
            patterns['co.jp'] += 1
        elif '.com' in url:
            patterns['com'] += 1
        elif '.jp' in url:
            patterns['jp'] += 1
        else:
            patterns['その他'] += 1
    
    print(f"\n=== URL パターン分析 ===")
    for pattern, count in patterns.items():
        print(f"{pattern}: {count}件 ({count/len(members_data)*100:.1f}%)")

# メイン実行部分
if __name__ == "__main__":
    print("日本コンタクトセンター協会の会員企業情報を取得します...")
    
    # 会員企業情報を取得
    raw_data = scrape_ccaj_members()
    
    if raw_data:
        # データの整形と検証
        cleaned_data = clean_and_validate_urls(raw_data)
        
        # 結果を表示
        display_members_info(cleaned_data)
        
        # ファイルに保存
        save_to_csv(cleaned_data)
        save_to_json(cleaned_data)
        
        # 分析
        extract_domains(cleaned_data)
        analyze_url_patterns(cleaned_data)
        
        print(f"\n処理完了: {len(cleaned_data)}社の情報を取得しました。")
    else:
        print("データの取得に失敗しました。")
        