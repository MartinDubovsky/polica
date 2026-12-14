"""Shelf photos: upload, straighten, shelf strips, spine boxes, the bookcase view,
the queue for Claude (MCP) and access control."""

import base64
import io
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from polica.media import straighten
from tests.conftest import Client, invite_and_register
from tests.test_browse import _post, _setup, _url
from tests.test_mcp import ToolFailed, connect

RED, BLUE, GREY = (200, 30, 30), (30, 30, 200), (128, 128, 128)
# The bookcase on the photo is a skewed quadrilateral: TL, TR, BR, BL.
CORNERS = [(0.2, 0.1), (0.8, 0.15), (0.85, 0.9), (0.15, 0.85)]


def _photo(width: int = 800, height: int = 600) -> bytes:
    """A grey photo with a "bookcase": its upper half red, its lower half blue."""
    img = Image.new("RGB", (width, height), GREY)
    draw = ImageDraw.Draw(img)
    tl, tr, br, bl = [(x * width, y * height) for x, y in CORNERS]

    def mid(p: tuple[float, float], q: tuple[float, float]) -> tuple[float, float]:
        return ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)

    draw.polygon([tl, tr, mid(tr, br), mid(tl, bl)], fill=RED)
    draw.polygon([mid(tl, bl), mid(tr, br), br, bl], fill=BLUE)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=95)
    return out.getvalue()


def _close(a: tuple[int, ...], b: tuple[int, int, int], tolerance: int = 40) -> bool:
    return all(abs(x - y) <= tolerance for x, y in zip(a[:3], b, strict=True))


