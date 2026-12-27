"""Turns drafts from the page into Discord messages, and existing messages back into drafts.

A post is an embed (title, text, color, image). Messages the bot wrote as plain text stay plain text when edited.
"""
import base64
import binascii
import re
from typing import Any, Callable, NamedTuple, Optional
from urllib.parse import urlparse

from discord_api import is_discord_file

TITLE_LIMIT = 256
BODY_LIMIT = 4096
PLAIN_LIMIT = 2000
IMAGE_LIMIT = 10 * 1024 * 1024  # what Discord takes on a server without boosts
MAX_COLOR = 0xFFFFFF
KEEP = "keep"
COMPONENTS_V2 = 1 << 15
LABEL_CHARS = 80
EMBED_KEYS = ("title", "description", "url", "timestamp", "color", "fields")
NESTED_KEYS = {"image": ("url",), "thumbnail": ("url",), "author": ("name", "url", "icon_url"),
               "footer": ("text", "icon_url")}
FILE_SLOTS = (("image", "url"), ("thumbnail", "url"), ("author", "icon_url"), ("footer", "icon_url"))
SILENT = {"parse": []}
NUMBERED = re.compile(r"^\d+-")  # the prefix an earlier edit gave the file


class DraftError(ValueError):
    """A message for the person at the screen: says what to fix."""


class Draft(NamedTuple):
    title: str
    body: str
    color: Optional[int]  # None keeps the color of an edited post
    image: Any  # KEEP, None (no image) or (filename, bytes, content type)


def parse_draft(raw: Any) -> Draft:
    if not isinstance(raw, dict):
        raise DraftError("The post arrived empty.")
    title, body, color = raw.get("title", ""), raw.get("body", ""), raw.get("color")
    if not isinstance(title, str) or not isinstance(body, str):
        raise DraftError("Title and text must be text.")
    if color is not None and (type(color) is not int or not 0 <= color <= MAX_COLOR):
        raise DraftError("The color is not valid.")
    image = raw.get("image")
    return Draft(title.strip(), body.strip(), color, KEEP if image == KEEP else _uploaded(image))


def new_message(draft: Draft) -> tuple:
    """(message body, files) for a new post."""
    if draft.image == KEEP:
        raise DraftError("A new post has no image to keep.")
    _check_embed(draft)
    return _with_files([_apply(draft, {})], 0, draft.image, [], None)


def edited_message(draft: Draft, message: dict, download: Callable) -> tuple:
    """(message body, files) for an edit. Discord drops images that are not sent again, so kept ones are re-uploaded."""
    if not is_editable(message):
        raise DraftError("Discord does not allow editing this kind of message.")
    embeds = _rich_embeds(message)
    if not embeds:
        return _plain_edit(draft), ()
    main = _main_index(embeds)
    if draft.image != KEEP or not embeds[main].get("image"):
        _check_embed(draft)
    else:
        _check_lengths(draft)
    cleaned = [_apply(draft, embed) if index == main else embed for index, embed in enumerate(map(_clean, embeds))]
    return _with_files(cleaned, main, draft.image, message.get("attachments") or [], download)


def is_editable(message: dict) -> bool:
    return not message.get("poll") and not (message.get("flags") or 0) & COMPONENTS_V2


def summary(message: dict) -> dict:
    """One line in the list of posts."""
    view = editor_view(message)
    text = view["title"] or view["body"]
    label = text.strip().partition("\n")[0][:LABEL_CHARS]
    return {"id": message["id"], "label": label, "date": message.get("timestamp", ""),
            "has_image": bool(view["image_url"]), "editable": is_editable(message)}


def editor_view(message: dict) -> dict:
    embeds = _rich_embeds(message)
    if not embeds:
        return {"id": message["id"], "style": "plain", "title": "", "body": message.get("content") or "",
                "color": None, "image_url": None}
    embed = embeds[_main_index(embeds)]
    return {"id": message["id"], "style": "embed", "title": embed.get("title") or "",
            "body": embed.get("description") or "", "color": embed.get("color"),
            "image_url": (embed.get("image") or {}).get("url")}


