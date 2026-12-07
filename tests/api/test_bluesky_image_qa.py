"""Pulse API and real ATProto SDK, with a fully local HTTP transport."""

import base64
import json
import time

import jwt
from atproto import Request
from httpx import MockTransport, Response

from app import database, paths
from app.routes import media as media_routes
from app.social import bluesky

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGMQnRoJAAHGAQROK8QzAAAAAElFTkSuQmCC"
)
HANDLE = "pulse-fixture.bsky.social"
DID = "did:plc:aaaaaaaaaaaaaaaaaaaaaaaa"
BLOB = "bafkreibabalobzn6cd366uk6qymumu7frovfxvtkqsje57isxbgxqkaec6a"
URI = f"at://{DID}/app.bsky.feed.post/3nqa"
TEXT = "Teste sintético do Pulse, texto e imagem."


def test_bluesky_image_publication_wire_flow(client, db_session, user_headers, tmp_path, monkeypatch):
    token = jwt.encode({"sub": DID, "exp": int(time.time()) + 3600}, "x" * 32)
    calls = []

    def respond(request):
        name = request.url.path.rsplit("/", 1)[-1]
        calls.append(name)
        assert request.url.host == "bsky.social"
        assert request.extensions["timeout"]["read"] == 20.0
        if name == "com.atproto.server.createSession":
            body = json.loads(request.content)
            assert body["identifier"] == HANDLE
            assert body["password"] == "fake-app-password"
            return Response(200, json={"accessJwt": token, "refreshJwt": token, "handle": HANDLE, "did": DID})
        if name == "app.bsky.actor.getProfile":
            return Response(200, json={"handle": HANDLE, "did": DID})
        assert request.headers["authorization"] == f"Bearer {token}"
        if name == "com.atproto.repo.uploadBlob":
            assert request.content == PNG
            assert request.headers["content-type"] in ("*/*", "image/png", "application/octet-stream")
            return Response(200, json={"blob": {"$type": "blob", "ref": {"$link": BLOB},
                                                "mimeType": "image/png", "size": len(PNG)}})
        assert name == "com.atproto.repo.createRecord"
        body = json.loads(request.content)
        assert body["repo"] == DID
        assert body["collection"] == "app.bsky.feed.post"
        assert body["record"]["text"] == TEXT
        embed = body["record"]["embed"]
        assert embed["$type"] == "app.bsky.embed.images"
        assert len(embed["images"]) == 1
        assert embed["images"][0]["image"]["ref"] == {"$link": BLOB}
        return Response(200, json={"uri": URI, "cid": BLOB})

    def local_request(**kwargs):
        return Request(transport=MockTransport(respond), trust_env=False, **kwargs)

    monkeypatch.setattr(bluesky, "Request", local_request)
    monkeypatch.setattr(media_routes, "UPLOADS_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(paths, "storage_path", lambda relative: str(tmp_path / relative))
    monkeypatch.setattr(database, "save_post_to_markdown", lambda *args, **kwargs: None)
    media = client.post("/api/media/upload", files={"file": ("fixture.png", PNG, "image/png")},
                        headers=user_headers)
    assert media.status_code == 200, media.json()
    media_id = media.json()["id"]
    connected = client.post("/api/social-accounts", json={"platform": "bluesky", "account_handle": HANDLE,
                            "credentials": {"handle": HANDLE, "password": "fake-app-password"}},
                            headers=user_headers)
    assert connected.status_code == 200, connected.json()
    posted = client.post("/api/post-draft", json={"theme": "QA", "channel": "bluesky", "content": TEXT,
                         "media_id": media_id}, headers=user_headers)
    assert posted.status_code == 200, posted.json()
    assert posted.json()["uri"] == URI
    history = client.get("/api/history", headers=user_headers).json()
    assert len(history) == 1 and history[0]["uri"] == URI and history[0]["content"] == TEXT
    assert db_session.query(database.PostHistory).one().media_id == media_id
    assert calls == ["com.atproto.server.createSession", "app.bsky.actor.getProfile",
                     "com.atproto.server.createSession", "app.bsky.actor.getProfile",
                     "com.atproto.repo.uploadBlob", "com.atproto.repo.createRecord"]
