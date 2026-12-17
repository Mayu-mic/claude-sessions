# claude-sessions

[English README](README.md)

Claude Code の `/resume` が表示する 50 件を超えて、全セッションを検索・再開できる CLI ツール。

## 背景

Claude Code の `/resume`（`claude --resume`）はセッション一覧を最新 50 件までしか表示しない（ハードコード値）。セッション自体はディスク上にすべて残っているため、本ツールで直接読み取って 50 件制限を迂回する。

## インストール

```bash
# スクリプトを PATH の通った場所にコピー
cp claude-sessions ~/.local/bin/
chmod +x ~/.local/bin/claude-sessions

# resume サブコマンドには fzf が必要
brew install fzf  # macOS
```

**要件**: Python 3.10+（標準ライブラリのみ、外部パッケージ不要）

## 使い方

### セッション一覧

```bash
# 最新 100 件を表示
claude-sessions list

# プロジェクトで絞り込み（部分一致）
claude-sessions list --project data-portal

# 日付で絞り込み
claude-sessions list --after 2026-03-01

# 表示件数を変更
claude-sessions list --limit 200
```

### キーワード検索

```bash
# セッションの最初のプロンプトで検索（大文字小文字無視）
claude-sessions search "Lambda"
claude-sessions search "設計"
```

### セッション再開（fzf 連携）

```bash
# fzf でインタラクティブに選んで即 resume
claude-sessions resume

# キーワードで事前に絞り込み
claude-sessions resume "worktree"

# プロジェクト絞り込み + fzf
claude-sessions resume --project data-portal
```

`resume` はセッション元のディレクトリに自動で `cd` してから `claude -r` を実行する。

### パイプライン

出力は TSV（`日付 \t セッションID \t プロジェクト名 \t 最初のプロンプト`）なので、他のツールと組み合わせられる。

```bash
# 特定プロジェクトのセッション数を集計
claude-sessions list --limit 999 | awk -F'\t' '{print $3}' | sort | uniq -c | sort -rn
```

> **Note**: `claude -r` はカレントディレクトリのプロジェクトに紐づくセッションしか開けない。別プロジェクトのセッションを再開するには `resume` サブコマンドを使うこと（自動で `cd` してから `claude -r` を実行する）。

## データソース

2 つのソースからセッション情報を収集する。

| ソース | パス | 内容 |
|--------|------|------|
| session-meta | `~/.claude/usage-data/session-meta/*.json` | セッション ID、プロジェクト、開始時刻、最初のプロンプト |
| セッションログ（フォールバック） | `~/.claude/projects/*/*.jsonl` | meta がないセッションの情報を jsonl から直接抽出 |

session-meta が存在するセッションはそちらを優先し、meta がないセッション（古いバージョンで作られたもの等）は jsonl をパースして補完する。jsonl は最初のユーザーメッセージまでしか読まないため、ファイルサイズに関わらず高速。

## テスト

```bash
pip install pytest
pytest tests/
```

## ライセンス

MIT
