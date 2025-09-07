from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
import re
import csv
import json
import time
import os
import pandas as pd
from urllib.parse import urljoin, urlparse
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

# ログ設定
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class EnhancedCompanyInfoScraper:
    def __init__(self, delay=1.0, timeout=30000, max_workers=2):
        """
        強化版Playwrightベースの企業情報スクレイパー
        
        Args:
            delay: リクエスト間の待機時間（秒）
            timeout: ページロードタイムアウト（ミリ秒）
            max_workers: 並列処理数
        """
        self.delay = delay
        self.timeout = timeout
        self.max_workers = max_workers
        self.playwright = None
        self.browser = None
        
    def __enter__(self):
        """コンテキストマネージャー開始"""
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(
            headless=True,
            args=[
                '--no-sandbox',
                '--disable-dev-shm-usage',
                '--disable-blink-features=AutomationControlled'
            ]
        )
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """コンテキストマネージャー終了"""
        if self.browser:
            self.browser.close()
        if self.playwright:
            self.playwright.stop()
    
    def extract_company_info(self, url, company_name_hint=None):
        """
        指定されたURLから会社情報を抽出（強化版）
        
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
            
            # 新しいページを作成
            page = self.browser.new_page()
            
            # User-Agentを設定
            page.set_extra_http_headers({
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            })
            
            # メインページにアクセス
            page.goto(url, timeout=self.timeout, wait_until='domcontentloaded')
            
            # JavaScriptの実行完了を待つ
            page.wait_for_timeout(2000)
            
            # ページが完全にロードされるまで待機
            try:
                page.wait_for_load_state('networkidle', timeout=5000)
            except:
                pass  # タイムアウトしても続行
            
            # 1. セレクタによる直接的な電話番号取得を試行
            phone_number = self._extract_phone_by_selectors(page)
            
            # 2. HTMLコンテンツから情報抽出
            content = page.content()
            soup = BeautifulSoup(content, 'html.parser')
            text_content = soup.get_text()
            
            # メインページから情報抽出
            main_info = self._extract_info_from_content(text_content)
            
            # セレクタで取得した電話番号を優先
            if phone_number and not main_info.get('電話番号'):
                main_info['電話番号'] = phone_number
            
            # 会社概要ページのURLを探す
            about_urls = self._find_about_page_urls(soup, url)
            
            # 会社概要ページからも情報取得を試行
            about_info = {}
            for about_url in about_urls[:2]:  # 最大2つのページをチェック
                try:
                    time.sleep(0.5)  # 短い間隔で追加リクエスト
                    
                    # 新しいページで会社概要ページにアクセス
                    about_page = self.browser.new_page()
                    about_page.set_extra_http_headers({
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
                    })
                    
                    about_page.goto(about_url, timeout=self.timeout, wait_until='domcontentloaded')
                    about_page.wait_for_timeout(2000)
                    
                    try:
                        about_page.wait_for_load_state('networkidle', timeout=5000)
                    except:
                        pass
                    
                    # 会社概要ページでも直接的な電話番号取得を試行
                    about_phone = self._extract_phone_by_selectors(about_page)
                    
                    about_content = about_page.content()
                    about_soup = BeautifulSoup(about_content, 'html.parser')
                    about_text = about_soup.get_text()
                    about_info = self._extract_info_from_content(about_text)
                    
                    # セレクタで取得した電話番号を優先
                    if about_phone and not about_info.get('電話番号'):
                        about_info['電話番号'] = about_phone
                    
                    about_page.close()
                    
                    # より詳細な情報が取得できた場合は使用
                    for field in ['住所', '電話番号', 'FAX', '代表者', '設立年', '資本金']:
                        if about_info.get(field) and len(str(about_info[field])) > len(str(main_info.get(field, ''))):
                            main_info[field] = about_info[field]
                    
                    break  # 成功したら他のページは試さない
                    
                except Exception as e:
                    logger.warning(f"会社概要ページ取得失敗 {about_url}: {e}")
                    if 'about_page' in locals():
                        about_page.close()
                    continue
            
            # 取得した情報を統合
            for field, value in main_info.items():
                if value and field in company_info:
                    company_info[field] = value
            
            # 会社名が取得できていない場合、ページタイトルから推測
            if not company_info['取得した会社名']:
                title = soup.title.string if soup.title else ""
                if title:
                    # タイトルから会社名を抽出（簡単なパターン）
                    title_clean = re.sub(r'\s*[-|]\s*.*$', '', title).strip()
                    company_info['取得した会社名'] = title_clean
            
            company_info['取得ステータス'] = '成功'
            
            page.close()
            
        except Exception as e:
            error_msg = f"{type(e).__name__}: {str(e)}"
            company_info['取得ステータス'] = '失敗'
            company_info['エラー詳細'] = error_msg
            logger.error(f"{url} - {error_msg}")
            
            if 'page' in locals():
                page.close()
        
        return company_info
    
    def _extract_phone_by_selectors(self, page):
        """
        セレクタを使用した直接的な電話番号抽出
        """
        phone_selectors = [
            # tel:リンク
            'a[href^="tel:"]',
            # クラス名パターン
            '.tel', '.phone', '.telephone', '.contact-tel', '.company-tel',
            '.contact-phone', '.office-tel', '.main-tel',
            # ID パターン  
            '#tel', '#phone', '#telephone', '#contact-tel',
            # データ属性
            '[data-tel]', '[data-phone]',
            # テキストが「電話」「TEL」を含むセレクタ
            '*:contains("TEL")', '*:contains("電話")', '*:contains("Tel")',
            # その他の一般的なパターン
            '.contact-info a[href^="tel:"]',
            '.company-info .tel',
            '.access-info .tel'
        ]
        
        for selector in phone_selectors:
            try:
                elements = page.query_selector_all(selector)
                for element in elements:
                    # href属性から取得
                    href = element.get_attribute('href')
                    if href and href.startswith('tel:'):
                        phone = href.replace('tel:', '').strip()
                        phone = re.sub(r'[^\d\-]', '', phone)  # 数字とハイフンのみ抽出
                        if self._is_valid_phone(phone):
                            return phone
                    
                    # テキストから取得
                    text = element.text_content()
                    if text:
                        phone = self._extract_phone_from_text(text)
                        if phone:
                            return phone
                            
            except Exception as e:
                continue
        
        return None
    
    def _extract_phone_from_text(self, text):
        """
        テキストから電話番号を抽出する補助関数
        """
        # より柔軟な電話番号パターン
        phone_patterns = [
            r'(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',  # 基本パターン
            r'(\d{10,11})',  # ハイフンなし10-11桁
            r'\+81[-\s]?(\d{1,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',  # 国際番号
        ]
        
        for pattern in phone_patterns:
            matches = re.findall(pattern, text)
            for match in matches:
                phone = re.sub(r'[^\d\-]', '', str(match))
                if self._is_valid_phone(phone):
                    return phone
        
        return None
    
    def _is_valid_phone(self, phone):
        """
        電話番号の妥当性をチェック
        """
        if not phone:
            return False
        
        # 数字のみにする
        digits_only = re.sub(r'[^\d]', '', phone)
        
        # 日本の電話番号の桁数チェック
        if len(digits_only) < 10 or len(digits_only) > 11:
            return False
        
        # 明らかに無効なパターンを除外
        if digits_only.startswith('0000') or digits_only == '0' * len(digits_only):
            return False
        
        return True
    
    def _find_about_page_urls(self, soup, base_url):
        """
        会社概要ページのURLを検索（強化版）
        """
        about_urls = []
        
        # 検索パターン（優先順位順）
        about_patterns = [
            # 日本語
            r'会社概要', r'企業情報', r'会社情報', r'概要', r'会社案内', r'企業概要',
            r'アクセス', r'所在地', r'お問い合わせ', r'問い合わせ', r'連絡先',
            # 英語
            r'about', r'company', r'corporate', r'profile', r'contact', r'access',
            r'overview', r'info', r'office', r'location'
        ]
        
        # リンクを検索
        for link in soup.find_all('a', href=True):
            href = link.get('href')
            text = link.get_text(strip=True).lower()
            
            if not href:
                continue
            
            # 相対URLを絶対URLに変換
            full_url = urljoin(base_url, href)
            
            # JavaScriptリンクやメールリンクを除外
            if full_url.startswith(('javascript:', 'mailto:', 'tel:')):
                continue
            
            # パターンマッチング
            for pattern in about_patterns:
                if re.search(pattern, text, re.IGNORECASE) or re.search(pattern, href, re.IGNORECASE):
                    if full_url not in about_urls:
                        about_urls.append(full_url)
                    break
        
        return about_urls
    
    def _extract_info_from_content(self, text_content):
        """
        テキストコンテンツから会社情報を抽出（強化版）
        """
        info = {
            '住所': '',
            '電話番号': '',
            'FAX': '',
            '代表者': '',
            '設立年': '',
            '資本金': '',
            '取得した会社名': ''
        }
        
        # 強化された正規表現パターン
        patterns = {
            '住所': [
                r'住所[：:\s]*([〒\d\-\s]*[都道府県][^0-9\n]{1,50}[0-9\-\s]+[^0-9\n]*)',
                r'所在地[：:\s]*([〒\d\-\s]*[都道府県][^0-9\n]{1,50}[0-9\-\s]+[^0-9\n]*)',
                r'本社所在地[：:\s]*([〒\d\-\s]*[都道府県][^0-9\n]{1,50}[0-9\-\s]+[^0-9\n]*)',
                r'〒(\d{3}-\d{4}[^\n]*)',
                r'([都道府県][^0-9\n]{1,50}[0-9\-\s]+[^0-9\n]*)',
            ],
            '電話番号': [
                # より柔軟な電話番号パターン
                r'電話[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'TEL[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'Tel[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'tel[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'電話番号[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'連絡先[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                # ハイフンなしパターン
                r'TEL[：:\s]*(\d{10,11})',
                r'電話[：:\s]*(\d{10,11})',
                # 括弧付きパターン
                r'TEL[：:\s]*\(?(\d{2,4})\)?[-\s]?(\d{2,4})[-\s]?(\d{3,4})',
                # フリーダイヤル
                r'(0120[-\s]?\d{2,3}[-\s]?\d{3,4})',
                r'フリーダイヤル[：:\s]*(\d{4}[-\s]?\d{2,3}[-\s]?\d{3,4})',
            ],
            'FAX': [
                r'FAX[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'Fax[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'fax[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'ファクス[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'FAX番号[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
            ],
            '代表者': [
                r'代表取締役[：:\s]*([^\n]+)',
                r'代表者[：:\s]*([^\n]+)',
                r'代表[：:\s]*([^\n]+)',
                r'社長[：:\s]*([^\n]+)',
                r'CEO[：:\s]*([^\n]+)',
                r'President[：:\s]*([^\n]+)',
            ],
            '設立年': [
                r'設立[：:\s]*(\d{4}年\d{1,2}月\d{1,2}日)',
                r'設立[：:\s]*(\d{4}年\d{1,2}月)',
                r'設立[：:\s]*(\d{4}年)',
                r'創業[：:\s]*(\d{4}年)',
                r'設立日[：:\s]*(\d{4}年\d{1,2}月\d{1,2}日)',
                r'創立[：:\s]*(\d{4}年)',
            ],
            '資本金': [
                r'資本金[：:\s]*([0-9,]+円)',
                r'資本金[：:\s]*([0-9,]+万円)',
                r'資本金[：:\s]*([0-9,]+億円)',
                r'資本金[：:\s]*([0-9,]+千円)',
                r'資本[：:\s]*([0-9,]+円)',
            ],
            '取得した会社名': [
                r'会社名[：:\s]*([^\n]+)',
                r'社名[：:\s]*([^\n]+)',
                r'商号[：:\s]*([^\n]+)',
                r'法人名[：:\s]*([^\n]+)',
            ]
        }
        
        # 電話番号の特別処理：括弧付きパターンの結合
        phone_bracket_pattern = r'TEL[：:\s]*\(?(\d{2,4})\)?[-\s]?(\d{2,4})[-\s]?(\d{3,4})'
        match = re.search(phone_bracket_pattern, text_content)
        if match and not info['電話番号']:
            phone = f"{match.group(1)}-{match.group(2)}-{match.group(3)}"
            if self._is_valid_phone(phone):
                info['電話番号'] = phone
        
        # パターンマッチングで情報抽出
        for field, pattern_list in patterns.items():
            if info[field]:  # 既に値が設定されている場合はスキップ
                continue
                
            for pattern in pattern_list:
                match = re.search(pattern, text_content)
                if match:
                    value = match.group(1).strip()
                    if value and not info[field]:  # 空でない かつ まだ値が設定されていない
                        # 電話番号の場合は妥当性チェック
                        if field == '電話番号':
                            if self._is_valid_phone(value):
                                info[field] = value
                                break
                        else:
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
        CSVファイルから企業一覧を読み込んで情報を取得（強化版）
        """
        if output_csv_path is None:
            output_csv_path = csv_file_path.replace('.csv', '_enhanced詳細情報.csv')
        
        print(f"\n🔍 CSVファイル読み込み処理（強化版）")
        print(f"入力ファイルパス: {csv_file_path}")
        print(f"絶対パス: {os.path.abspath(csv_file_path)}")
        print(f"ファイル存在確認: {os.path.exists(csv_file_path)}")
        
        try:
            # CSVファイル読み込み
            df = pd.read_csv(csv_file_path, encoding='utf-8-sig')
            logger.info(f"CSVファイルを読み込みました: {len(df)}件")
            
            # 結果を格納するリスト
            results = []
            
            # 統計情報
            stats = {
                'total': len(df),
                'success': 0,
                'failed': 0,
                'errors': {}
            }
            
            # 各企業の情報を取得（シーケンシャル処理でブラウザリソースを管理）
            for index, row in df.iterrows():
                try:
                    company_name = row.get('company_name', row.get('会社名', ''))
                    url = row.get('url', row.get('URL', row.get('ホームページURL', '')))
                    
                    if not url:
                        logger.warning(f"URLが見つかりません: {company_name}")
                        continue
                    
                    # URLの正規化
                    if not url.startswith(('http://', 'https://')):
                        url = 'https://' + url
                    
                    # 情報抽出
                    company_info = self.extract_company_info(url, company_name)
                    results.append(company_info)
                    
                    # 統計更新
                    if company_info['取得ステータス'] == '成功':
                        stats['success'] += 1
                        logger.info(f"完了 ({index + 1}/{len(df)}): {company_name}")
                    else:
                        stats['failed'] += 1
                        error_type = company_info['エラー詳細'].split(':')[0]
                        stats['errors'][error_type] = stats['errors'].get(error_type, 0) + 1
                    
                    # 進捗表示（10件ごと）
                    if (index + 1) % 10 == 0:
                        logger.info(f"進捗: {index + 1}/{len(df)} (成功: {stats['success']}件)")
                    
                    # レート制限
                    time.sleep(self.delay)
                    
                except Exception as e:
                    logger.error(f"処理エラー {company_name}: {e}")
                    stats['failed'] += 1
                    error_type = type(e).__name__
                    stats['errors'][error_type] = stats['errors'].get(error_type, 0) + 1
            
            # 結果をCSVに保存
            if results:
                results_df = pd.DataFrame(results)
                results_df.to_csv(output_csv_path, index=False, encoding='utf-8-sig')
                logger.info(f"結果を保存しました: {output_csv_path}")
            
            # 統計表示
            self._display_stats(results, stats)
            
            return results
            
        except Exception as e:
            logger.error(f"ファイルが見つかりません: {csv_file_path}")
            logger.error(f"詳細エラー: {e}")
            print(f"❌ ファイルが見つかりません: {csv_file_path}")
            print(f"詳細エラー: {e}")
            return None
    
    def _display_stats(self, results, stats):
        """統計情報を表示（強化版）"""
        print("\n" + "="*60)
        print("取得結果統計（強化版）")
        print("="*60)
        print(f"総企業数: {stats['total']}")
        print(f"成功: {stats['success']} ({stats['success']/stats['total']*100:.1f}%)")
        print(f"失敗: {stats['failed']} ({stats['failed']/stats['total']*100:.1f}%)")
        
        # 各項目の取得率を計算
        if results:
            field_stats = {}
            for field in ['取得した会社名', '住所', '電話番号', 'FAX', '代表者', '設立年', '資本金']:
                count = sum(1 for r in results if r.get(field, '').strip())
                field_stats[field] = count
            
            print(f"\n各項目の取得率:")
            print("-" * 40)
            for field, count in field_stats.items():
                rate = count / stats['total'] * 100
                prev_rate = {
                    '住所': 61.1, '電話番号': 23.1, 'FAX': 13.1,
                    '代表者': 62.4, '設立年': 21.7, '資本金': 25.3,
                    '取得した会社名': 98.6
                }.get(field, 0)
                improvement = f" (+{rate-prev_rate:.1f}%)" if rate > prev_rate else ""
                print(f"{field}: {count}/{stats['total']} ({rate:.1f}%){improvement}")
        
        if stats['errors']:
            print(f"\nエラー内訳:")
            print("-" * 40)
            for error_type, count in stats['errors'].items():
                print(f"{error_type}: {count}件")
        
        print("="*60)

