"""Bounded downloads for public directory requests."""
from http.client import IncompleteRead
import time
from urllib.error import HTTPError, URLError


def read_complete(response, limit):
    # HTTPResponse.read(n) may quietly return fewer bytes than Content-Length
    # when a connection closes. Check the declared size before parsing any rows.
    expected = getattr(response, 'length', None)
    data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Directory download exceeds response budget')
    if isinstance(expected, int) and len(data) < expected:
        raise IncompleteRead(data, expected - len(data))
    return data


def download_directory(request, send, limit):
    for attempt in range(3):
        try:
            with send(request, timeout=60) as response:
                return read_complete(response, limit)
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
        except (URLError, TimeoutError, ConnectionError, IncompleteRead) as exc:
            if attempt == 2:
                if isinstance(exc, (ConnectionError, IncompleteRead)):
                    raise URLError(exc) from exc
                raise
        time.sleep(2 ** (attempt + 1))
