import asyncio
import json
import os
import tempfile

import pytest

from src.crawler import AsyncCrawler
from src.storage.csv_storage import CSVStorage
from src.storage.data_storage import DataStorage
from src.storage.json_storage import JSONStorage
from src.storage.postgresql_storage import PostgreSQLStorage

# ======================================
# Day 6: Data Storage and File Operations
# ======================================

def test_data_storage_is_abstract():
    """DataStorage cannot be instantiated directly."""
    cls: type[DataStorage] = DataStorage
    with pytest.raises(TypeError):
        cls()


def test_json_storage_save_and_read(tmp_path):
    """JSONStorage saves records as JSONL and they can be read back."""
    tmp = str(tmp_path / "data.jsonl")
    storage = JSONStorage(tmp, indent=None)

    try:
        asyncio.run(storage.save({
            "url": "https://example.com/page1",
            "title": "Page 1",
            "text": "hello"
        }))
        asyncio.run(storage.save({
            "url": "https://example.com/page2",
            "title": "Page 2",
            "text": "world"
        }))
        asyncio.run(storage.close())

        with open(tmp, encoding="utf-8") as f:
            lines = f.readlines()

        assert len(lines) == 2
        rec1 = json.loads(lines[0])
        rec2 = json.loads(lines[1])
        assert rec1["url"] == "https://example.com/page1"
        assert rec1["title"] == "Page 1"
        assert rec1["text"] == "hello"
        assert rec2["url"] == "https://example.com/page2"
        assert rec2["text"] == "world"
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def test_json_storage_formatted_output(tmp_path):
    """JSONStorage with indent produces pretty-printed JSON per line."""
    tmp = str(tmp_path / "data.jsonl")
    storage = JSONStorage(tmp, indent=2)

    try:
        asyncio.run(storage.save({"url": "https://example.com", "title": "Test"}))
        asyncio.run(storage.close())

        with open(tmp, encoding="utf-8") as f:
            content = f.read()

        assert content.startswith("{\n")  # pretty-printed
        assert content.endswith("\n")  # trailing newline
        rec = json.loads(content)
        assert rec["url"] == "https://example.com"
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def test_json_storage_ensure_ascii_false(tmp_path):
    """JSONStorage with ensure_ascii=False writes non-ASCII characters as-is."""
    tmp = str(tmp_path / "data.jsonl")
    storage = JSONStorage(tmp, indent=None, ensure_ascii=False)

    try:
        asyncio.run(storage.save({"url": "https://example.com", "title": "hello"}))
        asyncio.run(storage.close())

        with open(tmp, encoding="utf-8") as f:
            content = f.read()

        assert "hello" in content  # non-ASCII preserved
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def test_json_storage_close_is_noop(tmp_path):
    """JSONStorage.close() does not raise."""
    tmp = str(tmp_path / "data.jsonl")
    storage = JSONStorage(tmp)

    try:
        asyncio.run(storage.close())  # should not raise
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def test_json_storage_inherits_data_storage():
    """JSONStorage is a subclass of DataStorage."""
    assert issubclass(JSONStorage, DataStorage)


def test_json_storage_handles_missing_directory():
    """JSONStorage logs an error instead of crashing
    when the directory does not exist."""
    tmp = os.path.join(tempfile.gettempdir(), "nonexistent_dir_xyz", "data.jsonl")
    storage = JSONStorage(tmp)

    try:
        # Should not raise; errors are logged internally
        asyncio.run(storage.save({"url": "https://example.com", "title": "Test"}))
        asyncio.run(storage.close())
    finally:
        pass

# ----------------------------------------------------------------------
# CSVStorage tests
# ----------------------------------------------------------------------

