import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

crawler_logger = logging.getLogger("crawler")
parser_logger = logging.getLogger("html_parser")
error_logger = logging.getLogger("crawler.errors")
