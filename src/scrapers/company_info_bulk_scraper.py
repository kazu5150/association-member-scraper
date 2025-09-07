import requests
from bs4 import BeautifulSoup
import re
import csv
import json
import time
import os
import pandas as pd
from urllib.parse import urljoin, urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import logging

# ログ設定
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class CompanyInfoScraper:
    def __init__(self, delay=1.0, timeout=10, max_workers=3):
        """
        企業情報スクレイパーの初期化
        
        Args:
            delay: リクエスト間の待機時間（秒）
            timeout: リクエストタイムアウト（秒）
            max_workers: 並列処理数
        """
        self.delay = delay
        self.timeout = timeout
        self.max_workers = max_workers
        
        # セッション設定
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })
    
    def extract_company_info(self, url, company_name_hint=None):
        """
        指定されたURLから会社情報を抽出
        
        Args:
            url: 企業のURL
            company_name_hint: 会社名のヒント
            
        Returns:
            dict: 抽出された会社情報
        """
        company_info = {
            '元の会社名': company_name_hint or '',
            'URL': url,
            '取得した会社名': '',
            '住所': '',
            '電話番号': '',
            'FAX': '',
            '代表者': '',
            '設立年': '',
            '資本金': '',
            '取得ステータス': '未処理',
            'エラー詳細': ''
        }
        
        try:
            logger.info(f"アクセス中: {url}")
            
            # メインページを取得
            response = self.session.get(url, timeout=self.timeout)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            text_content = soup.get_text()
            
            # 会社概要ページのURLを探す
            about_urls = self._find_about_page_urls(soup, url)
            
            # メインページから情報抽出
            main_info = self._extract_info_from_content(text_content)
            
            # 会社概要ページからも情報取得を試行
            about_info = {}
            for about_url in about_urls[:2]:  # 最大2つのページをチェック
                try:
                    time.sleep(0.5)  # 短い間隔で追加リクエスト
                    about_response = self.session.get(about_url, timeout=self.timeout)
                    about_response.raise_for_status()
                    
                    about_soup = BeautifulSoup(about_response.content, 'html.parser')
                    about_text = about_soup.get_text()
                    about_info = self._extract_info_from_content(about_text)
                    
                    # より詳細な情報が取得できた場合は使用
                    if len(about_info.get('住所', '')) > len(main_info.get('住所', '')):
                        main_info.update(about_info)
                    
                    break  # 成功したら他のページは試さない
                    
                except Exception as e:
                    logger.warning(f"会社概要ページ取得失敗 {about_url}: {e}")
                    continue
            
            # 取得した情報を統合
            company_info.update(main_info)
            company_info['取得ステータス'] = '成功'
            
            # 会社名が取得できない場合は元の名前を使用
            if not company_info['取得した会社名'] and company_name_hint:
                company_info['取得した会社名'] = company_name_hint
            
        except requests.RequestException as e:
            error_msg = f"リクエストエラー: {e}"
            logger.error(f"{url} - {error_msg}")
            company_info['取得ステータス'] = 'リクエストエラー'
            company_info['エラー詳細'] = error_msg
            
        except Exception as e:
            error_msg = f"処理エラー: {e}"
            logger.error(f"{url} - {error_msg}")
            company_info['取得ステータス'] = '処理エラー'
            company_info['エラー詳細'] = error_msg
        
        return company_info
    
    def _find_about_page_urls(self, soup, base_url):
        """
        会社概要ページのURLを探す
        """
        about_urls = []
        
        # よくある会社概要ページのキーワード
        about_keywords = [
            'about', 'company', 'profile', 'overview', 'info', 'corporate',
            '会社概要', '企業情報', '会社案内', '会社情報', 'アクセス', '概要'
        ]
        
        links = soup.find_all('a', href=True)
        
        for link in links:
            href = link.get('href')
            text = link.get_text(strip=True).lower()
            
            if href:
                # 相対URLを絶対URLに変換
                full_url = urljoin(base_url, href)
                
                # キーワードチェック
                for keyword in about_keywords:
                    if keyword.lower() in text or keyword.lower() in href.lower():
                        if full_url not in about_urls:
                            about_urls.append(full_url)
                        break
        
        return about_urls
    
    def _extract_info_from_content(self, text_content):
        """
        テキストコンテンツから会社情報を抽出
        """
        info = {
            '取得した会社名': '',
            '住所': '',
            '電話番号': '',
            'FAX': '',
            '代表者': '',
            '設立年': '',
            '資本金': ''
        }
        
        # 正規表現パターン
        patterns = {
            '住所': [
                r'住所[：:\s]*([〒\d\-\s]*[都道府県][^0-9\n]{1,50}[0-9\-\s]+[^0-9\n]*)',
                r'所在地[：:\s]*([〒\d\-\s]*[都道府県][^0-9\n]{1,50}[0-9\-\s]+[^0-9\n]*)',
                r'〒(\d{3}-\d{4}\s*[都道府県][^0-9\n]{1,50}[0-9\-\s]+[^0-9\n]*)',
                r'([都道府県][^0-9\n]{1,50}[0-9\-\s]+[^0-9\n]*)',
            ],
            '電話番号': [
                r'電話[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'TEL[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'Tel[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'tel[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
            ],
            'FAX': [
                r'FAX[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'Fax[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'fax[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
            ],
            '代表者': [
                r'代表取締役[：:\s]*([^\n]+)',
                r'代表者[：:\s]*([^\n]+)',
                r'代表[：:\s]*([^\n]+)',
                r'社長[：:\s]*([^\n]+)',
            ],
            '設立年': [
                r'設立[：:\s]*(\d{4}年\d{1,2}月\d{1,2}日)',
                r'設立[：:\s]*(\d{4}年\d{1,2}月)',
                r'設立[：:\s]*(\d{4}年)',
                r'創業[：:\s]*(\d{4}年)',
            ],
            '資本金': [
                r'資本金[：:\s]*([0-9,]+円)',
                r'資本金[：:\s]*([0-9,]+万円)',
                r'資本金[：:\s]*([0-9,]+億円)',
            ],
            '取得した会社名': [
                r'会社名[：:\s]*([^\n]+)',
                r'社名[：:\s]*([^\n]+)',
                r'商号[：:\s]*([^\n]+)',
            ]
        }
        
        # パターンマッチングで情報抽出
        for field, pattern_list in patterns.items():
            for pattern in pattern_list:
                match = re.search(pattern, text_content)
                if match:
                    value = match.group(1).strip()
                    if value and not info[field]:  # 空でない かつ まだ値が設定されていない
                        info[field] = value
                        break
        
        # 住所の郵便番号を含める処理
        if info['住所'] and not info['住所'].startswith('〒'):
            zip_match = re.search(r'〒(\d{3}-\d{4})', text_content)
            if zip_match:
                zip_code = zip_match.group()
                # 住所に郵便番号が含まれていない場合は追加
                if zip_code not in info['住所']:
                    info['住所'] = f"{zip_code} {info['住所']}"
        
        return info
    
    def scrape_companies_from_csv(self, csv_file_path, output_csv_path=None):
        """
        CSVファイルから企業一覧を読み込んで情報を取得
        
        Args:
            csv_file_path: 入力CSVファイルのパス
            output_csv_path: 出力CSVファイルのパス
        """
        if output_csv_path is None:
            output_csv_path = csv_file_path.replace('.csv', '_詳細情報.csv')
        
        print(f"\n🔍 CSVファイル読み込み処理")
        print(f"入力ファイルパス: {csv_file_path}")
        print(f"絶対パス: {os.path.abspath(csv_file_path)}")
        print(f"ファイル存在確認: {os.path.exists(csv_file_path)}")
        
        if os.path.exists(csv_file_path):
            print(f"ファイルサイズ: {os.path.getsize(csv_file_path)} bytes")
        
        try:
            # ファイルの内容を少しだけ読んで確認
            print(f"\n📄 ファイル内容プレビュー:")
            with open(csv_file_path, 'r', encoding='utf-8-sig') as f:
                first_lines = []
                for i, line in enumerate(f):
                    first_lines.append(line.strip())
                    if i >= 2:  # 最初の3行だけ
                        break
                for i, line in enumerate(first_lines):
                    print(f"  行{i+1}: {line}")
            
            # CSVファイルを読み込み
            print(f"\n📊 pandas でCSV読み込み中...")
            df = pd.read_csv(csv_file_path, encoding='utf-8-sig')
            logger.info(f"CSVファイルを読み込みました: {len(df)}件")
            
            print(f"✅ 読み込み成功!")
            print(f"行数: {len(df)}")
            print(f"列数: {len(df.columns)}")
            print(f"列名: {list(df.columns)}")
            
            # 最初の数行を表示
            print(f"\n📋 データサンプル (最初の3行):")
            print(df.head(3).to_string())
            
            companies_info = []
            
            # 並列処理で企業情報を取得
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                # タスクを投入
                future_to_company = {}
                for index, row in df.iterrows():
                    company_name = row.get('会社名', '')
                    url = row.get('ホームページURL', '')
                    
                    if url:
                        future = executor.submit(self.extract_company_info, url, company_name)
                        future_to_company[future] = (index, row)
                
                print(f"\n🚀 {len(future_to_company)}件の企業情報取得を開始...")
                
                # 結果を取得
                for future in as_completed(future_to_company):
                    index, original_row = future_to_company[future]
                    
                    try:
                        company_info = future.result()
                        
                        # 元のCSVデータも保持
                        company_info['元データ_種別'] = original_row.get('種別', '')
                        
                        companies_info.append(company_info)
                        
                        logger.info(f"完了 ({len(companies_info)}/{len(df)}): {company_info['元の会社名']}")
                        
                        # 進捗表示
                        if len(companies_info) % 10 == 0:
                            success_count = sum(1 for c in companies_info if c['取得ステータス'] == '成功')
                            logger.info(f"進捗: {len(companies_info)}/{len(df)} (成功: {success_count}件)")
                        
                    except Exception as e:
                        logger.error(f"タスク実行エラー (index {index}): {e}")
                        continue
                    
                    # レート制限
                    time.sleep(self.delay)
            
            # 結果をDataFrameに変換
            result_df = pd.DataFrame(companies_info)
            
            # CSVファイルに保存
            result_df.to_csv(output_csv_path, index=False, encoding='utf-8-sig')
            logger.info(f"結果を保存しました: {output_csv_path}")
            
            # 統計情報を表示
            self._print_statistics(companies_info)
            
            return companies_info
            
        except FileNotFoundError as e:
            error_msg = f"ファイルが見つかりません: {csv_file_path}"
            logger.error(error_msg)
            print(f"❌ {error_msg}")
            print(f"詳細エラー: {e}")
            return None
        except pd.errors.EmptyDataError as e:
            error_msg = f"CSVファイルが空です: {csv_file_path}"
            logger.error(error_msg)
            print(f"❌ {error_msg}")
            return None
        except pd.errors.ParserError as e:
            error_msg = f"CSVファイルの形式が正しくありません: {csv_file_path}"
            logger.error(error_msg)
            print(f"❌ {error_msg}")
            print(f"詳細エラー: {e}")
            return None
        except Exception as e:
            error_msg = f"CSVファイル処理エラー: {e}"
            logger.error(error_msg)
            print(f"❌ {error_msg}")
            print(f"エラーの種類: {type(e).__name__}")
            return None
    
    def _print_statistics(self, companies_info):
        """
        取得結果の統計情報を表示
        """
        total = len(companies_info)
        success = sum(1 for c in companies_info if c['取得ステータス'] == '成功')
        
        # 各フィールドの取得率
        fields = ['取得した会社名', '住所', '電話番号', 'FAX', '代表者', '設立年', '資本金']
        field_stats = {}
        
        for field in fields:
            count = sum(1 for c in companies_info if c.get(field, '').strip())
            field_stats[field] = count
        
        print("\n" + "="*60)
        print("取得結果統計")
        print("="*60)
        print(f"総企業数: {total}")
        print(f"成功: {success} ({success/total*100:.1f}%)")
        print(f"失敗: {total-success} ({(total-success)/total*100:.1f}%)")
        print("\n各項目の取得率:")
        print("-"*40)
        
        for field, count in field_stats.items():
            rate = count/total*100 if total > 0 else 0
            print(f"{field}: {count}/{total} ({rate:.1f}%)")
        
        # エラーの内訳
        error_types = {}
        for c in companies_info:
            status = c['取得ステータス']
            if status != '成功':
                error_types[status] = error_types.get(status, 0) + 1
        
        if error_types:
            print("\nエラー内訳:")
            print("-"*40)
            for error_type, count in error_types.items():
                print(f"{error_type}: {count}件")
        
        print("="*60)

def main(csv_path):
    """
    メイン実行関数
    """
    # 設定
    input_csv = csv_path  # 入力CSVファイル名
    output_csv = "results/results.csv"  # 出力CSVファイル名
    
    # スクレイパーを初期化
    scraper = CompanyInfoScraper(
        delay=2.0,        # リクエスト間隔（秒）
        timeout=15,       # タイムアウト（秒）
        max_workers=2     # 並列処理数（サーバーに負荷をかけすぎないよう控えめに）
    )
    
    print("企業情報の一括取得を開始します...")
    print(f"入力ファイル: {input_csv}")
    print(f"出力ファイル: {output_csv}")
    
    # 企業情報を取得
    results = scraper.scrape_companies_from_csv(input_csv, output_csv)
    
    if results:
        print(f"\n処理完了！ {len(results)}件の企業情報を取得しました。")
        print(f"結果は {output_csv} に保存されました。")
    else:
        print("処理に失敗しました。")

if __name__ == "__main__":
    # デバッグ: 実際のファイル構造に合わせて直接指定
    print("🔍 実際のファイル構造に基づく実行")
    
    # 現在の場所から見た正しいパス
    current_dir = os.getcwd()
    print(f"現在のディレクトリ: {current_dir}")
    
    # 実際のCSVファイルパス
    csv_path = "/Users/matsuzawakazuhiro/Desktop/NDM-資料一式/scrayping-train/data/ccaj-members.csv"
    
    if os.path.exists(csv_path):
        print(f"✅ CSVファイル発見: {csv_path}")
        main(csv_path)
    else:
        print(f"❌ CSVファイルが見つかりません: {csv_path}")
        print("利用可能なCSVファイルを検索中...")
        
        # より広範囲で検索
        search_paths = [
            "../data/ccaj-members.csv",
            "../data/ccaj_members.csv", 
            "../ccaj-members/ccaj_members.csv",
            "ccaj_members.csv",
            "ccaj-members.csv"
        ]
        
        found_file = None
        for path in search_paths:
            if os.path.exists(path):
                found_file = path
                print(f"✅ 発見: {path}")
                break
            else:
                print(f"❌ 存在しない: {path}")
        
        if found_file:
            main(found_file)
        else:
            print("\n🔍 ディレクトリ構造:")
            # 親ディレクトリの内容を表示
            parent_dir = ".."
            if os.path.exists(parent_dir):
                for item in os.listdir(parent_dir):
                    item_path = os.path.join(parent_dir, item)
                    if os.path.isdir(item_path):
                        print(f"📁 {item}/")
                        try:
                            for sub_item in os.listdir(item_path):
                                if sub_item.endswith('.csv'):
                                    print(f"   📄 {sub_item}")
                        except:
                            pass
                    elif item.endswith('.csv'):
                        print(f"📄 {item}")
            
            print("\n💡 手動でパスを指定して実行してください:")
            print("python3 -c \"")
            print("from company_info_bulk_scraper import main")
            print("main('実際のCSVファイルパス')\"")