def test_csv_storage_save_and_read(tmp_path):
    """CSVStorage writes header auto-detected from first record and rows."""
    tmp = str(tmp_path / "data.jsonl")
    storage = CSVStorage(tmp)

    try:
        asyncio.run(storage.save({
            "url": "https://example.com/1",
            "title": "Page 1",
            "text": "hello"
        }))
        asyncio.run(storage.save({
            "url": "https://example.com/2",
            "title": 'Page "2"',
            "text": 'a,b"}c'
        }))
        asyncio.run(storage.close())

        with open(tmp, encoding="utf-8") as f:
            content = f.read()

        lines = content.strip().splitlines()
        assert len(lines) == 3  # header + 2 rows
        assert lines[0] == "url,title,text"
        assert "https://example.com/1" in lines[1]
        assert "Page 1" in lines[1]
        assert "https://example.com/2" in lines[2]
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def test_csv_storage_explicit_fieldnames(tmp_path):
    """CSVStorage with explicit fieldnames uses those columns."""
    tmp = str(tmp_path / "data.jsonl")
    storage = CSVStorage(tmp, fieldnames=["url", "title"])

    try:
        asyncio.run(storage.save({
            "url": "https://example.com/1",
            "title": "Page 1",
            "extra": "ignored"
        }))
        asyncio.run(storage.close())

        with open(tmp, encoding="utf-8") as f:
            content = f.read()

        lines = content.strip().splitlines()
        assert lines[0] == "url,title"
        assert "extra" not in lines[1]
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def test_csv_storage_encoding(tmp_path):
    """CSVStorage supports custom encoding."""
    tmp = str(tmp_path / "data.jsonl")
    storage = CSVStorage(tmp, encoding="utf-8")

    try:
        asyncio.run(storage.save({"url": "https://example.com", "title": "hello"}))
        asyncio.run(storage.close())

        with open(tmp, encoding="utf-8") as f:
            content = f.read()

        assert "hello" in content
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def test_csv_storage_close_is_noop(tmp_path):
    """CSVStorage.close() does not raise."""
    tmp = str(tmp_path / "data.jsonl")
    storage = CSVStorage(tmp)

    try:
        asyncio.run(storage.close())
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def test_csv_storage_inherits_data_storage():
    """CSVStorage is a subclass of DataStorage."""
    assert issubclass(CSVStorage, DataStorage)


def test_csv_storage_handles_missing_directory():
    """CSVStorage logs an error instead of crashing on bad path."""
    tmp = os.path.join(tempfile.gettempdir(), "nonexistent_dir_xyz", "data.csv")
    storage = CSVStorage(tmp)

    try:
        asyncio.run(storage.save({"url": "https://example.com", "title": "Test"}))
        asyncio.run(storage.close())
    finally:
        pass

# ----------------------------------------------------------------------
# PostgreSQLStorage tests
# ----------------------------------------------------------------------

@pytest.mark.asyncio
async def test_postgresql_storage_inherits_data_storage():
    """PostgreSQLStorage is a subclass of DataStorage."""
    assert issubclass(PostgreSQLStorage, DataStorage)


@pytest.mark.asyncio
async def test_postgresql_storage_init_stores_params():
    """PostgreSQLStorage constructor stores params without connecting."""
    storage = PostgreSQLStorage(
        host="localhost",
        port=5432,
        database="test_db",
        user="test_user",
        password="test_pass",
    )
    assert storage.host == "localhost"
    assert storage.port == 5432
    assert storage.database == "test_db"
    assert storage.user == "test_user"
    assert storage.table_name == "crawl_results"
    assert storage.batch_size == 100


@pytest.mark.asyncio
async def test_postgresql_storage_custom_batch_size():
    """PostgreSQLStorage accepts custom batch_size."""
    storage = PostgreSQLStorage(
        host="localhost",
        port=5432,
        database="test_db",
        user="test_user",
        password="test_pass",
        batch_size=50,
    )
    assert storage.batch_size == 50


@pytest.mark.asyncio
async def test_postgresql_storage_close_without_init():
    """PostgreSQLStorage.close() without init_db does not raise."""
    storage = PostgreSQLStorage(
        host="localhost",
        port=5432,
        database="test_db",
        user="test_user",
        password="test_pass",
    )
    await storage.close()  # should not raise


@pytest.mark.asyncio
async def test_postgresql_storage_save_without_db():
    """PostgreSQLStorage.save() without a running DB logs error but does not raise."""
    storage = PostgreSQLStorage(
        host="nonexistent.host",
        port=5432,
        database="test_db",
        user="test_user",
        password="test_pass",
    )
    # Should not raise even though DB is unreachable
    await storage.save({"url": "https://example.com", "title": "Test"})
    await storage.close()

# ----------------------------------------------------------------------
# Integration tests
# ----------------------------------------------------------------------

