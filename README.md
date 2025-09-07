# Scraping Train

このプロジェクトは、各種協会・組織のメンバー情報をスクレイピングするツール群です。

## 概要

現在対応している協会・組織：
- 一般社団法人日本コンタクトセンター協会（CCAJ）
- 日本メーリングサービス協会（JMSA）
- 株式会社グッドクロス

## プロジェクト構造

```
scraping-train/
├── src/                       # ソースコード
│   ├── scrapers/             # スクレイパー群
│   │   ├── __init__.py
│   │   ├── base_scraper.py   # ベーススクレイパークラス
│   │   ├── ccaj_scraper.py   # CCAJメンバー情報取得
│   │   ├── jmsa_scraper.py   # JMSAメンバー情報取得
│   │   ├── goodcross_scraper.py # GoodCross情報取得
│   │   ├── company_info_*.py # 企業詳細情報取得
│   │   └── ...
│   ├── utils/                # ユーティリティ
│   │   ├── __init__.py
│   │   └── common.py         # 共通機能
│   └── __init__.py
├── config/                   # 設定ファイル
│   ├── __init__.py
│   └── settings.py          # アプリケーション設定
├── data/                    # 元データ
├── output/                  # スクレイピング結果
├── tests/                   # テスト
├── requirements.txt         # 依存関係
├── pyproject.toml          # プロジェクト設定
└── .gitignore
```

## 主な機能

### ベース機能
- 共通のスクレイピング基盤クラス
- ログ管理・エラーハンドリング
- データ保存（JSON/CSV）
- リクエスト制御

### 対応サイト
- **CCAJ**: メンバー企業リスト、企業詳細情報
- **JMSA**: メンバー情報、企業詳細情報  
- **GoodCross**: 企業情報

## セットアップ

### 1. プロジェクトのクローン
```bash
git clone <repository-url>
cd scraping-train
```

### 2. 仮想環境の作成・有効化
```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# または
venv\Scripts\activate     # Windows
```

### 3. 依存関係のインストール
```bash
pip install -r requirements.txt
```

### 4. Playwrightブラウザのインストール（必要な場合）
```bash
playwright install
```

## 使用方法

### パッケージとしてインストール
```bash
pip install -e .
```

### 直接実行
```bash
# CCAJメンバー情報取得
python -m src.scrapers.ccaj_scraper

# JMSAメンバー情報取得
python -m src.scrapers.jmsa_scraper

# GoodCross情報取得
python -m src.scrapers.goodcross_scraper
```

### 設定のカスタマイズ
`config/settings.py`で各種設定を変更できます：
- リクエスト間隔
- タイムアウト設定
- 出力フォーマット
- ログレベル

## 開発

### テスト実行
```bash
pytest
```

### コードフォーマット
```bash
black src/
```

### 型チェック
```bash
mypy src/
```

## 注意事項

- スクレイピングを行う際は、対象サイトの利用規約とrobot.txtを確認してください
- リクエスト間隔を適切に設定し、サーバーに負荷をかけないよう配慮してください
- データの利用については適切な法的手続きを踏んでください

## 依存関係

- requests>=2.25.1
- beautifulsoup4>=4.9.3  
- pandas>=1.3.0
- lxml>=4.6.3
- playwright>=1.40.0

## ライセンス

MIT License - 詳細は`LICENSE`ファイルを参照してください。