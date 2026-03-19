"""Tests for claude-sessions CLI tool."""

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

import importlib.machinery
import importlib.util


@pytest.fixture
def claude_sessions_module():
    """Import claude-sessions as a module (no file extension)."""
    file_path = Path(__file__).resolve().parent.parent / "claude-sessions"
    loader = importlib.machinery.SourceFileLoader("claude_sessions", str(file_path))
    spec = importlib.util.spec_from_loader("claude_sessions", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


@pytest.fixture
def tmp_claude_dir(tmp_path):
    """Create a temporary ~/.claude-like directory structure."""
    meta_dir = tmp_path / "usage-data" / "session-meta"
    meta_dir.mkdir(parents=True)

    projects_dir = tmp_path / "projects"
    projects_dir.mkdir(parents=True)

    return tmp_path


@pytest.fixture
def sample_meta(tmp_claude_dir):
    """Create sample session-meta JSON files."""
    meta_dir = tmp_claude_dir / "usage-data" / "session-meta"

    sessions = [
        {
            "session_id": "aaaaaaaa-1111-2222-3333-444444444444",
            "project_path": "/Users/ryo/work/data-portal",
            "start_time": "2026-03-19T01:00:00.000Z",
            "first_prompt": "/dp Lambda タイムアウトの設計を相談したい",
        },
        {
            "session_id": "bbbbbbbb-1111-2222-3333-444444444444",
            "project_path": "/Users/ryo/work/claude",
            "start_time": "2026-03-18T10:00:00.000Z",
            "first_prompt": "Slack通知の設計を相談したい",
        },
        {
            "session_id": "cccccccc-1111-2222-3333-444444444444",
            "project_path": "/Users/ryo/work/data-portal",
            "start_time": "2026-03-10T05:00:00.000Z",
            "first_prompt": "BigQueryのパーティション設計について",
        },
    ]

    for s in sessions:
        path = meta_dir / f"{s['session_id']}.json"
        path.write_text(json.dumps(s))

    return sessions


@pytest.fixture
def sample_jsonl(tmp_claude_dir):
    """Create sample jsonl files without corresponding meta (fallback test)."""
    project_dir = tmp_claude_dir / "projects" / "-Users-ryo-work-api-server"
    project_dir.mkdir(parents=True)

    session_id = "dddddddd-1111-2222-3333-444444444444"
    jsonl_path = project_dir / f"{session_id}.jsonl"

    records = [
        {
            "type": "progress",
            "timestamp": "2026-03-15T08:00:00.000Z",
            "cwd": "/Users/ryo/work/api-server",
            "sessionId": session_id,
        },
        {
            "type": "system",
            "message": {"role": "system", "content": "system prompt"},
            "timestamp": "2026-03-15T08:00:01.000Z",
            "sessionId": session_id,
        },
        {
            "type": "user",
            "message": {
                "role": "user",
                "content": [
                    {"type": "text", "text": "API エンドポイントのリファクタリング"}
                ],
            },
            "timestamp": "2026-03-15T08:00:02.000Z",
            "sessionId": session_id,
        },
        {
            "type": "assistant",
            "message": {"role": "assistant", "content": "了解"},
            "timestamp": "2026-03-15T08:00:03.000Z",
            "sessionId": session_id,
        },
    ]

    lines = [json.dumps(r, ensure_ascii=False) for r in records]
    jsonl_path.write_text("\n".join(lines))

    return session_id


class TestLoadMetaSessions:
    """session-meta JSON からセッション情報を読み取る"""

    def test_loads_all_meta_sessions(self, claude_sessions_module, tmp_claude_dir, sample_meta):
        sessions = claude_sessions_module.load_meta_sessions(tmp_claude_dir)
        assert len(sessions) == 3

    def test_meta_session_fields(self, claude_sessions_module, tmp_claude_dir, sample_meta):
        sessions = claude_sessions_module.load_meta_sessions(tmp_claude_dir)
        s = next(s for s in sessions if s["session_id"].startswith("aaaaaaaa"))
        assert s["project_path"] == "/Users/ryo/work/data-portal"
        assert s["start_time"] == "2026-03-19T01:00:00.000Z"
        assert "Lambda" in s["first_prompt"]

    def test_skips_corrupt_meta(self, claude_sessions_module, tmp_claude_dir, sample_meta):
        corrupt = tmp_claude_dir / "usage-data" / "session-meta" / "corrupt.json"
        corrupt.write_text("not json{{{")
        sessions = claude_sessions_module.load_meta_sessions(tmp_claude_dir)
        assert len(sessions) == 3  # corrupt file skipped


class TestLoadJsonlFallback:
    """jsonl から first user message を抽出する"""

    def test_extracts_first_user_message(self, claude_sessions_module, tmp_claude_dir, sample_jsonl):
        sessions = claude_sessions_module.load_jsonl_sessions(tmp_claude_dir)
        assert len(sessions) >= 1
        s = next(s for s in sessions if s["session_id"].startswith("dddddddd"))
        assert "API エンドポイント" in s["first_prompt"]

    def test_extracts_timestamp_from_progress(self, claude_sessions_module, tmp_claude_dir, sample_jsonl):
        sessions = claude_sessions_module.load_jsonl_sessions(tmp_claude_dir)
        s = next(s for s in sessions if s["session_id"].startswith("dddddddd"))
        assert s["start_time"].startswith("2026-03-15")

    def test_extracts_project_from_cwd(self, claude_sessions_module, tmp_claude_dir, sample_jsonl):
        sessions = claude_sessions_module.load_jsonl_sessions(tmp_claude_dir)
        s = next(s for s in sessions if s["session_id"].startswith("dddddddd"))
        assert "api-server" in s["project_path"]


class TestMergedSessions:
    """meta + jsonl のマージ"""

    def test_meta_takes_priority(self, claude_sessions_module, tmp_claude_dir, sample_meta, sample_jsonl):
        """meta にあるセッションは jsonl で上書きされない"""
        sessions = claude_sessions_module.load_all_sessions(tmp_claude_dir)
        assert len(sessions) == 4  # 3 meta + 1 jsonl-only

    def test_sorted_by_time_descending(self, claude_sessions_module, tmp_claude_dir, sample_meta, sample_jsonl):
        sessions = claude_sessions_module.load_all_sessions(tmp_claude_dir)
        times = [s["start_time"] for s in sessions]
        assert times == sorted(times, reverse=True)


class TestFilterProject:
    """--project フィルタ"""

    def test_filters_by_project_keyword(self, claude_sessions_module, tmp_claude_dir, sample_meta):
        sessions = claude_sessions_module.load_all_sessions(tmp_claude_dir)
        filtered = claude_sessions_module.filter_sessions(sessions, project="data-portal")
        assert len(filtered) == 2
        assert all("data-portal" in s["project_path"] for s in filtered)


class TestFilterAfter:
    """--after フィルタ"""

    def test_filters_by_date(self, claude_sessions_module, tmp_claude_dir, sample_meta):
        sessions = claude_sessions_module.load_all_sessions(tmp_claude_dir)
        filtered = claude_sessions_module.filter_sessions(sessions, after="2026-03-18")
        assert len(filtered) == 2  # 03-19 and 03-18


class TestFilterLimit:
    """--limit フィルタ"""

    def test_limits_results(self, claude_sessions_module, tmp_claude_dir, sample_meta):
        sessions = claude_sessions_module.load_all_sessions(tmp_claude_dir)
        filtered = claude_sessions_module.filter_sessions(sessions, limit=1)
        assert len(filtered) == 1


class TestSearch:
    """search コマンド"""

    def test_search_case_insensitive(self, claude_sessions_module, tmp_claude_dir, sample_meta):
        sessions = claude_sessions_module.load_all_sessions(tmp_claude_dir)
        results = claude_sessions_module.search_sessions(sessions, "lambda")
        assert len(results) == 1
        assert results[0]["session_id"].startswith("aaaaaaaa")

    def test_search_no_match(self, claude_sessions_module, tmp_claude_dir, sample_meta):
        sessions = claude_sessions_module.load_all_sessions(tmp_claude_dir)
        results = claude_sessions_module.search_sessions(sessions, "nonexistent_keyword_xyz")
        assert len(results) == 0


class TestFormatOutput:
    """TSV 出力フォーマット"""

    def test_tsv_format(self, claude_sessions_module):
        session = {
            "session_id": "aaaaaaaa-1111-2222-3333-444444444444",
            "project_path": "/Users/ryo/work/data-portal",
            "start_time": "2026-03-19T01:00:00.000Z",
            "first_prompt": "/dp Lambda タイムアウトの設計を相談したい",
        }
        line = claude_sessions_module.format_session(session)
        parts = line.split("\t")
        assert len(parts) == 4
        assert parts[0] == "2026-03-19"
        assert parts[1] == "aaaaaaaa"
        assert parts[2] == "data-portal"
        assert "Lambda" in parts[3]

    def test_truncates_long_prompt(self, claude_sessions_module):
        session = {
            "session_id": "aaaaaaaa-1111-2222-3333-444444444444",
            "project_path": "/Users/ryo/work/x",
            "start_time": "2026-03-19T01:00:00.000Z",
            "first_prompt": "a" * 200,
        }
        line = claude_sessions_module.format_session(session)
        prompt_part = line.split("\t")[3]
        assert len(prompt_part) <= 83  # 80 + "..."


class TestResumeInteractive:
    """resume コマンド"""

    def test_exits_when_no_sessions(self, claude_sessions_module):
        with pytest.raises(SystemExit) as exc_info:
            claude_sessions_module.resume_interactive([])
        assert exc_info.value.code == 1

    def test_exits_when_fzf_not_found(self, claude_sessions_module, sample_meta):
        sessions = [{"session_id": "aaa", "project_path": "/x", "start_time": "", "first_prompt": "test"}]
        with patch("shutil.which", return_value=None):
            with pytest.raises(SystemExit) as exc_info:
                claude_sessions_module.resume_interactive(sessions)
            assert exc_info.value.code == 1

    def test_exits_cleanly_on_fzf_cancel(self, claude_sessions_module):
        sessions = [{"session_id": "aaaaaaaa-1111", "project_path": "/x", "start_time": "", "first_prompt": "test"}]
        mock_result = MagicMock()
        mock_result.returncode = 130  # fzf cancelled
        with patch("shutil.which", return_value="/usr/bin/fzf"), \
             patch("subprocess.run", return_value=mock_result):
            with pytest.raises(SystemExit) as exc_info:
                claude_sessions_module.resume_interactive(sessions)
            assert exc_info.value.code == 0

    def test_calls_claude_with_full_session_id(self, claude_sessions_module, tmp_path):
        full_id = "aaaaaaaa-1111-2222-3333-444444444444"
        project_dir = str(tmp_path / "myproject")
        os.makedirs(project_dir)
        sessions = [{"session_id": full_id, "project_path": project_dir, "start_time": "2026-03-19", "first_prompt": "test"}]
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_result.stdout = f"2026-03-19\taaaaaaaa\tmyproject\ttest\n"
        with patch("shutil.which", return_value="/usr/bin/fzf"), \
             patch("subprocess.run", return_value=mock_result), \
             patch("os.execvp") as mock_exec:
            claude_sessions_module.resume_interactive(sessions)
            assert os.getcwd() == project_dir
            mock_exec.assert_called_once_with("claude", ["claude", "-r", full_id])

    def test_chdir_to_project_path(self, claude_sessions_module, tmp_path):
        """resume 時にセッション元のディレクトリに cd する"""
        full_id = "eeeeeeee-1111-2222-3333-444444444444"
        project_dir = str(tmp_path / "other-project")
        os.makedirs(project_dir)
        sessions = [{"session_id": full_id, "project_path": project_dir, "start_time": "2026-03-19", "first_prompt": "test"}]
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_result.stdout = f"2026-03-19\teeeeeeee\tother-project\ttest\n"
        with patch("shutil.which", return_value="/usr/bin/fzf"), \
             patch("subprocess.run", return_value=mock_result), \
             patch("os.execvp"):
            claude_sessions_module.resume_interactive(sessions)
            assert os.getcwd() == project_dir

    def test_warns_when_project_dir_missing(self, claude_sessions_module, capsys):
        full_id = "ffffffff-1111-2222-3333-444444444444"
        sessions = [{"session_id": full_id, "project_path": "/nonexistent/path", "start_time": "2026-03-19", "first_prompt": "test"}]
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_result.stdout = f"2026-03-19\tffffffff\tpath\ttest\n"
        with patch("shutil.which", return_value="/usr/bin/fzf"), \
             patch("subprocess.run", return_value=mock_result), \
             patch("os.execvp"):
            claude_sessions_module.resume_interactive(sessions)
            captured = capsys.readouterr()
            assert "does not exist" in captured.err
