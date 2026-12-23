# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx==0.29.0", "keyring==25.7.0"]
# ///
"""Use one short-lived Soft Skills operator session."""

import argparse
import getpass
import json
import re
import sys
import warnings
from html.parser import HTMLParser

import httpx
from keyring.errors import KeyringError

ORIGINS = {
    "stage": "https://stg.unicheck.ai",
    "unicheck-prod": "https://app.unicheck.ai",
    "skillscreen-prod": "https://app.skillscreen.ru",
}
API = "/api/soft-skills/v1"
LOGIN = "/auth/providers/login/"
ACCOUNT = "operator"
REVISION = r"items/(?:skill|skeleton|scenario|prompt)/[a-z0-9_-]+(?:/[a-z0-9_-]+)*/revisions"
READ = rf"state|(?:items|skills)(?:\?expectedSeq=[0-9]+)?|revisions/[0-9a-f-]+|{REVISION}"
READ += r"|agent-tests(?:/examples|/[0-9a-f-]+)?|tries(?:\?summary=true|/[0-9a-f-]+(?:/case)?)"
PREVIEWS = ("drafts/review", "drafts/preview", "agent-tests/preview")


def vault():
    if sys.platform == "darwin":
        from keyring.backends.macOS import Keyring
    elif sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring as Keyring
    else:
        from keyring.backends.SecretService import Keyring
    return Keyring()


