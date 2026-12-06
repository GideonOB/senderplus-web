from django.conf import settings
from django.core.files.uploadhandler import FileUploadHandler, StopUpload
from rest_framework.exceptions import APIException
from rest_framework.parsers import MultiPartParser


class PhotoPayloadTooLarge(APIException):
    status_code = 413
    default_detail = "The photo exceeds the upload limit. Choose a smaller image and try again."


class PhotoUploadLimit(FileUploadHandler):
    def __init__(self, request):
        super().__init__(request)
        self.received = 0
        self.exceeded = False

    def receive_data_chunk(self, raw_data, start):
        self.received += len(raw_data)
        if self.received > settings.MEDIA_MAX_INPUT_BYTES:
            self.exceeded = True
            raise StopUpload(connection_reset=True)
        return raw_data

    def file_complete(self, file_size):
        return None


class BoundedPhotoParser(MultiPartParser):
    def parse(self, stream, media_type=None, parser_context=None):
        request = parser_context["request"]
        content_length = request.META.get("CONTENT_LENGTH")
        if content_length and content_length.isdecimal() and int(content_length) > settings.MEDIA_MAX_INPUT_BYTES + 256 * 1024:
            raise PhotoPayloadTooLarge()
        limiter = PhotoUploadLimit(request)
        request.upload_handlers.insert(0, limiter)
        parsed = super().parse(stream, media_type, parser_context)
        if limiter.exceeded:
            for _, files in parsed.files.lists():
                for file in files:
                    file.close()
            raise PhotoPayloadTooLarge()
        return parsed