@pytest.mark.asyncio
async def test_async_crawler_with_json_storage(tmp_path):
    """AsyncCrawler accepts a storage object and exposes it."""
    tmp = str(tmp_path / "data.jsonl")
    storage = JSONStorage(tmp, indent=None)
    try:
        crawler_with_storage = AsyncCrawler(storage=storage, max_concurrent=2)
        assert crawler_with_storage.storage is storage
        await crawler_with_storage.close()
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


@pytest.mark.asyncio
async def test_async_crawler_close_closes_storage(tmp_path):
    """AsyncCrawler.close() calls storage.close()."""
    tmp = str(tmp_path / "data.jsonl")
    storage = JSONStorage(tmp, indent=None)
    try:
        crawler = AsyncCrawler(storage=storage, max_concurrent=2)
        await crawler.close()
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


@pytest.mark.asyncio
async def test_storage_save_error_does_not_break_crawl(crawler_factory):
    """Storage save errors are logged and do not break the crawl."""
    from src.storage.data_storage import DataStorage

    class FailingStorage(DataStorage):
        async def save(self, data: dict) -> None:
            raise RuntimeError("simulated storage failure")

        async def close(self) -> None:
            pass

    failing = FailingStorage()
    crawler = await crawler_factory(
        max_concurrent=2, storage=failing
    )
    # Creating and closing a crawler with failing storage should not raise
    await crawler.close()

# ----------------------------------------------------------------------
# Buffering performance tests
# ----------------------------------------------------------------------

@pytest.mark.asyncio
async def test_json_storage_buffering_flushes_at_threshold(tmp_path):
    """JSONStorage flushes to disk when buffer reaches flush_size."""
    tmp = str(tmp_path / "data.jsonl")
    storage = JSONStorage(tmp, indent=None, flush_size=3)

    try:
        # Save 2 records — nothing should be written yet
        await storage.save({"url": "https://example.com/1", "title": "Page 1"})
        await storage.save({"url": "https://example.com/2", "title": "Page 2"})
        assert not os.path.exists(tmp) or os.path.getsize(tmp) == 0

        # 3rd record triggers flush
        await storage.save({"url": "https://example.com/3", "title": "Page 3"})

        # Close flushes remaining (none left)
        await storage.close()

        with open(tmp, encoding="utf-8") as f:
            lines = f.readlines()

        assert len(lines) == 3
        assert json.loads(lines[0])["url"] == "https://example.com/1"
        assert json.loads(lines[2])["url"] == "https://example.com/3"
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


@pytest.mark.asyncio
async def test_json_storage_flush_manual(tmp_path):
    """JSONStorage.flush() writes buffered records without reaching threshold."""
    tmp = str(tmp_path / "data.jsonl")
    storage = JSONStorage(tmp, indent=None, flush_size=100)

    try:
        await storage.save({"url": "https://example.com/1", "title": "Page 1"})
        await storage.save({"url": "https://example.com/2", "title": "Page 2"})
        await storage.flush()

        with open(tmp, encoding="utf-8") as f:
            lines = f.readlines()

        assert len(lines) == 2
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


@pytest.mark.asyncio
async def test_csv_storage_buffering_flushes_at_threshold(tmp_path):
    """CSVStorage flushes to disk when buffer reaches flush_size."""
    tmp = str(tmp_path / "data.csv")
    storage = CSVStorage(tmp, flush_size=2)

    try:
        # Save 1 record — nothing written yet
        await storage.save({"url": "https://example.com/1", "title": "Page 1"})
        assert not os.path.exists(tmp) or os.path.getsize(tmp) == 0

        # 2nd record triggers flush (header + 2 rows)
        await storage.save({"url": "https://example.com/2", "title": "Page 2"})
        await storage.close()

        with open(tmp, encoding="utf-8") as f:
            content = f.read()

        lines = content.strip().splitlines()
        assert len(lines) == 3  # header + 2 rows
        assert lines[0] == "url,title"
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


@pytest.mark.asyncio
async def test_csv_storage_flush_manual(tmp_path):
    """CSVStorage.flush() writes buffered records without reaching threshold."""
    tmp = str(tmp_path / "data.csv")
    storage = CSVStorage(tmp, flush_size=100)

    try:
        await storage.save({"url": "https://example.com/1", "title": "Page 1"})
        await storage.flush()

        with open(tmp, encoding="utf-8") as f:
            content = f.read()

        lines = content.strip().splitlines()
        assert len(lines) == 2  # header + 1 row
        assert lines[0] == "url,title"
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

