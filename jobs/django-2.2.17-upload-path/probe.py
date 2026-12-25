import io

import setuptools  # noqa: F401 - provides distutils, which this Django release imports
from django.conf import settings

if not settings.configured:  # the official test run brings its own
    settings.configure(MEDIA_ROOT="/tmp/media", DEFAULT_CHARSET="utf-8")

from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import UploadedFile
from django.core.files.uploadhandler import MemoryFileUploadHandler
from django.db.models import FileField
from django.http.multipartparser import MultiPartParser
from django.utils.text import get_valid_filename


class Store(FileSystemStorage):
    """Never touches the disk: reports the name that would have been written."""

    def exists(self, name):
        return False

    def _save(self, name, content):
        return name


def multipart(name):
    body = ('--b\r\nContent-Disposition: form-data; name="f"; filename="%s"\r\n'
            "Content-Type: text/plain\r\n\r\nhi\r\n--b--\r\n" % name).encode()
    meta = {"CONTENT_TYPE": "multipart/form-data; boundary=b", "CONTENT_LENGTH": str(len(body))}
    _, files = MultiPartParser(meta, io.BytesIO(body), [MemoryFileUploadHandler()], "utf-8").parse()
    return [f.name for f in files.getlist("f")]


def attempt(fn):
    try:
        return {"ok": fn()}
    except Exception as e:  # noqa: BLE001 - a refusal is a result
        return {"raise": type(e).__name__}


def run(x):
    name, store = x["name"], Store()
    return {
        "valid": attempt(lambda: str(get_valid_filename(name))),
        "uploaded": attempt(lambda: UploadedFile(name=name).name),
        "multipart": attempt(lambda: multipart(name)),
        "generate": attempt(lambda: store.generate_filename(name)),
        "field": attempt(lambda: FileField(upload_to="up", storage=store).generate_filename(None, name)),
        "save": attempt(lambda: store.save(name, ContentFile(b"hi"))),
    }
