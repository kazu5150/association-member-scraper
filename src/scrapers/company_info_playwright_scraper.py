# ライブラリのインポート
from playwright.sync_api import sync_playwright  # ブラウザ自動化ライブラリ
from bs4 import BeautifulSoup  # HTMLパーシング用
import re  # 正規表現処理
import csv  # CSV操作
import json  # JSON操作
import time  # 時間制御
import os  # OS操作
import pandas as pd  # データ操作
from urllib.parse import urljoin, urlparse  # URL操作
import logging  # ログ出力
from concurrent.futures import ThreadPoolExecutor, as_completed  # 並列処理

# ログ設定
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class CompanyInfoPlaywrightScraper:
    """
    Playwrightを使用した企業情報スクレイピングクラス
    
    主な機能:
    - ブラウザ自動化による動的サイト対応
    - JavaScriptレンダリング対応
    - 企業の詳細情報抽出
    - CSVファイル一括処理
    """
    def __init__(self, delay=1.0, timeout=30000, max_workers=2):
        """
        Playwrightベースの企業情報スクレイパーの初期化
        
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
        指定されたURLから会社情報を抽出（Playwrightベース）
        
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
            
            # User-Agentを設定（ボット検出回避）
            page.set_extra_http_headers({
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            })
            
            # メインページにアクセス（DOMContentLoadedまで待機）
            page.goto(url, timeout=self.timeout, wait_until='domcontentloaded')
            
            # JavaScriptの実行完了を待つ（2秒間）
            page.wait_for_timeout(2000)
            
            # ネットワーク活動が落ち着くまで待機（タイムアウト制限付き）
            try:
                page.wait_for_load_state('networkidle', timeout=5000)
            except:
                pass  # タイムアウトしても処理を継続
            
            # HTMLコンテンツを取得してパース
            content = page.content()
            soup = BeautifulSoup(content, 'html.parser')
            text_content = soup.get_text()
            
            # メインページから会社情報を抽出
            main_info = self._extract_info_from_content(text_content)
            
            # 会社概要・企業情報ページのURLを探す
            about_urls = self._find_about_page_urls(soup, url)
            
            # 会社概要ページからも情報取得を試行（より詳細な情報を期待）
            about_info = {}
            for about_url in about_urls[:2]:  # 最大2つのページをチェック
                try:
                    time.sleep(0.5)  # サーバー負荷軽減のための待機
                    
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
                    
                    # 会社概要ページのHTMLを解析
                    about_content = about_page.content()
                    about_soup = BeautifulSoup(about_content, 'html.parser')
                    about_text = about_soup.get_text()
                    about_info = self._extract_info_from_content(about_text)
                    
                    about_page.close()
                    
                    # より詳細な情報が取得できた場合は情報を統合
                    if len(about_info.get('住所', '')) > len(main_info.get('住所', '')):
                        main_info.update(about_info)
                    
                    break  # 成功したら他のページは試さない
                    
                except Exception as e:
                    logger.warning(f"会社概要ページ取得失敗 {about_url}: {e}")
                    if 'about_page' in locals():
                        about_page.close()
                    continue
            
            # メインページと会社概要ページの情報を統合
            for field, value in main_info.items():
                if value and field in company_info:
                    company_info[field] = value
            
            # 会社名が取得できていない場合、ページタイトルから推測
            if not company_info['取得した会社名']:
                title = soup.title.string if soup.title else ""
                if title:
                    # タイトルから不要部分を除去して会社名を抽出
                    title_clean = re.sub(r'\s*[-|]\s*.*$', '', title).strip()
                    company_info['取得した会社名'] = title_clean
            
            # 処理成功を記録
            company_info['取得ステータス'] = '成功'
            
            # ページリソースを解放
            page.close()
            
        except Exception as e:
            error_msg = f"{type(e).__name__}: {str(e)}"
            company_info['取得ステータス'] = '失敗'
            company_info['エラー詳細'] = error_msg
            logger.error(f"{url} - {error_msg}")
            
            if 'page' in locals():
                page.close()
        
        return company_info
    
    def _find_about_page_urls(self, soup, base_url):
        """
        会社概要・企業情報ページのURLを検索
        
        Args:
            soup: BeautifulSoupオブジェクト
            base_url: ベースURL
            
        Returns:
            list: 会社概要ページのURLリスト
        """
        about_urls = []
        
        # 検索対象のキーワードパターン（日本語・英語）
        about_patterns = [
            r'会社概要', r'企業情報', r'会社情報', r'概要', r'会社案内',
            r'about', r'company', r'corporate', r'profile'
        ]
        
        # ページ内のすべてのリンクを検索
        for link in soup.find_all('a', href=True):
            href = link.get('href')
            text = link.get_text(strip=True).lower()
            
            if not href:
                continue
            
            # 相対URLを絶対URLに変換
            full_url = urljoin(base_url, href)
            
            # 無効なリンクを除外
            if full_url.startswith(('javascript:', 'mailto:')):
                continue
            
            # キーワードパターンとのマッチング（リンクテキストまたはURL）
            for pattern in about_patterns:
                if re.search(pattern, text, re.IGNORECASE) or re.search(pattern, href, re.IGNORECASE):
                    if full_url not in about_urls:
                        about_urls.append(full_url)
                    break
        
        return about_urls
    
    def _extract_info_from_content(self, text_content):
        """
        テキストコンテンツから会社情報を正規表現で抽出
        
        Args:
            text_content: HTMLから抽出したテキストコンテンツ
            
        Returns:
            dict: 抽出された会社情報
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
        
        # 各項目の正規表現パターン定義
        patterns = {
            '住所': [
                r'住所[：:\s]*([^\n]+)',
                r'所在地[：:\s]*([^\n]+)',
                r'本社[：:\s]*([^\n]+)',
                r'〒(\d{3}-\d{4}[^\n]+)',
            ],
            '電話番号': [
                r'TEL[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'Tel[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'tel[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'電話[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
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
        
        # パターンマッチングで情報抽出（最初にマッチした値を採用）
        for field, pattern_list in patterns.items():
            for pattern in pattern_list:
                match = re.search(pattern, text_content)
                if match:
                    value = match.group(1).strip()
                    if value and not info[field]:  # 空でない かつ まだ値が設定されていない
                        info[field] = value
                        break
        
        # 住所に郵便番号を含める後処理
        if info['住所'] and not info['住所'].startswith('〒'):
            zip_match = re.search(r'〒(\d{3}-\d{4})', text_content)
            if zip_match:
                zip_code = zip_match.group()
                # 住所に郵便番号が含まれていない場合は先頭に追加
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
            output_csv_path = csv_file_path.replace('.csv', '_playwright詳細情報.csv')
        
        print(f"\n🔍 CSVファイル読み込み処理（Playwright版）")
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
            
            # 各企業の情報を順次取得（シーケンシャル処理でブラウザリソースを管理）
            for index, row in df.iterrows():
                try:
                    # CSVから企業名とURLを取得（複数の列名パターンに対応）
                    company_name = row.get('company_name', row.get('会社名', ''))
                    url = row.get('url', row.get('URL', row.get('ホームページURL', '')))
                    
                    if not url:
                        logger.warning(f"URLが見つかりません: {company_name}")
                        continue
                    
                    # URLの正規化（プロトコルが省略されている場合はhttpsを追加）
                    if not url.startswith(('http://', 'https://')):
                        url = 'https://' + url
                    
                    # 企業情報をスクレイピング
                    company_info = self.extract_company_info(url, company_name)
                    results.append(company_info)
                    
                    # 処理結果の統計を更新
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
                    
                    # サーバー負荷軽減のためのレート制限
                    time.sleep(self.delay)
                    
                except Exception as e:
                    logger.error(f"処理エラー {company_name}: {e}")
                    stats['failed'] += 1
                    error_type = type(e).__name__
                    stats['errors'][error_type] = stats['errors'].get(error_type, 0) + 1
            
            # スクレイピング結果をCSVファイルに保存
            if results:
                results_df = pd.DataFrame(results)
                results_df.to_csv(output_csv_path, index=False, encoding='utf-8-sig')
                logger.info(f"結果を保存しました: {output_csv_path}")
            
            # 処理結果の統計情報を表示
            self._display_stats(results, stats)
            
            return results
            
        except Exception as e:
            logger.error(f"ファイルが見つかりません: {csv_file_path}")
            logger.error(f"詳細エラー: {e}")
            print(f"❌ ファイルが見つかりません: {csv_file_path}")
            print(f"詳細エラー: {e}")
            return None
    
    def _display_stats(self, results, stats):
        """
        スクレイピング結果の統計情報を表示
        
        Args:
            results: スクレイピング結果のリスト
            stats: 統計データの辞書
        """
        print("\n" + "="*60)
        print("取得結果統計（Playwright版）")
        print("="*60)
        print(f"総企業数: {stats['total']}")
        print(f"成功: {stats['success']} ({stats['success']/stats['total']*100:.1f}%)")
        print(f"失敗: {stats['failed']} ({stats['failed']/stats['total']*100:.1f}%)")
        
        # 各項目の取得率を計算・表示
        if results:
            field_stats = {}
            for field in ['取得した会社名', '住所', '電話番号', 'FAX', '代表者', '設立年', '資本金']:
                count = sum(1 for r in results if r.get(field, '').strip())
                field_stats[field] = count
            
            print(f"\n各項目の取得率:")
            print("-" * 40)
            for field, count in field_stats.items():
                rate = count / stats['total'] * 100
                print(f"{field}: {count}/{stats['total']} ({rate:.1f}%)")
        
        # エラーの内訳を表示
        if stats['errors']:
            print(f"\nエラー内訳:")
            print("-" * 40)
            for error_type, count in stats['errors'].items():
                print(f"{error_type}: {count}件")
        
        print("="*60)

def main(csv_path):
    """
    メイン実行関数 - Playwrightスクレイパーを実行
    
    Args:
        csv_path: 入力CSVファイルのパス
    """
    # 入出力ファイル設定
    input_csv = csv_path  # 入力CSVファイル名
    output_csv = "results/results_playwright.csv"  # 出力CSVファイル名
    
    # 出力ディレクトリを作成
    os.makedirs(os.path.dirname(output_csv), exist_ok=True)
    
    # Playwrightスクレイパーのインスタンス作成・実行
    with CompanyInfoPlaywrightScraper(
        delay=2.0,        # リクエスト間隔（秒）- サーバー負荷軽減
        timeout=30000,    # ページロードタイムアウト（ミリ秒）
        max_workers=1     # シーケンシャル処理でブラウザリソース管理
    ) as scraper:
        
        print("企業情報の一括取得を開始します...（Playwright版）")
        print(f"入力ファイル: {input_csv}")
        print(f"出力ファイル: {output_csv}")
        print("")
        
        # CSVファイルからスクレイピング実行
        results = scraper.scrape_companies_from_csv(input_csv, output_csv)
        
        if results:
            print(f"処理完了！ {len(results)}件の企業情報を取得しました。")
            print(f"結果は {output_csv} に保存されました。")
        else:
            print("処理に失敗しました。")

if __name__ == "__main__":
    """
    スクリプト直接実行時の処理
    CSVファイルを検索して自動実行
    """
    print("🔍 実際のファイル構造に基づく実行（Playwright版）")
    
    # 現在のディレクトリ情報を表示
    current_dir = os.getcwd()
    print(f"現在のディレクトリ: {current_dir}")
    
    # 実際のCSVファイルパス（固定パス）
    csv_path = "/Users/matsuzawakazuhiro/Desktop/NDM-資料一式/scrayping-train/data/ccaj-members.csv"
    
    if os.path.exists(csv_path):
        print(f"✅ CSVファイル発見: {csv_path}")
        main(csv_path)
    else:
        print(f"❌ CSVファイルが見つかりません: {csv_path}")
        print("利用可能なCSVファイルを検索中...")
        
        # 相対パスでの検索リスト
        search_paths = [
            "../data/ccaj-members.csv",
            "../data/ccaj_members.csv", 
            "../ccaj-members/ccaj_members.csv",
            "ccaj_members.csv",
            "ccaj-members.csv"
        ]
        
        found = False
        for path in search_paths:
            abs_path = os.path.abspath(path)
            exists = os.path.exists(path)
            print(f"{'✅ 発見' if exists else '❌ 存在しない'}: {path}")
            
            if exists and not found:
                print(f"📄 使用するファイル: {abs_path}")
                main(path)
                found = True
        
        if not found:
            print("\n🔍 ディレクトリ構造:")
            
            # 上位ディレクトリの構造を表示
            parent_dir = os.path.dirname(current_dir)
            for item in os.listdir(parent_dir):
                item_path = os.path.join(parent_dir, item)
                if os.path.isdir(item_path):
                    print(f"📁 {item}/")
                    # サブディレクトリのCSVファイルもチェック
                    try:
                        for sub_item in os.listdir(item_path):
                            if sub_item.endswith('.csv'):
                                print(f"   📄 {sub_item}")
                    except:
                        pass
                elif item.endswith('.csv'):
                    print(f"📄 {item}")
            
            print(f"\n💡 手動でパスを指定して実行してください:")
            print(f'python3 -c "')
            print(f'from company_info_playwright_scraper import main')
            print(f"main('実際のCSVファイルパス')\"")