def file_name(url: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", urlparse(url).path.rpartition("/")[2]) or "image"


def content_type(name: str) -> str:
    suffix = name.rpartition(".")[2].lower()
    return {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp",
            "gif": "image/gif"}.get(suffix, "application/octet-stream")


def _plain_edit(draft: Draft) -> dict:
    if not draft.body:
        raise DraftError("Please enter a text.")
    if len(draft.body) > PLAIN_LIMIT:
        raise DraftError(f"The text is too long (at most {PLAIN_LIMIT} characters for a plain message).")
    if draft.title or draft.image != KEEP:
        raise DraftError("This is a plain text message: only its text can be edited.")
    return {"content": draft.body, "allowed_mentions": SILENT}


def _check_embed(draft: Draft) -> None:
    has_image = draft.image is not None and draft.image != KEEP
    if not (draft.title or draft.body or has_image):
        raise DraftError("Please enter a title or a text, or add an image.")
    _check_lengths(draft)


def _check_lengths(draft: Draft) -> None:
    if len(draft.title) > TITLE_LIMIT:
        raise DraftError(f"The title is too long (at most {TITLE_LIMIT} characters).")
    if len(draft.body) > BODY_LIMIT:
        raise DraftError(f"The text is too long (at most {BODY_LIMIT} characters).")


def _rich_embeds(message: dict) -> list:
    """Link previews are embeds too, but Discord adds them by itself."""
    return [embed for embed in message.get("embeds") or [] if embed.get("type", "rich") == "rich"]


def _main_index(embeds: list) -> int:
    """A post may start with a banner embed that holds only an image; the text is in the next one."""
    return next((i for i, embed in enumerate(embeds) if embed.get("title") or embed.get("description")), 0)


def _clean(embed: dict) -> dict:
    """Only what Discord accepts back; its replies also carry proxy addresses and sizes."""
    nested = {key: {name: embed[key][name] for name in names if embed[key].get(name)}
              for key, names in NESTED_KEYS.items() if embed.get(key)}
    return {**{key: embed[key] for key in EMBED_KEYS if embed.get(key) is not None}, **nested}


def _apply(draft: Draft, embed: dict) -> dict:
    replaced = ("title", "description") + (() if draft.image == KEEP else ("image",))
    kept = {key: value for key, value in embed.items() if key not in replaced}
    texts = {key: value for key, value in (("title", draft.title), ("description", draft.body)) if value}
    color = {} if draft.color is None else {"color": draft.color}
    return {**kept, **texts, **color}


def _with_files(embeds: list, main: int, image: Any, attachments: list, download: Optional[Callable]) -> tuple:
    files, result, reused = [], [], set()
    for index, embed in enumerate(embeds):
        for key, name in FILE_SLOTS:
            url = (embed.get(key) or {}).get(name)
            if not is_discord_file(url):
                continue
            original = file_name(url)
            reused.add(original)
            stored = f"{len(files)}-{NUMBERED.sub('', original)}"
            files.append((stored, download(url), content_type(original)))
            embed = {**embed, key: {**embed[key], name: f"attachment://{stored}"}}
        if index == main and image is not None and image != KEEP:
            stored = f"{len(files)}-{image[0]}"
            files.append((stored, *image[1:]))
            embed = {**embed, "image": {"url": f"attachment://{stored}"}}
        result.append(embed)
    others = [{"id": item["id"]} for item in attachments if item.get("filename") not in reused]
    uploads = [{"id": number, "filename": item[0]} for number, item in enumerate(files)]
    return {"embeds": result, "attachments": others + uploads, "allowed_mentions": SILENT}, tuple(files)


def _uploaded(value: Any) -> Optional[tuple]:
    if value is None:
        return None
    data = value.get("data") if isinstance(value, dict) else None
    try:
        raw = base64.b64decode(data, validate=True) if isinstance(data, str) else None
    except (binascii.Error, ValueError):
        raw = None
    if not raw:
        raise DraftError("The image did not arrive completely. Please attach it again.")
    if len(raw) > IMAGE_LIMIT:
        raise DraftError("The image is larger than 10 MB.")
    name = f"image{_image_suffix(raw)}"
    return name, raw, content_type(name)


def _image_suffix(raw: bytes) -> str:
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if raw.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if raw.startswith(b"GIF8"):
        return ".gif"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return ".webp"
    raise DraftError("Please use a PNG, JPG, GIF or WebP image.")
