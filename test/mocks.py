import asyncio
from unittest.mock import AsyncMock, MagicMock


class _MockResponse:
    def __init__(
        self,
        text="<html>ok</html>",
        raise_for_status_side_effect=None,
        status=200,
    ):
        self.text = AsyncMock(return_value=text)
        self.raise_for_status = MagicMock(side_effect=raise_for_status_side_effect)
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None


class _MockGet:
    def __init__(self, response):
        self._response = response

    async def __aenter__(self):
        return self._response

    async def __aexit__(self, *args):
        return None


class _MockSession:
    def __init__(self, response):
        self._response = response

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    def get(self, url, **kwargs):
        return _MockGet(self._response)

    def request(self, method, url, **kwargs):
        return _MockGet(self._response)


class _MockSessionWithHeaders(_MockSession):
    def __init__(self, response):
        super().__init__(response)
        self.captured = []

    def get(self, url, **kwargs):
        self.captured.append(kwargs.get("headers", {}).get("User-Agent"))

        return super().get(url, **kwargs)

    def request(self, method, url, **kwargs):
        self.captured.append(kwargs.get("headers", {}).get("User-Agent"))
        return super().request(method, url, **kwargs)


class _MockGetTimeout(_MockGet):
    def __init__(self):
        super().__init__(None)

    async def __aenter__(self):
        raise asyncio.TimeoutError()

    async def __aexit__(self, *args):
        return None