def setup(origin):
    if not sys.stdin.isatty():
        sys.exit("Run setup in your own interactive terminal.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        login = getpass.getpass(f"{origin} login (hidden): ").strip()
        password = getpass.getpass("Password (hidden): ")
    if not login or not password:
        sys.exit("Both fields are required.")
    vault().set_password(origin + API, ACCOUNT, json.dumps([login, password]))
    print(f"Credentials saved for {origin}.")


class LoginFields(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.fields = {}
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        item = dict(attrs)
        if tag == "input" and item.get("type") == "hidden" and item.get("name"):
            self.fields[item["name"]] = item.get("value", "")


def follow(client, response):
    # Only follow same-origin GETs. Never replay a credential POST on a 307/308.
    for _ in range(8):
        if not response.is_redirect or response.url.path == API + "/auth/callback":
            return response
        target = response.next_request
        if (
            target is None
            or target.method != "GET"
            or target.url.scheme != "https"
            or target.url.netloc != client.base_url.netloc
            or target.url.userinfo
        ):
            sys.exit("Unexpected sign-in redirect.")
        response = client.get(target.url)
    sys.exit("Too many redirects.")


def sign_in(client, origin, login, password):
    page = follow(client, client.get(API + "/auth/login"))
    if page.status_code != 200 or page.url.raw_path.split(b"?")[0] != LOGIN.encode():
        sys.exit("Unexpected login page.")
    fields = LoginFields(page.text).fields
    if not fields.get("csrfmiddlewaretoken") or not fields.get("next"):
        sys.exit("Unexpected login form.")
    response = client.post(
        page.url,
        headers={"Origin": origin, "Referer": str(page.url)},
        data={
            "login": login,
            "password": password,
            "csrfmiddlewaretoken": fields["csrfmiddlewaretoken"],
            "next": fields["next"],
        },
    )
    follow(client, response)
    session = client.get(API + "/auth/session")
    csrf = session.headers.get("X-CSRFToken")
    if session.status_code != 200 or not csrf:
        sys.exit("Sign-in failed. Check the account and sign-in requirements.")
    client.headers.update({"Origin": origin, "X-CSRFToken": csrf})


def operator(client, route, body=None):
    path = API + "/operator/" + route
    result = client.get(path) if body is None else client.post(path, json=body)
    if not result.is_success:
        sys.exit(f"Operator request failed (HTTP {result.status_code}). Check state before retrying.")
    return result.json()


def scenarios(client, query, fields):
    seq = operator(client, "state")["seq"]
    items = operator(client, f"items?expectedSeq={seq}")
    cards = {}
    for item in items:
        if item["kind"] != "scenario" or query.casefold() not in item["key"].casefold():
            continue
        versions = {}
        cards[item["key"]] = versions
        published = item["publishedRevisionId"]
        for label, rid in (("published", published), ("draft", item["headRevisionId"])):
            if (label == "published" and rid is None) or (label == "draft" and rid == published):
                continue
            if not isinstance(rid, str) or not re.fullmatch("[0-9a-f-]+", rid):
                sys.exit("Invalid revision ID.")
            revision = operator(client, "revisions/" + rid)
            body = revision["body"]
            if fields:
                body = {lang: {k: v for k, v in data.items() if k in fields} for lang, data in body.items()}
            versions[label] = {"id": rid, "version": revision["version"], "body": body}
    return {"seq": seq, "scenarios": cards}


def request(client, method, route, body=None, fields=None):
    if method == "get":
        allowed = re.fullmatch(READ, route)
    elif method == "scenarios":
        allowed = True
    else:
        if not isinstance(body, dict):
            sys.exit("Expected a JSON object on stdin.")
        allowed = (
            (method == "preview" and route in PREVIEWS)
            or (method == "save" and (re.fullmatch(REVISION, route) or route == "agent-tests/examples"))
            or (
                method == "run"
                and route in ("agent-tests", "tries")
                and body.get("confirm") is True
                and isinstance(body.get("requestKey"), str)
                and body["requestKey"].strip()
            )
        )
    if not allowed:
        sys.exit("Unsupported operator route or missing run confirmation and request key.")
    origin = str(client.base_url).rstrip("/")
    if origin not in ORIGINS.values():
        sys.exit("Unknown cabinet.")
    saved = vault().get_password(origin + API, ACCOUNT)
    if not saved:
        sys.exit(f"No saved account for {origin}. Run setup once for this target.")
    sign_in(client, origin, *json.loads(saved))
    try:
        if method == "scenarios":
            return scenarios(client, route or "", fields)
        if method == "get":
            return operator(client, route)
        if route == "tries":
            # The try API has no confirm field and returns a private access link on creation.
            result = operator(client, route, {k: v for k, v in body.items() if k != "confirm"})
            return {"id": result["id"], "status": result["status"]}
        return operator(client, route, body)
    finally:
        try:
            client.post(API + "/auth/logout").raise_for_status()
        except httpx.HTTPError:
            print("Logout not confirmed.", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=ORIGINS)
    parser.add_argument("command", choices=["setup", "forget", "scenarios", "get", "preview", "save", "run"])
    parser.add_argument("route", nargs="?")
    parser.add_argument("--fields", nargs="+", help="Only return these scenario fields in each language")
    args = parser.parse_args()
    if args.fields and args.command != "scenarios":
        parser.error("--fields only applies to scenarios")
    origin = ORIGINS[args.target]
    if args.command in ("setup", "forget"):
        if args.route:
            parser.error("No arguments allowed for setup or forget.")
        if args.command == "setup":
            setup(origin)
        else:
            vault().delete_password(origin + API, ACCOUNT)
            print(f"Credentials removed for {origin}.")
        return
    if not args.route and args.command != "scenarios":
        parser.error("Provide a relative operator route.")
    body = None if args.command in ("get", "scenarios") else json.load(sys.stdin)
    with httpx.Client(base_url=origin, timeout=30, trust_env=False) as client:
        print(json.dumps(request(client, args.command, args.route, body, args.fields), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ImportError, KeyringError, getpass.GetPassWarning):
        sys.exit("System credential store or hidden input unavailable.")
    except httpx.HTTPError:
        sys.exit("Network request failed. Check connectivity and saved versions before retrying.")
    except (ValueError, OSError, EOFError, KeyError):
        sys.exit("Could not complete the request. Check the target and saved versions before retrying.")
