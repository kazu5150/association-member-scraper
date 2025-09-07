"""
共通ユーティリティモジュール
"""
import os
import json
import csv
import logging
from datetime import datetime
from pathlib import Path


def setup_logging(log_level=logging.INFO, log_file=None):
    """
    ログ設定を行う
    """
    log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    
    if log_file:
        logging.basicConfig(
            level=log_level,
            format=log_format,
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler()
            ]
        )
    else:
        logging.basicConfig(level=log_level, format=log_format)


def get_project_root():
    """
    プロジェクトルートディレクトリを取得
    """
    return Path(__file__).parent.parent.parent


def get_data_dir():
    """
    データディレクトリパスを取得
    """
    return get_project_root() / "data"


def get_output_dir():
    """
    出力ディレクトリパスを取得
    """
    return get_project_root() / "output"


def save_json(data, filename, output_dir=None):
    """
    JSONファイルに保存
    """
    if output_dir is None:
        output_dir = get_output_dir()
    
    output_dir = Path(output_dir)
    output_dir.mkdir(exist_ok=True)
    
    filepath = output_dir / filename
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    return filepath


def save_csv(data, filename, output_dir=None):
    """
    CSVファイルに保存
    """
    if output_dir is None:
        output_dir = get_output_dir()
    
    output_dir = Path(output_dir)
    output_dir.mkdir(exist_ok=True)
    
    filepath = output_dir / filename
    
    if data:
        fieldnames = data[0].keys()
        with open(filepath, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(data)
    
    return filepath


def get_timestamp():
    """
    現在のタイムスタンプを取得
    """
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def create_user_agent():
    """
    共通のUser-Agentヘッダーを作成
    """
    return 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'