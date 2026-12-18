"""The control panel's pages, from two places that answer the same requests.

``Panel`` asks ovos-control-panel over its HTTP API (``docs/for-other-uis.md`` in ovos-control-panel): the menu, a
page described by a ``controlpanel.json`` (already checked and translated by the panel), and the requests a page makes::

    GET  /api/cp/<id>/page?lang=da          the page and its strings
    POST /api/cp/<id>/query    {ref, params} a status's or a list's answer
    POST /api/cp/<id>/act      {ref, key}    a button (act-open for one marked "privileged": false)
    POST /api/cp/<id>/options  {ref, field}  a select's options_from
    GET  /api/cp/<id>/form?ref=b1.form       a form's values
    POST /api/cp/<id>/form     {ref, values} saves it

``LocalScreen`` answers the same requests for this screen's own page (``controlpanel.json`` in this package), so the
Screen page works with no panel at all. Both are plain blocking calls; the settings view runs them in a thread.
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from importlib import resources

TIMEOUT = 15   # the panel waits ten seconds for a skill; a little more for the way there


class PanelError(Exception):
    """A request the panel refused: its HTTP status (0 when it could not be reached) and its ``detail``."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status

    @property
    def locked(self) -> bool:
        """It needs the access token."""
        return self.status in (401, 403)


class Panel:
    def __init__(self, base: str, token: str = None, opener=urllib.request.urlopen):
        self.base = base.rstrip("/") + "/"
        self.token = token          # kept only here, in memory
        self.open = opener

    def url(self, path: str) -> str:
        return self.base + path.lstrip("/")

    def request(self, path: str, body=None):
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = None
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        try:
            with self.open(urllib.request.Request(self.url(path), data, headers), timeout=TIMEOUT) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read()).get("detail")
            except Exception:  # noqa: BLE001 - no JSON in a refusal: its reason says enough
                detail = None
            raise PanelError(e.code, detail if isinstance(detail, str) else e.reason or str(e.code)) from None
        except (urllib.error.URLError, OSError) as e:
            raise PanelError(0, f"the control panel can't be reached ({getattr(e, 'reason', e)})") from None
        return json.loads(raw) if raw.strip() else {}

    def cp(self, page_id: str, path: str) -> str:
        return f"api/cp/{urllib.parse.quote(page_id)}{path}"

    # ---- the menu ----

    def nav(self) -> dict:
        """The groups and the pages in the panel's order, and which of them are described (and so drawn here)."""
        described = {p["id"] for p in self.request("api/pages").get("pages", []) if p.get("described")}
        try:
            nav = self.request("api/nav")
        except PanelError as e:
            if e.status != 404:
                raise
            # older panels: the menu every page of the panel carries
            with self.open(urllib.request.Request(self.url(""), headers=self.auth()), timeout=TIMEOUT) as r:
                html = r.read().decode("utf-8", "replace")
            start = html.find('id="ovos-nav"')
            if start < 0:
                raise PanelError(404, "the control panel has no menu") from None
            start = html.find(">", start) + 1
            nav = json.loads(html[start:html.find("</script>", start)])
        for page in nav.get("pages", []):
            page["described"] = page["id"] in described
        return nav

    def auth(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def strings(self, lang: str) -> dict:
        """The panel's own words (common.*, nav.*) in a language; nothing when it has none."""
        try:
            return self.request(f"static/i18n/{lang.lower().replace('_', '-').split('-')[0]}.json")
        except PanelError:
            return {}

    # ---- a described page ----

    def page(self, page_id: str, lang: str) -> dict:
        return self.request(self.cp(page_id, f"/page?lang={urllib.parse.quote(lang)}"))

    def query(self, page_id: str, ref: str, params: dict) -> dict:
        return self.request(self.cp(page_id, "/query"), {"ref": ref, "params": params})

    def act(self, page_id: str, ref: str, key=None, value=None, privileged: bool = True) -> dict:
        body = {"ref": ref, "key": key}
        if value is not None:
            body["value"] = value
        return self.request(self.cp(page_id, "/act" if privileged else "/act-open"), body)

    def options(self, page_id: str, ref: str, field: str) -> dict:
        return self.request(self.cp(page_id, "/options"), {"ref": ref, "field": field})

    def form(self, page_id: str, ref: str) -> dict:
        return self.request(self.cp(page_id, f"/form?ref={urllib.parse.quote(ref)}"))

    def save(self, page_id: str, ref: str, values: dict) -> dict:
        return self.request(self.cp(page_id, "/form"), {"ref": ref, "values": values})


class LocalScreen:
    """This screen's own page, read from the package and answered here: the same shapes as the panel gives."""

    ID = "screen"

    def __init__(self, get, change):
        self.get, self.change = get, change   # App.screen_settings and App.change_settings
        self.token = None

    def page(self, page_id: str, lang: str) -> dict:
        here = resources.files(__package__)
        raw = json.loads(here.joinpath("controlpanel.json").read_text("utf-8"))
        strings = {}
        for code in ("en", lang.lower().replace("_", "-").split("-")[0]):
            for folder in here.joinpath("locale").iterdir():
                if folder.name.lower().replace("_", "-").split("-")[0] == code:
                    strings.update(json.loads(folder.joinpath("controlpanel.json").read_text("utf-8")))
        # the refs the panel gives: b<n> for a block, b<n>.form for its form, b<n>.a<m> for its buttons
        blocks = []
        for n, block in enumerate(raw["blocks"]):
            block = {**block, "ref": f"b{n}"}
            for m, action in enumerate(block.get("actions") or []):
                action["ref"] = f"b{n}.a{m}"
            blocks.append(block)
        return {"lang": lang, "page": {"id": raw["id"], "title": raw["title"], "blocks": blocks}, "strings": strings}

    def form(self, page_id: str, ref: str) -> dict:
        return {"values": {k: v for k, v in self.get().items() if k != "faces"}}

    def options(self, page_id: str, ref: str, field: str) -> dict:
        return self.get()

    def save(self, page_id: str, ref: str, values: dict) -> dict:
        return self.change(values)

    def query(self, page_id: str, ref: str, params: dict) -> dict:
        return self.get()

    def act(self, page_id: str, ref: str, key=None, value=None, privileged: bool = True) -> dict:
        return {}
