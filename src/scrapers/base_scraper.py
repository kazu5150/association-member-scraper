"""
ベーススクレイピングクラス
"""
import requests
from abc import ABC, abstractmethod
import time
import logging
from ..utils.common import create_user_agent, save_json, save_csv


class BaseScraper(ABC):
    """
    全スクレイパーの基底クラス
    """
    
    def __init__(self, delay=1.0, timeout=30):
        self.delay = delay
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': create_user_agent()
        })
        self.logger = logging.getLogger(self.__class__.__name__)
    
    def get_page(self, url, **kwargs):
        """
        ページを取得
        """
        try:
            self.logger.info(f"Fetching: {url}")
            response = self.session.get(url, timeout=self.timeout, **kwargs)
            response.raise_for_status()
            
            if self.delay > 0:
                time.sleep(self.delay)
            
            return response
        except Exception as e:
            self.logger.error(f"Error fetching {url}: {e}")
            raise
    
    @abstractmethod
    def scrape(self):
        """
        スクレイピング処理（サブクラスで実装）
        """
        pass
    
    def save_results(self, data, filename_prefix):
        """
        結果を保存
        """
        if not data:
            self.logger.warning("No data to save")
            return
        
        # JSON形式で保存
        json_file = save_json(data, f"{filename_prefix}.json")
        self.logger.info(f"Saved JSON: {json_file}")
        
        # CSV形式で保存
        csv_file = save_csv(data, f"{filename_prefix}.csv")
        self.logger.info(f"Saved CSV: {csv_file}")
        
        return json_file, csv_file