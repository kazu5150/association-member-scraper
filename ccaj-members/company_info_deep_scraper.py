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

class DeepSearchCompanyInfoScraper:
    def __init__(self, delay=1.0, timeout=30000, max_workers=2, max_pages=5):
        """
        深い探索機能付き企業情報スクレイパー
        
        Args:
            delay: リクエスト間の待機時間（秒）
            timeout: ページロードタイムアウト（ミリ秒）
            max_workers: 並列処理数
            max_pages: 1つの企業で探索する最大ページ数
        """
        self.delay = delay
        self.timeout = timeout
        self.max_workers = max_workers
        self.max_pages = max_pages
        self.playwright = None
        self.browser = None
        
        # 訪問済みページを記録（無限ループ防止）
        self.visited_urls = set()
        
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
        指定されたURLから会社情報を抽出（深い探索版）
        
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
            'エラー詳細': '',
            '探索ページ数': 0  # デバッグ用
        }
        
        # 企業ごとに訪問済みURLをリセット
        self.visited_urls.clear()
        
        try:
            logger.info(f"深い探索開始: {url}")
            
            # 探索する全URLのキュー
            urls_to_explore = [url]
            explored_count = 0
            
            # 最良の情報を保持
            best_info = self._create_empty_info()
            
            while urls_to_explore and explored_count < self.max_pages:
                current_url = urls_to_explore.pop(0)
                
                # 既に訪問済みの場合はスキップ
                if current_url in self.visited_urls:
                    continue
                
                self.visited_urls.add(current_url)
                explored_count += 1
                
                logger.info(f"  探索中 ({explored_count}/{self.max_pages}): {current_url}")
                
                # 新しいページを作成
                page = self.browser.new_page()
                
                try:
                    # User-Agentを設定
                    page.set_extra_http_headers({
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
                    })
                    
                    # ページにアクセス
                    page.goto(current_url, timeout=self.timeout, wait_until='domcontentloaded')
                    page.wait_for_timeout(1500)
                    
                    try:
                        page.wait_for_load_state('networkidle', timeout=3000)
                    except:
                        pass
                    
                    # 1. セレクタによる直接的な情報取得
                    page_phone = self._extract_phone_by_selectors(page)
                    
                    # 2. HTMLコンテンツから情報抽出
                    content = page.content()
                    soup = BeautifulSoup(content, 'html.parser')
                    text_content = soup.get_text()
                    
                    page_info = self._extract_info_from_content(text_content)
                    
                    # セレクタで取得した電話番号を優先
                    if page_phone and not page_info.get('電話番号'):
                        page_info['電話番号'] = page_phone
                    
                    # より良い情報があれば更新
                    best_info = self._merge_info(best_info, page_info)
                    
                    # 3. さらなる探索ページを発見
                    if explored_count < self.max_pages:
                        new_urls = self._find_contact_pages(soup, current_url)
                        
                        # まだ探索していないURLを追加
                        for new_url in new_urls:
                            if new_url not in self.visited_urls and new_url not in urls_to_explore:
                                urls_to_explore.append(new_url)
                    
                    # 短い間隔で次のページへ
                    time.sleep(0.3)
                    
                except Exception as e:
                    logger.warning(f"  ページ探索失敗 {current_url}: {e}")
                
                finally:
                    page.close()
            
            # 取得した情報を統合
            for field, value in best_info.items():
                if value and field in company_info:
                    company_info[field] = value
            
            # 会社名が取得できていない場合の処理
            if not company_info['取得した会社名'] and company_name_hint:
                company_info['取得した会社名'] = company_name_hint
            
            company_info['取得ステータス'] = '成功'
            company_info['探索ページ数'] = explored_count
            
            logger.info(f"  深い探索完了: {explored_count}ページ探索, 電話番号={'取得' if company_info['電話番号'] else '未取得'}")
            
        except Exception as e:
            error_msg = f"{type(e).__name__}: {str(e)}"
            company_info['取得ステータス'] = '失敗'
            company_info['エラー詳細'] = error_msg
            logger.error(f"{url} - {error_msg}")
        
        return company_info
    
    def _find_contact_pages(self, soup, base_url):
        """
        Contact・Access専用ページなど、詳細情報が含まれる可能性の高いページを発見
        """
        contact_urls = []
        
        # 優先度付きキーワードパターン
        high_priority_patterns = [
            # Contact系（最重要）
            r'contact', r'お問い合わせ', r'問い合わせ', r'連絡先', r'連絡',
            # Access系（重要）  
            r'access', r'アクセス', r'所在地', r'オフィス', r'office',
            # Company詳細系
            r'会社概要', r'企業情報', r'会社情報', r'概要', r'会社案内',
            r'about', r'company', r'corporate', r'profile',
        ]
        
        medium_priority_patterns = [
            # Location系
            r'location', r'地図', r'map', r'店舗', r'営業所', r'支社', r'支店',
            # Info系
            r'info', r'information', r'案内', r'詳細', r'guide',
            # Other
            r'採用', r'recruit', r'privacy', r'help', r'faq'
        ]
        
        # URLパターンによる直接検索
        url_patterns = [
            '/contact', '/contact/', '/contact.html', '/contact.php',
            '/access', '/access/', '/access.html',  
            '/company', '/company/', '/company.html',
            '/about', '/about/', '/about.html',
            '/office', '/office/', '/office.html',
            '/info', '/info/', '/info.html',
            '/profile', '/profile/', '/profile.html',
            # 日本語URL
            '/お問い合わせ', '/アクセス', '/会社概要', '/企業情報',
        ]
        
        # 1. URLパターンから直接構築
        for pattern in url_patterns:
            candidate_url = urljoin(base_url, pattern)
            if candidate_url not in contact_urls:
                contact_urls.append(candidate_url)
        
        # 2. リンクテキストから検索
        priority_urls = []
        medium_urls = []
        
        for link in soup.find_all('a', href=True):
            href = link.get('href')
            if not href:
                continue
                
            text = link.get_text(strip=True).lower()
            full_url = urljoin(base_url, href)
            
            # 除外パターン
            if any(skip in full_url.lower() for skip in [
                'javascript:', 'mailto:', 'tel:', '#', 'pdf', 'zip',
                'twitter', 'facebook', 'instagram', 'youtube', 'linkedin'
            ]):
                continue
            
            # 高優先度チェック
            for pattern in high_priority_patterns:
                if re.search(pattern, text, re.IGNORECASE) or re.search(pattern, href, re.IGNORECASE):
                    if full_url not in priority_urls:
                        priority_urls.append(full_url)
                    break
            else:
                # 中優先度チェック
                for pattern in medium_priority_patterns:
                    if re.search(pattern, text, re.IGNORECASE) or re.search(pattern, href, re.IGNORECASE):
                        if full_url not in medium_urls:
                            medium_urls.append(full_url)
                        break
        
        # 優先度順に結合（高優先度を先に）
        result_urls = []
        for url_list in [contact_urls, priority_urls, medium_urls]:
            for url in url_list:
                if url not in result_urls:
                    result_urls.append(url)
        
        # 最大10個まで（処理時間を考慮）
        return result_urls[:10]
    
    def _create_empty_info(self):
        """空の情報辞書を作成"""
        return {
            '住所': '',
            '電話番号': '',
            'FAX': '',
            '代表者': '',
            '設立年': '',
            '資本金': '',
            '取得した会社名': ''
        }
    
    def _merge_info(self, best_info, new_info):
        """
        2つの情報を比較して、より良い方を選択
        """
        merged = best_info.copy()
        
        for field in merged.keys():
            best_value = str(best_info.get(field, ''))
            new_value = str(new_info.get(field, ''))
            
            # より長い情報を優先（ただし、明らかに長すぎる場合は除外）
            if new_value and len(new_value) > len(best_value) and len(new_value) < 500:
                merged[field] = new_value
            # 電話番号の特別処理：既存がない場合は新しい値を採用
            elif field == '電話番号' and not best_value and new_value:
                merged[field] = new_value
        
        return merged
    
    def _extract_phone_by_selectors(self, page):
        """
        セレクタを使用した直接的な電話番号抽出（強化版）
        """
        phone_selectors = [
            # tel:リンク
            'a[href^="tel:"]',
            # 一般的なクラス名
            '.tel', '.phone', '.telephone', '.contact-tel', '.company-tel',
            '.contact-phone', '.office-tel', '.main-tel', '.phone-number',
            # ID パターン  
            '#tel', '#phone', '#telephone', '#contact-tel', '#company-tel',
            # データ属性
            '[data-tel]', '[data-phone]', '[data-telephone]',
            # Contact系ページでよく見る構造
            '.contact .tel', '.contact .phone',
            '.access .tel', '.access .phone',
            '.company-info .tel', '.company-info .phone',
            '.office-info .tel', '.office-info .phone',
            # テーブル構造
            'td:contains("電話")', 'td:contains("TEL")', 'td:contains("Tel")',
            'dt:contains("電話")', 'dt:contains("TEL")', 
            # その他
            '.contact-info a[href^="tel:"]',
            '.footer .tel', '.header .tel'
        ]
        
        for selector in phone_selectors:
            try:
                elements = page.query_selector_all(selector)
                for element in elements:
                    # href属性から取得
                    href = element.get_attribute('href')
                    if href and href.startswith('tel:'):
                        phone = href.replace('tel:', '').strip()
                        phone = re.sub(r'[^\d\-]', '', phone)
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
        """テキストから電話番号を抽出する補助関数（強化版）"""
        # より柔軟な電話番号パターン
        phone_patterns = [
            r'(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',  # 基本パターン
            r'(\d{10,11})',  # ハイフンなし10-11桁
            r'\+81[-\s]?(\d{1,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',  # 国際番号
            r'(\d{4}[-\s]?\d{2,3}[-\s]?\d{3,4})',  # フリーダイヤル形式
        ]
        
        for pattern in phone_patterns:
            matches = re.findall(pattern, text)
            for match in matches:
                phone = re.sub(r'[^\d\-]', '', str(match))
                if self._is_valid_phone(phone):
                    return phone
        
        return None
    
    def _is_valid_phone(self, phone):
        """電話番号の妥当性をチェック（強化版）"""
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
        
        # 携帯電話、固定電話、フリーダイヤルの番号パターンチェック
        if not (digits_only.startswith(('03', '04', '06', '07', '08', '09', '0120', '0800', '050'))):
            return False
        
        return True
    
    def _extract_info_from_content(self, text_content):
        """テキストコンテンツから会社情報を抽出（強化版）"""
        info = self._create_empty_info()
        
        # 強化された正規表現パターン
        patterns = {
            '住所': [
                r'住所[：:\s]*([〒\d\-\s]*[都道府県][^0-9\n]{1,50}[0-9\-\s]+[^0-9\n]*)',
                r'所在地[：:\s]*([〒\d\-\s]*[都道府県][^0-9\n]{1,50}[0-9\-\s]+[^0-9\n]*)',
                r'本社所在地[：:\s]*([〒\d\-\s]*[都道府県][^0-9\n]{1,50}[0-9\-\s]+[^0-9\n]*)',
                r'本社住所[：:\s]*([〒\d\-\s]*[都道府県][^0-9\n]{1,50}[0-9\-\s]+[^0-9\n]*)',
                r'〒(\d{3}-\d{4}[^\n]*)',
            ],
            '電話番号': [
                # 基本パターン
                r'電話[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'TEL[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
                r'Tel[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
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
                # 代表番号
                r'代表[：:\s]*(\d{2,4}[-\s]?\d{2,4}[-\s]?\d{3,4})',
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
                    if value and not info[field]:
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
                if zip_code not in info['住所']:
                    info['住所'] = f"{zip_code} {info['住所']}"
        
        return info
    
    def scrape_companies_from_csv(self, csv_file_path, output_csv_path=None):
        """CSVファイルから企業一覧を読み込んで情報を取得（深い探索版）"""
        if output_csv_path is None:
            output_csv_path = csv_file_path.replace('.csv', '_deep詳細情報.csv')
        
        print(f"\n🔍 CSVファイル読み込み処理（深い探索版）")
        print(f"入力ファイルパス: {csv_file_path}")
        print(f"最大探索ページ数: {self.max_pages}")
        
        try:
            df = pd.read_csv(csv_file_path, encoding='utf-8-sig')
            logger.info(f"CSVファイルを読み込みました: {len(df)}件")
            
            results = []
            stats = {
                'total': len(df),
                'success': 0,
                'failed': 0,
                'errors': {},
                'total_pages_explored': 0
            }
            
            # 各企業の情報を取得
            for index, row in df.iterrows():
                try:
                    company_name = row.get('company_name', row.get('会社名', ''))
                    url = row.get('url', row.get('URL', row.get('ホームページURL', '')))
                    
                    if not url:
                        logger.warning(f"URLが見つかりません: {company_name}")
                        continue
                    
                    if not url.startswith(('http://', 'https://')):
                        url = 'https://' + url
                    
                    # 深い探索で情報抽出
                    company_info = self.extract_company_info(url, company_name)
                    results.append(company_info)
                    
                    # 統計更新
                    if company_info['取得ステータス'] == '成功':
                        stats['success'] += 1
                    else:
                        stats['failed'] += 1
                        error_type = company_info['エラー詳細'].split(':')[0] if company_info['エラー詳細'] else 'Unknown'
                        stats['errors'][error_type] = stats['errors'].get(error_type, 0) + 1
                    
                    stats['total_pages_explored'] += company_info.get('探索ページ数', 0)
                    
                    # 進捗表示
                    if (index + 1) % 10 == 0:
                        current_phone_rate = sum(1 for r in results if r.get('電話番号', '').strip()) / len(results) * 100
                        logger.info(f"進捗: {index + 1}/{len(df)} (成功: {stats['success']}件, 電話番号取得率: {current_phone_rate:.1f}%)")
                    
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
            logger.error(f"ファイル処理エラー: {e}")
            return None
    
    def _display_stats(self, results, stats):
        """統計情報を表示（深い探索版）"""
        print("\n" + "="*60)
        print("取得結果統計（深い探索版）")
        print("="*60)
        print(f"総企業数: {stats['total']}")
        print(f"成功: {stats['success']} ({stats['success']/stats['total']*100:.1f}%)")
        print(f"失敗: {stats['failed']} ({stats['failed']/stats['total']*100:.1f}%)")
        print(f"総探索ページ数: {stats['total_pages_explored']}ページ")
        print(f"平均探索ページ数: {stats['total_pages_explored']/stats['total']:.1f}ページ/企業")
        
        if results:
            field_stats = {}
            for field in ['取得した会社名', '住所', '電話番号', 'FAX', '代表者', '設立年', '資本金']:
                count = sum(1 for r in results if r.get(field, '').strip())
                field_stats[field] = count
            
            print(f"\n各項目の取得率:")
            print("-" * 40)
            prev_rates = {
                '住所': 68.3, '電話番号': 49.8, 'FAX': 14.5,
                '代表者': 67.9, '設立年': 21.3, '資本金': 23.5,
                '取得した会社名': 98.2
            }
            
            for field, count in field_stats.items():
                rate = count / stats['total'] * 100
                prev_rate = prev_rates.get(field, 0)
                improvement = f" (+{rate-prev_rate:.1f}%)" if rate > prev_rate else f" ({rate-prev_rate:.1f}%)" if rate < prev_rate else ""
                status = "🎯" if field == '電話番号' and rate >= 70 else "📈" if rate > prev_rate else ""
                print(f"{status} {field}: {count}/{stats['total']} ({rate:.1f}%){improvement}")
        
        if stats['errors']:
            print(f"\nエラー内訳:")
            print("-" * 40)
            for error_type, count in stats['errors'].items():
                print(f"{error_type}: {count}件")
        
        print("="*60)

def main(csv_path):
    """メイン実行関数"""
    input_csv = csv_path
    output_csv = "results/results_deep.csv"
    
    os.makedirs(os.path.dirname(output_csv), exist_ok=True)
    
    # 深い探索版スクレイパーを使用
    with DeepSearchCompanyInfoScraper(
        delay=2.5,        # 少し長めの間隔（サーバー負荷軽減）
        timeout=30000,    # タイムアウト（ミリ秒）
        max_workers=1,    # シーケンシャル処理
        max_pages=5       # 1企業あたり最大5ページまで探索
    ) as scraper:
        
        print("🚀 企業情報の深い探索を開始します！")
        print(f"📊 目標: 電話番号取得率 49.8% → 70%")
        print(f"📁 入力ファイル: {input_csv}")
        print(f"📁 出力ファイル: {output_csv}")
        print("")
        
        results = scraper.scrape_companies_from_csv(input_csv, output_csv)
        
        if results:
            phone_count = sum(1 for r in results if r.get('電話番号', '').strip())
            phone_rate = phone_count / len(results) * 100
            print(f"🎉 処理完了！ {len(results)}件の企業情報を取得しました。")
            print(f"📞 電話番号取得率: {phone_rate:.1f}% ({phone_count}件)")
            print(f"📁 結果は {output_csv} に保存されました。")
            
            if phone_rate >= 70:
                print("🎯 目標達成！70%を突破しました！")
            else:
                print(f"📈 改善中... あと{70-phone_rate:.1f}%で目標達成です！")
        else:
            print("❌ 処理に失敗しました。")

if __name__ == "__main__":
    print("🔍 深い探索版企業情報スクレイパー")
    
    csv_path = "/Users/matsuzawakazuhiro/Desktop/NDM-資料一式/scrayping-train/data/ccaj-members.csv"
    
    if os.path.exists(csv_path):
        print(f"✅ CSVファイル発見: {csv_path}")
        main(csv_path)
    else:
        print(f"❌ CSVファイルが見つかりません: {csv_path}")