import json
from pathlib import Path

from django.contrib.staticfiles import finders
from django.http import FileResponse, Http404, HttpRequest, JsonResponse
from django.views.decorators.http import require_GET

PWA_STATIC_FILES = {
    "manifest.en.webmanifest": ("pwa/manifest.en.webmanifest", "application/manifest+json"),
    "manifest.ru.webmanifest": ("pwa/manifest.ru.webmanifest", "application/manifest+json"),
    "sw.js": ("pwa/sw.js", "application/javascript"),
}

OLD_PWA_HOST = "umu.vstu.ru"
NEW_PWA_HOST = "schedule.vstu.ru"
OLD_PWA_ID = f"https://{OLD_PWA_HOST}/schedule/"
NEW_PWA_ID = f"https://{NEW_PWA_HOST}/"


def _hostname(request: HttpRequest) -> str:
    return request.get_host().partition(":")[0].lower().rstrip(".")


@require_GET
def pwa_static_file(request: HttpRequest, filename: str) -> FileResponse | JsonResponse:
    static_path, content_type = PWA_STATIC_FILES.get(filename, (None, None))
    if static_path is None or content_type is None:
        raise Http404("PWA file not found")

    resolved_path = finders.find(static_path)
    if not resolved_path:
        raise Http404("PWA file not found")

    if filename.endswith(".webmanifest"):
        manifest: dict[str, object] = json.loads(Path(resolved_path).read_text(encoding="utf-8"))
        host = _hostname(request)
        if host == OLD_PWA_HOST:
            # Keep the identity derived from the original start_url before the move to /.
            manifest["id"] = "/schedule/"
            manifest["migrate_to"] = {
                "id": NEW_PWA_ID,
                "install_url": f"https://{NEW_PWA_HOST}/",
            }
        elif host == NEW_PWA_HOST:
            manifest["migrate_from"] = [{"id": OLD_PWA_ID}]
        return JsonResponse(manifest, content_type=content_type)

    response = FileResponse(open(resolved_path, "rb"), content_type=content_type)  # noqa: SIM115
    if filename == "sw.js":
        response["Service-Worker-Allowed"] = "/"

    return response


@require_GET
def pwa_origin_association(request: HttpRequest) -> JsonResponse:
    association = (
        {NEW_PWA_ID: {"allow_migration": True}} if _hostname(request) == OLD_PWA_HOST else {}
    )
    return JsonResponse(association)
