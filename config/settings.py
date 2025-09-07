"""
アプリケーション設定
"""
import os
from pathlib import Path

# プロジェクトルート
PROJECT_ROOT = Path(__file__).parent.parent

# ディレクトリパス
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"
LOGS_DIR = PROJECT_ROOT / "logs"

# スクレイピング設定
DEFAULT_DELAY = 1.0  # リクエスト間隔（秒）
DEFAULT_TIMEOUT = 30  # タイムアウト（秒）

# ログ設定
LOG_LEVEL = "INFO"
LOG_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'

# User-Agent
USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'

# 対象サイトURL
CCAJ_MEMBER_LIST_URL = "https://ccaj.or.jp/profile/list.html"
JMSA_MEMBER_LIST_URL = "https://www.jmsa.or.jp/member/"

# 出力ファイル名のデフォルト
DEFAULT_OUTPUT_FORMATS = ['json', 'csv']