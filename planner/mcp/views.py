"""POST /api/mcp: the MCP endpoint, on the site's own address and inside the same Django app as the REST API."""

from urllib.parse import urlsplit

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from . import protocol


class McpView(APIView):
    """GET and DELETE answer 405, which tells a client that the server streams nothing and keeps no session."""

    parser_classes = [JSONParser]
    renderer_classes = [JSONRenderer]

    @extend_schema(exclude=True)
    def post(self, request):
        if not _from_this_site(request):
            return _refused(status.HTTP_403_FORBIDDEN, "Requests from other sites are not allowed.")
        version = request.headers.get("MCP-Protocol-Version", protocol.PROTOCOL_VERSIONS[0])
        if version not in protocol.PROTOCOL_VERSIONS:
            supported = ", ".join(protocol.PROTOCOL_VERSIONS)
            return _refused(status.HTTP_400_BAD_REQUEST, f"Unsupported protocol version. Supported: {supported}.")
        try:
            message = request.data
        except ParseError:
            return _refused(status.HTTP_400_BAD_REQUEST, "The body is not valid JSON.", protocol.PARSE_ERROR)
        answer = protocol.respond(message, request)
        return Response(status=status.HTTP_202_ACCEPTED) if answer is None else Response(answer)


def _refused(status_code: int, message: str, code: int = protocol.INVALID_REQUEST) -> Response:
    return Response(protocol.error_response(code, message), status=status_code)


def _from_this_site(request) -> bool:
    """A browser names the page's site in Origin, and MCP asks a server to refuse the sites it does not know.
    A client that is not a browser sends no Origin."""
    origin = request.headers.get("Origin")
    return origin is None or urlsplit(origin).netloc == request.get_host()