def test_straighten_maps_the_corners_to_a_rectangle() -> None:
    img = Image.open(io.BytesIO(_photo())).convert("RGB")
    out = straighten(img, CORNERS)
    w, h = out.size
    assert 540 < w < 580
    assert 440 < h < 470
    inset = 8
    for x, y, colour in [
        (inset, inset, RED),
        (w - inset, inset, RED),
        (w - inset, h - inset, BLUE),
        (inset, h - inset, BLUE),
        (w // 2, h // 4, RED),
        (w // 2, 3 * h // 4, BLUE),
    ]:
        assert _close(out.getpixel((x, y)), colour), (x, y, out.getpixel((x, y)))


def _bookcase(c: Client, library: str) -> dict[str, Any]:
    data = _setup(c, library)
    shelf = data["shelf"]
    top = _post(c, library, "shelves", {"name": "Horná", "bookcase_id": shelf["bookcase_id"]})
    data["top"] = top
    data["bookcase_id"] = shelf["bookcase_id"]
    return data


def _upload(c: Client, library: str, bookcase_id: str, **form: Any) -> Any:
    return c.post(
        _url(library, "shelf-photos/upload"),
        files={"file": ("regal.jpg", _photo(), "image/jpeg")},
        data={"bookcase_id": bookcase_id, **form},
    )


def _prince_item(c: Client, library: str, shelf_id: str) -> dict[str, Any]:
    view = c.get(_url(library, f"bookcases/{_bookcase_of(c, library, shelf_id)}/view")).json()
    shelf = next(s for s in view["shelves"] if s["id"] == shelf_id)
    return shelf["items"][0]  # type: ignore[no-any-return]


def _bookcase_of(c: Client, library: str, shelf_id: str) -> str:
    return c.get(_url(library, f"shelves/{shelf_id}")).json()["bookcase_id"]  # type: ignore[no-any-return]


def test_photo_upload_straighten_strips_and_spines(admin: Client, library: str) -> None:
    data = _bookcase(admin, library)
    bookcase, shelf, top = data["bookcase_id"], data["shelf"], data["top"]

    r = _upload(admin, library, bookcase)
    assert r.status_code == 201, r.text
    photo = r.json()
    assert photo["status"] == "queued"
    assert photo["media_id"] == photo["original_id"]
    assert (photo["width"], photo["height"]) == (800, 600)  # kept at full size

    # straighten and balance: a new image, the original stays
    r = admin.post(
        _url(library, f"shelf-photos/{photo['id']}/straighten"),
        json={"corners": CORNERS, "enhanced": True, "version": photo["version"]},
    )
    assert r.status_code == 200, r.text
    photo = r.json()
    assert photo["media_id"] != photo["original_id"]
    assert photo["corners"] == [list(c) for c in CORNERS]
    assert 540 < photo["width"] < 580
    img = admin.get(_url(library, f"media/{photo['media_id']}?size=1600"))
    assert img.status_code == 200
    assert img.headers["content-type"] == "image/webp"
    assert admin.get(_url(library, f"media/{photo['media_id']}?size=200")).status_code == 200

    # stale version is refused
    r = admin.post(
        _url(library, f"shelf-photos/{photo['id']}/straighten"),
        json={"corners": None, "version": 1},
    )
    assert r.status_code == 409

    # shelf strips: only shelves of this bookcase, top above bottom
    r = admin.patch(
        _url(library, f"shelf-photos/{photo['id']}"),
        json={
            "version": photo["version"],
            "shelf_bounds": {top["id"]: [0.0, 0.5], shelf["id"]: [0.5, 1.0]},
        },
    )
    assert r.status_code == 200, r.text
    photo_version = r.json()["version"]
    other_case = _post(admin, library, "bookcases", {"name": "Iný", "room_id": data["room"]["id"]})
    foreign = _post(admin, library, "shelves", {"name": "Cudzia", "bookcase_id": other_case["id"]})
    for bounds in ({foreign["id"]: [0, 0.5]}, {shelf["id"]: [0.6, 0.2]}):
        r = admin.patch(
            _url(library, f"shelf-photos/{photo['id']}"),
            json={"version": photo_version, "shelf_bounds": bounds},
        )
        assert r.status_code == 422, r.text
    # corners only change together with the image
    r = admin.patch(
        _url(library, f"shelf-photos/{photo['id']}"),
        json={"version": photo_version, "corners": CORNERS},
    )
    assert r.status_code == 422

    # a spine box given relative to a shelf strip is stored relative to the photo
    item = _prince_item(admin, library, shelf["id"])
    r = admin.patch(
        _url(library, f"items/{item['item_id']}"),
        json={
            "version": item["version"],
            "spine_box": {
                "photo_id": photo["id"],
                "shelf_id": shelf["id"],
                "x": 0.1,
                "y": 0.0,
                "w": 0.05,
                "h": 1.0,
            },
        },
    )
    assert r.status_code == 200, r.text
    box = r.json()["spine_box"]
    assert box["x"] == 0.1
    assert box["w"] == 0.05
    assert box["y"] == 0.48
    assert box["h"] == 0.52
    assert box["shelf_id"] is None  # stored relative to the whole photo

    view = admin.get(_url(library, f"bookcases/{bookcase}/view")).json()
    assert view["name"] == "Biely regál"
    assert view["room"] == "Obývačka"
    assert [s["name"] for s in view["shelves"]] == ["Horná", "Tretia"]
    assert view["shelves"][1]["items"][0]["title"] == "Malý princ"
    assert view["shelves"][1]["items"][0]["authors"] == ["Antoine de Saint-Exupéry"]
    assert view["shelves"][1]["items"][0]["spine_box"]["y"] == 0.48
    assert view["display_photo_id"] == photo["id"]
    assert view["photos"][0]["shelf_bounds"][shelf["id"]] == [0.5, 1.0]

    # a photo of one shelf is queued but not shown as the bookcase photo
    r = _upload(admin, library, bookcase, shelf_id=shelf["id"], queue="false")
    assert r.status_code == 201
    assert r.json()["status"] == "none"
    view = admin.get(_url(library, f"bookcases/{bookcase}/view")).json()
    assert view["display_photo_id"] == photo["id"]
    assert len(view["photos"]) == 2

    tree = admin.get(_url(library, "locations")).json()
    case = tree["rooms"][0]["bookcases"][0]
    assert case["photo_media_id"] == photo["media_id"]
    assert case["queued_photos"] == 1
    assert tree["queued_photos"] == 1
    queue = admin.get(_url(library, "shelf-photos/queue")).json()
    assert [q["photo"]["id"] for q in queue] == [photo["id"]]
    assert queue[0]["bookcase"] == "Biely regál"

    # the shelf of a photo must be in its bookcase
    r = _upload(admin, library, bookcase, shelf_id=foreign["id"])
    assert r.status_code == 422
    # not an image
    r = admin.post(
        _url(library, "shelf-photos/upload"),
        files={"file": ("x.jpg", b"not an image", "image/jpeg")},
        data={"bookcase_id": bookcase},
    )
    assert r.status_code == 422

    # photos go to the trash with their (empty) bookcase and come back with it
    _upload(admin, library, other_case["id"])
    admin.delete(_url(library, f"shelves/{foreign['id']}"))
    r = admin.delete(_url(library, f"bookcases/{other_case['id']}"))
    assert r.status_code == 409
    assert r.json()["error"]["details"]["dependants"] == {"shelf_photo": 1}
    r = admin.delete(_url(library, f"bookcases/{other_case['id']}?cascade=true"))
    assert r.status_code == 204, r.text
    assert len(admin.get(_url(library, "shelf-photos?deleted=true")).json()["items"]) == 1
    tree = admin.get(_url(library, "locations")).json()
    assert tree["queued_photos"] == 1
    group = admin.get(_url(library, "history")).json()[0]["group_id"]
    assert admin.post(_url(library, f"history/{group}/revert")).status_code == 200
    assert admin.get(_url(library, "locations")).json()["queued_photos"] == 2


def test_photo_access(admin: Client, library: str, outsider: Client, client_factory: Any) -> None:
    data = _bookcase(admin, library)
    bookcase = data["bookcase_id"]
    photo = _upload(admin, library, bookcase).json()
    viewer = invite_and_register(admin, client_factory(), library, "viewer", "v@example.org")

    # a viewer sees the bookcase and its photos but cannot add or change them
    assert viewer.get(_url(library, f"bookcases/{bookcase}/view")).status_code == 200
    assert viewer.get(_url(library, f"media/{photo['media_id']}")).status_code == 200
    assert _upload(viewer, library, bookcase).status_code == 403
    r = viewer.post(
        _url(library, f"shelf-photos/{photo['id']}/straighten"),
        json={"corners": None, "enhanced": True, "version": photo["version"]},
    )
    assert r.status_code == 403

    # another library's member reaches nothing
    for url in (
        f"bookcases/{bookcase}/view",
        f"shelf-photos/{photo['id']}",
        f"media/{photo['media_id']}",
        "shelf-photos/queue",
    ):
        assert outsider.get(_url(library, url)).status_code in (403, 404), url
    assert _upload(outsider, library, bookcase).status_code in (403, 404)
    r = outsider.post(
        _url(library, f"shelf-photos/{photo['id']}/straighten"),
        json={"corners": None, "version": photo["version"]},
    )
    assert r.status_code in (403, 404)

    # the outsider's own library cannot use this library's bookcase or photo
    own = outsider.get("/api/v1/libraries").json()[0]["id"]
    assert _upload(outsider, own, bookcase).status_code == 404
    room = _post(outsider, own, "rooms", {"name": "Moja"})
    case = _post(outsider, own, "bookcases", {"name": "Môj", "room_id": room["id"]})
    shelf = _post(outsider, own, "shelves", {"name": "Moja", "bookcase_id": case["id"]})
    work = _post(outsider, own, "works", {"title": "Moja kniha"})
    edition = _post(outsider, own, "editions", {"format": "print_book", "work_ids": [work["id"]]})
    r = outsider.post(
        _url(own, "items"),
        json={
            "edition_id": edition["id"],
            "shelf_id": shelf["id"],
            "spine_box": {"photo_id": photo["id"], "x": 0, "y": 0, "w": 0.1, "h": 0.1},
        },
    )
    assert r.status_code == 422, r.text
    # nor point its photos at foreign images
    r = outsider.post(
        _url(own, "shelf-photos"),
        json={
            "bookcase_id": case["id"],
            "original_id": photo["original_id"],
            "media_id": photo["media_id"],
        },
    )
    assert r.status_code == 422, r.text


def _content(mcp: Any, tool: str, **args: Any) -> list[dict[str, Any]]:
    body = mcp.rpc("tools/call", {"name": tool, "arguments": args})
    result = body["result"]
    if result.get("isError"):
        raise ToolFailed(result["content"][0]["text"])
    return result["content"]  # type: ignore[no-any-return]


def test_mcp_shelf_photos(http: TestClient, admin: Client, library: str, outsider: Client) -> None:
    data = _bookcase(admin, library)
    bookcase, shelf = data["bookcase_id"], data["shelf"]
    photo = _upload(admin, library, bookcase).json()
    # a fresh photo without marked shelves can be read
    fresh = connect(http, admin, library)
    content = _content(fresh, "get_shelf_photo", photo_id=photo["id"])
    assert json.loads(content[0]["text"])["shelves"][0]["strip_on_photo"] is None
    assert fresh.call("list_shelf_photos")["photos"][0]["shelves_marked"] == []
    assert admin.get(_url(library, f"shelf-photos/{photo['id']}")).json()["shelf_bounds"] == {}
    photo = admin.post(
        _url(library, f"shelf-photos/{photo['id']}/straighten"),
        json={"corners": CORNERS, "version": photo["version"]},
    ).json()
    photo = admin.patch(
        _url(library, f"shelf-photos/{photo['id']}"),
        json={"version": photo["version"], "shelf_bounds": {shelf["id"]: [0.5, 1.0]}},
    ).json()

    mcp = connect(http, admin, library)
    prompts = mcp.rpc("prompts/list")["result"]["prompts"]
    assert "process_shelf_photos" in {p["name"] for p in prompts}
    queued = mcp.call("list_shelf_photos")["photos"]
    assert [p["photo_id"] for p in queued] == [photo["id"]]
    assert queued[0]["bookcase"] == "Biely regál"
    assert queued[0]["shelves_marked"] == [{"shelf_id": shelf["id"], "name": "Tretia"}]

    content = _content(mcp, "get_shelf_photo", photo_id=photo["id"])
    info = json.loads(content[0]["text"])
    assert content[1]["type"] == "image"
    assert content[1]["mimeType"] == "image/jpeg"
    whole = Image.open(io.BytesIO(base64.b64decode(content[1]["data"])))
    assert info["image_shows"] == "the whole photo"
    assert [s["name"] for s in info["shelves"]] == ["Horná", "Tretia"]
    assert info["shelves"][1]["copies_in_order"][0]["title"] == "Malý princ"

    content = _content(mcp, "get_shelf_photo", photo_id=photo["id"], shelf_id=shelf["id"])
    info = json.loads(content[0]["text"])
    strip = Image.open(io.BytesIO(base64.b64decode(content[1]["data"])))
    assert info["strip_of_photo"] == {"top": 0.48, "bottom": 1.0}
    assert strip.width == whole.width
    assert strip.height < whole.height * 0.6
    assert [s["name"] for s in info["shelves"]] == ["Tretia"]
    with pytest.raises(ToolFailed, match="strip"):
        _content(mcp, "get_shelf_photo", photo_id=photo["id"], shelf_id=data["top"]["id"])

    # Claude proposes the order with a spine box in the strip; nothing changes yet
    item = info["shelves"][0]["copies_in_order"][0]
    out = mcp.call(
        "propose_changes",
        title="Polica z fotky",
        changes=[
            {
                "op": "move",
                "entity": "item",
                "id": item["item_id"],
                "version": item["version"],
                "data": {
                    "shelf_id": shelf["id"],
                    "shelf_position": 0,
                    "spine_box": {
                        "photo_id": photo["id"],
                        "shelf_id": shelf["id"],
                        "x": 0.2,
                        "y": 0.1,
                        "w": 0.06,
                        "h": 0.8,
                    },
                },
                "confidence": 0.9,
            }
        ],
    )
    status = mcp.call(
        "set_shelf_photo_status",
        photo_id=photo["id"],
        status="done",
        change_set_id=out["change_set_id"],
    )
    assert status["status"] == "done"
    assert mcp.call("list_shelf_photos")["photos"] == []
    assert _prince_item(admin, library, shelf["id"])["spine_box"] is None

    ids = [c["change_id"] for c in out["changes"]]
    r = admin.post(_url(library, "proposals/approve"), json={"change_ids": ids})
    assert r.status_code == 200, r.text
    assert len(r.json()["applied"]) == 1
    box = _prince_item(admin, library, shelf["id"])["spine_box"]
    assert box["photo_id"] == photo["id"]
    assert (box["x"], box["w"]) == (0.2, 0.06)
    assert abs(box["y"] - (0.48 + 0.1 * 0.52)) < 0.001
    history = admin.get(_url(library, "history")).json()
    assert any(e["entity_type"] == "shelf_photo" and e["source"] == "mcp" for e in history)

    # a read-only connection cannot set the status; others' photos are unreachable
    reader = connect(http, admin, library, scopes=["library:read"])
    with pytest.raises(ToolFailed, match="only read"):
        reader.call("set_shelf_photo_status", photo_id=photo["id"], status="queued")
    own = outsider.get("/api/v1/libraries").json()[0]["id"]
    foreign = connect(http, outsider, own)
    assert foreign.call("list_shelf_photos")["photos"] == []
    for tool, args in (
        ("get_shelf_photo", {"photo_id": photo["id"]}),
        ("set_shelf_photo_status", {"photo_id": photo["id"], "status": "queued"}),
    ):
        with pytest.raises(ToolFailed, match="not_found"):
            _content(foreign, tool, **args)
