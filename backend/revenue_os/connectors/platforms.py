"""Official API connectors. TikTok, LinkedIn and Shopee are assisted: their publishing or seller APIs need
partner review that an individual app does not have by default (see docs/INTEGRATIONS.md)."""

from __future__ import annotations

import httpx

from .base import REGISTRY, Ambiguous, Connector, NotSupported, Post, Rejected, http, ok

GRAPH = "https://graph.facebook.com/v23.0"
CHUNK = 8 * 1024 * 1024


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _commit(send) -> dict:
    """The one request that makes a post public. A lost answer is ambiguous, never 'failed'."""
    try:
        r = send()
    except (httpx.ConnectError, httpx.ConnectTimeout) as e:
        raise Rejected(f"could not reach the platform: {e}") from e
    except httpx.TransportError as e:
        raise Ambiguous(f"no answer after sending: {type(e).__name__}") from e
    if r.status_code >= 500:
        raise Ambiguous(f"HTTP {r.status_code} after sending")
    return ok(r)


class YouTube(Connector):
    platform = "youtube"
    API = "https://www.googleapis.com/youtube/v3"

    def _channel(self, secrets, key, part):
        with http() as c:
            items = ok(c.get(f"{self.API}/channels", params={"part": part, "mine": "true"},
                             headers=_auth(self.access(secrets, key)))).get("items", [])
        if not items:
            raise Rejected("this login has no YouTube channel")
        return items[0]

    def identity(self, secrets, account, key):
        ch = self._channel(secrets, key, "snippet")
        return {"id": ch["id"], "name": ch["snippet"]["title"]}

    def account_metrics(self, secrets, account, key):
        ch = self._channel(secrets, key, "statistics")
        if ch["id"] != account.platform_account_id:
            raise Rejected("connected to a different channel")
        st = ch["statistics"]
        return {"followers": None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0)),
                "views": int(st.get("viewCount", 0))}

    def content_metrics(self, secrets, account, key, external_id):
        with http() as c:
            items = ok(c.get(f"{self.API}/videos", params={"part": "statistics", "id": external_id},
                             headers=_auth(self.access(secrets, key)))).get("items", [])
        if not items:
            raise Rejected("video not found")
        st = items[0]["statistics"]
        return {"views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                "comments": int(st.get("commentCount", 0))}

    def publish(self, secrets, account, key, post: Post):
        if not post.video:
            raise Rejected("a video file is required")
        token, size = self.access(secrets, key), post.video.stat().st_size
        body = {"snippet": {"title": post.title[:100], "description": post.caption[:4900], "tags": post.tags[:30],
                            "defaultLanguage": post.language},
                "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
        with http() as c:
            r = c.post("https://www.googleapis.com/upload/youtube/v3/videos",
                       params={"uploadType": "resumable", "part": "snippet,status"}, json=body,
                       headers={**_auth(token), "X-Upload-Content-Length": str(size),
                                "X-Upload-Content-Type": "video/mp4"})
            ok(r)
            session = r.headers["location"]
            sent = 0
            with open(post.video, "rb") as f:
                while True:
                    data = f.read(CHUNK)
                    last = sent + len(data) >= size
                    headers = {**_auth(token), "Content-Range": f"bytes {sent}-{sent + len(data) - 1}/{size}"}
                    if last:
                        done = _commit(lambda d=data, h=headers: c.put(session, content=d, headers=h))
                        return {"id": done["id"], "url": f"https://www.youtube.com/watch?v={done['id']}",
                                "visibility": done.get("status", {}).get("privacyStatus")}
                    r = c.put(session, content=data, headers=headers)
                    if r.status_code != 308:
                        ok(r)
                        raise Rejected(f"unexpected upload answer {r.status_code}")
                    sent += len(data)


class Facebook(Connector):
    platform = "facebook"

    def identity(self, secrets, account, key):
        with http() as c:
            d = ok(c.get(f"{GRAPH}/me", params={"fields": "id,name"}, headers=_auth(self.access(secrets, key))))
        return {"id": d["id"], "name": d["name"]}

    def account_metrics(self, secrets, account, key):
        with http() as c:
            d = ok(c.get(f"{GRAPH}/{account.platform_account_id}", params={"fields": "followers_count"},
                         headers=_auth(self.access(secrets, key))))
        return {"followers": d.get("followers_count")}

    def content_metrics(self, secrets, account, key, external_id):
        with http() as c:
            d = ok(c.get(f"{GRAPH}/{external_id}",
                         params={"fields": "likes.summary(true).limit(0),comments.summary(true).limit(0),views"},
                         headers=_auth(self.access(secrets, key))))
        out = {"likes": d.get("likes", {}).get("summary", {}).get("total_count", 0),
               "comments": d.get("comments", {}).get("summary", {}).get("total_count", 0)}
        if "views" in d:
            out["views"] = d["views"]
        return out

    def publish(self, secrets, account, key, post: Post):
        head, page = _auth(self.access(secrets, key)), account.platform_account_id
        with http() as c:
            if post.video:
                with open(post.video, "rb") as f:
                    d = _commit(lambda: c.post(f"https://graph-video.facebook.com/v23.0/{page}/videos", headers=head,
                                               data={"title": post.title, "description": post.caption},
                                               files={"source": (post.video.name, f, "video/mp4")}))
            elif post.image:
                with open(post.image, "rb") as f:
                    d = _commit(lambda: c.post(f"{GRAPH}/{page}/photos", headers=head, data={"message": post.caption},
                                               files={"source": (post.image.name, f)}))
            else:
                d = _commit(lambda: c.post(f"{GRAPH}/{page}/feed", headers=head, data={"message": post.caption}))
        pid = d.get("post_id") or d["id"]
        return {"id": pid, "url": f"https://www.facebook.com/{pid}"}


class Instagram(Connector):
    """Reading works through the Graph API. Publishing needs media on a public URL, which a local-only
    application does not have, so Instagram publishing is assisted."""

    platform = "instagram"

    def _get(self, secrets, account, key, node, fields):
        with http() as c:
            return ok(c.get(f"{GRAPH}/{node}", params={"fields": fields}, headers=_auth(self.access(secrets, key))))

    def identity(self, secrets, account, key):
        d = self._get(secrets, account, key, account.platform_account_id, "id,username")
        return {"id": d["id"], "name": d["username"]}

    def account_metrics(self, secrets, account, key):
        return {"followers": self._get(secrets, account, key, account.platform_account_id,
                                       "followers_count").get("followers_count")}

    def content_metrics(self, secrets, account, key, external_id):
        d = self._get(secrets, account, key, external_id, "like_count,comments_count")
        return {"likes": d.get("like_count", 0), "comments": d.get("comments_count", 0)}


class Pinterest(Connector):
    platform = "pinterest"
    API = "https://api.pinterest.com/v5"

    def identity(self, secrets, account, key):
        with http() as c:
            d = ok(c.get(f"{self.API}/user_account", headers=_auth(self.access(secrets, key))))
        # Either form may have been registered; compare on whichever the owner entered.
        ident = d["username"] if account.platform_account_id == d["username"] else str(d.get("id", d["username"]))
        return {"id": ident, "name": d["username"]}

    def account_metrics(self, secrets, account, key):
        with http() as c:
            d = ok(c.get(f"{self.API}/user_account", headers=_auth(self.access(secrets, key))))
        return {"followers": d.get("follower_count"), "views": d.get("monthly_views")}

    def publish(self, secrets, account, key, post: Post):
        import base64

        board = (account.strategy or {}).get("board_id")
        if not board:
            raise Rejected("set a Pinterest board ID in the account strategy first")
        if not post.image:
            raise NotSupported("video pins use the assisted workflow")
        kind = "image/png" if post.image.suffix.lower() == ".png" else "image/jpeg"
        body = {"board_id": board, "title": post.title[:100], "description": post.caption[:500],
                "media_source": {"source_type": "image_base64", "content_type": kind,
                                 "data": base64.b64encode(post.image.read_bytes()).decode()}}
        with http() as c:
            d = _commit(lambda: c.post(f"{self.API}/pins", json=body, headers=_auth(self.access(secrets, key))))
        return {"id": d["id"], "url": f"https://www.pinterest.com/pin/{d['id']}/"}


for _c in (YouTube(), Facebook(), Instagram(), Pinterest()):
    REGISTRY[_c.platform] = _c

CAN_PUBLISH = {"youtube", "facebook", "pinterest"}