def main(csv_path):
    """
    メイン実行関数
    """
    # 設定
    input_csv = csv_path  # 入力CSVファイル名
    output_csv = "results/results_enhanced.csv"  # 出力CSVファイル名
    
    # 出力ディレクトリを作成
    os.makedirs(os.path.dirname(output_csv), exist_ok=True)
    
    # 強化版Playwrightスクレイパーを使用
    with EnhancedCompanyInfoScraper(
        delay=2.0,        # リクエスト間隔（秒）
        timeout=30000,    # タイムアウト（ミリ秒）
        max_workers=1     # シーケンシャル処理でブラウザリソース管理
    ) as scraper:
        
        print("企業情報の一括取得を開始します...（強化版）")
        print(f"入力ファイル: {input_csv}")
        print(f"出力ファイル: {output_csv}")
        print("")
        
        # スクレイピング実行
        results = scraper.scrape_companies_from_csv(input_csv, output_csv)
        
        if results:
            print(f"処理完了！ {len(results)}件の企業情報を取得しました。")
            print(f"結果は {output_csv} に保存されました。")
        else:
            print("処理に失敗しました。")

if __name__ == "__main__":
    print("🔍 実際のファイル構造に基づく実行（強化版）")
    
    # 実際のCSVファイルパス
    csv_path = "/Users/matsuzawakazuhiro/Desktop/NDM-資料一式/scrayping-train/data/ccaj-members.csv"
    
    if os.path.exists(csv_path):
        print(f"✅ CSVファイル発見: {csv_path}")
        main(csv_path)
    else:
        print(f"❌ CSVファイルが見つかりません: {csv_path}")