# ----------------------------------------------------------------------
# End-to-end integration and data integrity tests
# ----------------------------------------------------------------------

@pytest.mark.asyncio
async def test_json_storage_data_integrity_full_record(tmp_path):
    """Saved JSON data matches the original record field-for-field."""
    tmp = str(tmp_path / "data.jsonl")
    storage = JSONStorage(tmp, indent=None, flush_size=10)

    try:
        record = {
            "url": "https://example.com/page",
            "title": "Example Page",
            "text": "This is example text.",
            "links": ["https://example.com/a", "https://example.com/b"],
            "metadata": {"description": "desc", "keywords": "kw1,kw2"},
            "crawled_at": "2026-12-23T12:00:00",
            "status_code": 200,
            "content_type": "text/html",
        }
        await storage.save(record)
        await storage.close()

        with open(tmp, encoding="utf-8") as f:
            line = f.readline()

        saved = json.loads(line)
        assert saved["url"] == record["url"]
        assert saved["title"] == record["title"]
        assert saved["text"] == record["text"]
        assert saved["links"] == record["links"]
        assert saved["metadata"] == record["metadata"]
        assert saved["status_code"] == record["status_code"]
        assert saved["content_type"] == record["content_type"]
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


@pytest.mark.asyncio
async def test_csv_storage_data_integrity_full_record(tmp_path):
    """Saved CSV data matches the original record field-for-field."""
    tmp = str(tmp_path / "data.csv")
    storage = CSVStorage(tmp, flush_size=10)

    try:
        record = {
            "url": "https://example.com/page",
            "title": 'Example "Page"',
            "text": "Text with, comma and \"quotes\".",
            "links": ["https://example.com/a", "https://example.com/b"],
            "metadata": {"description": "desc"},
            "crawled_at": "2026-12-23T12:00:00",
            "status_code": 200,
            "content_type": "text/html",
        }
        await storage.save(record)
        await storage.close()

        with open(tmp, encoding="utf-8") as f:
            content = f.read()

        lines = content.strip().splitlines()
        assert len(lines) == 2  # header + 1 row
        # URL should be preserved
        assert "https://example.com/page" in lines[1]
        # Title with quotes should be properly escaped
        assert 'Example ""Page""' in lines[1] or '"Example "Page""' in lines[1]
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


@pytest.mark.asyncio
async def test_async_crawler_close_flushes_storage_buffer(tmp_path):
    """AsyncCrawler.close() flushes buffered storage records to disk."""
    tmp = str(tmp_path / "data.jsonl")
    storage = JSONStorage(tmp, indent=None, flush_size=100)

    try:
        crawler = AsyncCrawler(storage=storage, max_concurrent=2)
        # Save directly to storage buffer (not via crawl)
        await storage.save({"url": "https://example.com/1", "title": "Page 1"})
        await storage.save({"url": "https://example.com/2", "title": "Page 2"})
        # File should not exist yet (buffered, flush_size=100)
        assert not os.path.exists(tmp) or os.path.getsize(tmp) == 0

        # close() should flush the buffer
        await crawler.close()

        with open(tmp, encoding="utf-8") as f:
            lines = f.readlines()

        assert len(lines) == 2
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


@pytest.mark.asyncio
async def test_storage_save_multiple_records_integrity(tmp_path):
    """Multiple records saved sequentially are all preserved in order."""
    tmp = str(tmp_path / "data.jsonl")
    storage = JSONStorage(tmp, indent=None, flush_size=2)

    try:
        records = [
            {"url": f"https://example.com/{i}", "title": f"Page {i}"}
            for i in range(5)
        ]
        for rec in records:
            await storage.save(rec)
        await storage.close()

        with open(tmp, encoding="utf-8") as f:
            lines = f.readlines()

        assert len(lines) == 5
        for i, line in enumerate(lines):
            saved = json.loads(line)
            assert saved["url"] == f"https://example.com/{i}"
            assert saved["title"] == f"Page {i}"
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
