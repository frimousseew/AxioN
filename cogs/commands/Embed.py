import discord
from discord import ui
from discord.ext import commands
import os
import re
import json
from utils.Tools import *


# ── Storage ───────────────────────────────────────────────────────────────────

def _get_embed_db_path():
    path = os.path.join("jsondb", "embeds.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path

def _get_dropdown_db_path():
    path = os.path.join("jsondb", "dropdown_embeds.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path

def _read_json(path):
    try:
        with open(path, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def _write_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

def save_embed_message(guild_id, channel_id, message_id, author_id):
    data = _read_json(_get_embed_db_path())
    gk = str(guild_id)
    data.setdefault("guilds", {}).setdefault(gk, [])
    if any(e["message_id"] == message_id for e in data["guilds"][gk]):
        return
    data["guilds"][gk].append({
        "message_id": message_id,
        "channel_id": channel_id,
        "created_by": author_id,
        "created_at": discord.utils.utcnow().isoformat(),
    })
    _write_json(_get_embed_db_path(), data)

def save_dropdown_responses(guild_id, message_id, dropdown_responses):
    data = _read_json(_get_dropdown_db_path())
    gk = str(guild_id)
    data.setdefault("guilds", {}).setdefault(gk, {})
    data["guilds"][gk][str(message_id)] = dropdown_responses
    _write_json(_get_dropdown_db_path(), data)

def get_dropdown_responses(guild_id, message_id):
    data = _read_json(_get_dropdown_db_path())
    return data.get("guilds", {}).get(str(guild_id), {}).get(str(message_id), {})

def list_embed_messages(guild_id):
    return _read_json(_get_embed_db_path()).get("guilds", {}).get(str(guild_id), [])

def get_embed_entry(guild_id, message_id):
    return next(
        (e for e in list_embed_messages(guild_id) if e["message_id"] == message_id),
        None,
    )

def delete_embed_entry(guild_id, message_id):
    data = _read_json(_get_embed_db_path())
    gk = str(guild_id)
    if gk not in data.get("guilds", {}):
        return False
    entries = data["guilds"][gk]
    updated = [e for e in entries if e["message_id"] != message_id]
    if len(updated) == len(entries):
        return False
    data["guilds"][gk] = updated
    _write_json(_get_embed_db_path(), data)
    dd = _read_json(_get_dropdown_db_path())
    if gk in dd.get("guilds", {}):
        dd["guilds"][gk].pop(str(message_id), None)
        _write_json(_get_dropdown_db_path(), dd)
    return True


# ── Shared embed data dict ────────────────────────────────────────────────────

def _default_embed_data() -> dict:
    return {
        "title":        "Embed Title",
        "description":  "Use the buttons below to customize.",
        "color":        0x2F3136,
        "author_name":  None,
        "author_icon":  None,
        "footer_text":  None,
        "footer_icon":  None,
        "thumbnail":    None,
        "image":        None,
        "timestamp":    None,
        "fields":       [],
    }

def _ed_to_discord_embed(ed: dict) -> discord.Embed:
    """Convert the internal data dict to a real discord.Embed."""
    from datetime import datetime
    emb = discord.Embed(
        title=ed.get("title"),
        description=ed.get("description"),
        color=ed.get("color") or 0x2F3136,
    )
    if ed.get("author_name"):
        emb.set_author(name=ed["author_name"], icon_url=ed.get("author_icon"))
    if ed.get("footer_text"):
        emb.set_footer(text=ed["footer_text"], icon_url=ed.get("footer_icon"))
    if ed.get("thumbnail"):
        emb.set_thumbnail(url=ed["thumbnail"])
    if ed.get("image"):
        emb.set_image(url=ed["image"])
    if ed.get("timestamp"):
        try:
            emb.timestamp = datetime.fromisoformat(ed["timestamp"])
        except Exception:
            pass
    for f in ed.get("fields", []):
        emb.add_field(name=f["name"], value=f["value"], inline=f.get("inline", False))
    return emb


# ── Container V2 render helpers ───────────────────────────────────────────────

def _render_into(container: ui.Container, ed: dict,
                 buttons: list, dropdowns: list, dd_responses: dict) -> None:
    lines = []
    if ed.get("author_name"):
        lines.append(f"**{ed['author_name']}**")
    if ed.get("title"):
        lines.append(f"## {ed['title']}")
    if ed.get("description"):
        lines.append(ed["description"])
    for f in ed.get("fields", []):
        lines.append(f"**{f['name']}**\n{f['value']}")
    if ed.get("footer_text"):
        lines.append(f"\n-# {ed['footer_text']}")
    main_text = "\n".join(lines) if lines else "_ _"

    if ed.get("thumbnail"):
        section = ui.Section(accessory=ui.Thumbnail(media=ed["thumbnail"]))
        section.add_item(ui.TextDisplay(main_text))
        container.add_item(section)
    else:
        container.add_item(ui.TextDisplay(main_text))

    if ed.get("image"):
        gallery = ui.MediaGallery()
        gallery.add_item(media=ed["image"])
        container.add_item(gallery)

    if buttons or dropdowns:
        container.add_item(ui.Separator())

    if buttons:
        container.add_item(ui.ActionRow(*[
            ui.Button(label=b["label"][:80], url=b["url"], style=discord.ButtonStyle.link)
            for b in buttons[:5]
        ]))

    if dropdowns:
        dd   = dropdowns[0]
        opts = dd.get("options", [])
        if opts:
            responses = dict(dd_responses)
            select_options = [
                discord.SelectOption(
                    label=o["label"][:100],
                    value=o["value"][:100],
                    description=o.get("description") or None,
                )
                for o in opts[:25]
            ]

            class _DDSelect(ui.Select):
                def __init__(self):
                    super().__init__(
                        placeholder=dd.get("placeholder", "Choose an option..."),
                        min_values=dd.get("min_values", 1),
                        max_values=dd.get("max_values", 1),
                        options=select_options,
                    )
                async def callback(self, interaction: discord.Interaction):
                    val = self.values[0] if self.values else None
                    if val and val in responses:
                        resp_lv = _build_response_layoutview(responses[val])
                        await interaction.response.send_message(view=resp_lv, ephemeral=True)
                    else:
                        await interaction.response.send_message(
                            f"You selected: `{', '.join(self.values)}`", ephemeral=True)

            container.add_item(ui.ActionRow(_DDSelect()))


def _build_sent_layoutview(ed, buttons, dropdowns, dd_responses):
    lv = ui.LayoutView(timeout=None)
    c  = ui.Container(accent_color=ed.get("color") or 0x2F3136)
    _render_into(c, ed, buttons, dropdowns, dd_responses)
    lv.add_item(c)
    return lv


def _build_response_layoutview(rd: dict) -> ui.LayoutView:
    lv = ui.LayoutView(timeout=None)
    c  = ui.Container(accent_color=rd.get("color") or 0x2F3136)
    lines = []
    if rd.get("author_name"):  lines.append(f"**{rd['author_name']}**")
    if rd.get("title"):        lines.append(f"## {rd['title']}")
    if rd.get("description"):  lines.append(rd["description"])
    if rd.get("footer_text"):  lines.append(f"\n-# {rd['footer_text']}")
    main_text = "\n".join(lines) if lines else "_ _"
    if rd.get("thumbnail"):
        sec = ui.Section(accessory=ui.Thumbnail(media=rd["thumbnail"]))
        sec.add_item(ui.TextDisplay(main_text))
        c.add_item(sec)
    else:
        c.add_item(ui.TextDisplay(main_text))
    if rd.get("image"):
        gallery = ui.MediaGallery()
        gallery.add_item(media=rd["image"])
        c.add_item(gallery)
    lv.add_item(c)
    return lv


# ── Shared modals (used by both builders) ─────────────────────────────────────

class _TitleModal(ui.Modal):
    def __init__(self, view):
        super().__init__(title="Edit Title")
        self._v = view
        self._field = ui.TextInput(label="Title", placeholder="Embed title...",
            max_length=256, required=False, default=view._ed.get("title") or None)
        self.add_item(self._field)
    async def on_submit(self, interaction):
        self._v._ed["title"] = self._field.value or None
        self._v._rebuild()
        await interaction.response.edit_message(view=self._v)

class _DescModal(ui.Modal):
    def __init__(self, view):
        super().__init__(title="Edit Description")
        self._v = view
        self._field = ui.TextInput(label="Description", style=discord.TextStyle.paragraph,
            max_length=4000, required=False, default=view._ed.get("description") or None)
        self.add_item(self._field)
    async def on_submit(self, interaction):
        self._v._ed["description"] = self._field.value or None
        self._v._rebuild()
        await interaction.response.edit_message(view=self._v)

class _AuthorModal(ui.Modal):
    def __init__(self, view):
        super().__init__(title="Edit Author")
        self._v = view
        self._name = ui.TextInput(label="Author Name", max_length=256, required=False,
            default=view._ed.get("author_name") or None)
        self._icon = ui.TextInput(label="Author Icon URL", placeholder="https://...",
            required=False, default=view._ed.get("author_icon") or None)
        self.add_item(self._name); self.add_item(self._icon)
    async def on_submit(self, interaction):
        self._v._ed["author_name"] = self._name.value.strip() or None
        self._v._ed["author_icon"] = self._icon.value.strip() or None
        self._v._rebuild()
        await interaction.response.edit_message(view=self._v)

class _FooterModal(ui.Modal):
    def __init__(self, view):
        super().__init__(title="Edit Footer")
        self._v = view
        self._text = ui.TextInput(label="Footer Text", max_length=2048, required=False,
            default=view._ed.get("footer_text") or None)
        self._icon = ui.TextInput(label="Footer Icon URL", placeholder="https://...",
            required=False, default=view._ed.get("footer_icon") or None)
        self.add_item(self._text); self.add_item(self._icon)
    async def on_submit(self, interaction):
        self._v._ed["footer_text"] = self._text.value.strip() or None
        self._v._ed["footer_icon"] = self._icon.value.strip() or None
        self._v._rebuild()
        await interaction.response.edit_message(view=self._v)

class _ColorModal(ui.Modal):
    def __init__(self, view):
        super().__init__(title="Edit Color")
        self._v = view
        current = view._ed.get("color")
        self._field = ui.TextInput(label="Hex Color", placeholder="#FF0000", max_length=7,
            default=f"#{current:06X}" if current else None)
        self.add_item(self._field)
    async def on_submit(self, interaction):
        try:
            self._v._ed["color"] = int(self._field.value.strip("#"), 16)
            self._v._rebuild()
            await interaction.response.edit_message(view=self._v)
        except ValueError:
            await interaction.response.send_message("Invalid color. Use hex like `#FF0000`.", ephemeral=True)

class _ImagesModal(ui.Modal):
    def __init__(self, view):
        super().__init__(title="Edit Images")
        self._v = view
        self._thumbnail = ui.TextInput(label="Thumbnail URL (optional)", placeholder="https://...",
            required=False, default=view._ed.get("thumbnail") or None)
        self._image = ui.TextInput(label="Image URL (optional)", placeholder="https://...",
            required=False, default=view._ed.get("image") or None)
        self.add_item(self._thumbnail); self.add_item(self._image)
    async def on_submit(self, interaction):
        self._v._ed["thumbnail"] = self._thumbnail.value.strip() or None
        self._v._ed["image"]     = self._image.value.strip() or None
        self._v._rebuild()
        await interaction.response.edit_message(view=self._v)

class _TimestampModal(ui.Modal):
    def __init__(self, view):
        super().__init__(title="Set Timestamp")
        self._v = view
        self._field = ui.TextInput(label="ISO timestamp or 'now'",
            placeholder="2024-01-01T00:00:00 or now")
        self.add_item(self._field)
    async def on_submit(self, interaction):
        from datetime import datetime, timezone
        try:
            v  = self._field.value.strip().lower()
            ts = datetime.now(timezone.utc) if v == "now" else datetime.fromisoformat(self._field.value.strip())
            self._v._ed["timestamp"] = ts.isoformat()
            self._v._rebuild()
            await interaction.response.edit_message(view=self._v)
        except ValueError:
            await interaction.response.send_message(
                "Invalid format. Use ISO like `2024-01-01T12:00:00` or `now`.", ephemeral=True)

class _ImportModal(ui.Modal):
    def __init__(self, view):
        super().__init__(title="Import JSON")
        self._v = view
        self._field = ui.TextInput(label="Embed JSON", placeholder='{"title": "..."}',
            style=discord.TextStyle.paragraph)
        self.add_item(self._field)
    async def on_submit(self, interaction):
        try:
            data = json.loads(self._field.value)
            ed   = self._v._ed
            ed["title"]       = data.get("title")
            ed["description"] = data.get("description")
            ed["color"]       = data.get("color")
            ed["timestamp"]   = data.get("timestamp")
            ed["fields"]      = [
                {"name": f.get("name",""), "value": f.get("value",""), "inline": f.get("inline",False)}
                for f in data.get("fields", [])
            ]
            if data.get("author"):
                ed["author_name"] = data["author"].get("name")
                ed["author_icon"] = data["author"].get("icon_url")
            if data.get("footer"):
                ed["footer_text"] = data["footer"].get("text")
                ed["footer_icon"] = data["footer"].get("icon_url")
            ed["thumbnail"] = (data.get("thumbnail") or {}).get("url")
            ed["image"]     = (data.get("image") or {}).get("url")
            self._v._rebuild()
            await interaction.response.edit_message(view=self._v)
        except Exception as ex:
            await interaction.response.send_message(f"Invalid JSON: `{ex}`", ephemeral=True)

class _AddFieldModal(ui.Modal):
    def __init__(self, view):
        super().__init__(title="Add Field")
        self._v      = view
        self._name   = ui.TextInput(label="Field Name",  max_length=256)
        self._value  = ui.TextInput(label="Field Value", style=discord.TextStyle.paragraph, max_length=1024)
        self._inline = ui.TextInput(label="Inline? (yes/no)", max_length=3, required=False, default="no")
        self.add_item(self._name); self.add_item(self._value); self.add_item(self._inline)
    async def on_submit(self, interaction):
        self._v._ed["fields"].append({
            "name":   self._name.value,
            "value":  self._value.value,
            "inline": self._inline.value.strip().lower() in ("yes","y","true"),
        })
        self._v._rebuild()
        await interaction.response.edit_message(view=self._v)

class _AddButtonModal(ui.Modal):
    def __init__(self, view):
        super().__init__(title="Add Link Button")
        self._v     = view
        self._label = ui.TextInput(label="Button Label", max_length=80)
        self._url   = ui.TextInput(label="Button URL",   placeholder="https://...")
        self.add_item(self._label); self.add_item(self._url)
    async def on_submit(self, interaction):
        url = self._url.value.strip()
        if not url.startswith("http"):
            await interaction.response.send_message("Invalid URL — must start with `https://`.", ephemeral=True)
            return
        self._v._buttons.append({"label": self._label.value, "url": url})
        self._v._rebuild()
        await interaction.response.edit_message(view=self._v)

# Dropdown modals (container builder only)
class _SetDropdownPlaceholderModal(ui.Modal):
    def __init__(self, view):
        super().__init__(title="Set Dropdown Placeholder")
        self._v = view
        dd = view._dropdowns[0] if view._dropdowns else None
        self._field = ui.TextInput(label="Placeholder Text", placeholder="Choose an option...",
            max_length=80, default=(dd.get("placeholder","") if dd else None))
        self.add_item(self._field)
    async def on_submit(self, interaction):
        if self._v._dropdowns:
            self._v._dropdowns[0]["placeholder"] = self._field.value
        else:
            self._v._dropdowns.append({"placeholder": self._field.value,
                "min_values":1,"max_values":1,"options":[]})
        self._v._rebuild()
        await interaction.response.edit_message(view=self._v)

class _AddDropdownOptionModal(ui.Modal):
    def __init__(self, view):
        super().__init__(title="Add Dropdown Option")
        self._v     = view
        self._label = ui.TextInput(label="Option Name (shown in menu)", max_length=100)
        self._desc  = ui.TextInput(label="Option Description (shown in menu)", max_length=100, required=False)
        self.add_item(self._label); self.add_item(self._desc)
    async def on_submit(self, interaction):
        label = self._label.value.strip()
        if not label:
            await interaction.response.send_message("Option name cannot be empty.", ephemeral=True); return
        if not self._v._dropdowns:
            self._v._dropdowns.append({"placeholder":"Choose an option...","min_values":1,"max_values":1,"options":[]})
        dd = self._v._dropdowns[0]
        if len(dd["options"]) >= 25:
            await interaction.response.send_message("Maximum 25 options allowed.", ephemeral=True); return
        value = re.sub(r"[^a-z0-9_]","",label.lower().replace(" ","_"))[:100] or f"opt_{len(dd['options'])}"
        existing = {o["value"] for o in dd["options"]}
        if value in existing: value = f"{value}_{len(dd['options'])}"
        opt = {"label":label,"value":value}
        if self._desc.value.strip(): opt["description"] = self._desc.value.strip()
        dd["options"].append(opt)
        dd["max_values"] = min(dd["min_values"], len(dd["options"]))
        self._v._rebuild()
        await interaction.response.edit_message(view=self._v)

class _OptionContentModal(ui.Modal):
    def __init__(self, view, opt_val):
        super().__init__(title="Response — Content")
        self._v = view; self._opt_val = opt_val
        resp = view._dd_responses.get(opt_val, {})
        self._title = ui.TextInput(label="Title", max_length=256, default=resp.get("title") or None)
        self._body  = ui.TextInput(label="Body / Description", style=discord.TextStyle.paragraph,
            max_length=2000, required=False, default=resp.get("description") or None)
        self._color = ui.TextInput(label="Color (hex, optional)", placeholder="#2f3136",
            max_length=7, required=False,
            default=f"#{resp['color']:06X}" if resp.get("color") else None)
        self.add_item(self._title); self.add_item(self._body); self.add_item(self._color)
    async def on_submit(self, interaction):
        resp = self._v._dd_responses.setdefault(self._opt_val, {})
        resp["title"] = self._title.value
        resp["description"] = self._body.value or None
        try: resp["color"] = int(self._color.value.strip("#"),16) if self._color.value.strip() else None
        except ValueError: resp["color"] = None
        self._v._rebuild()
        await interaction.response.edit_message(view=self._v)

class _OptionAuthorModal(ui.Modal):
    def __init__(self, view, opt_val):
        super().__init__(title="Response — Author")
        self._v = view; self._opt_val = opt_val
        resp = view._dd_responses.get(opt_val, {})
        self._name = ui.TextInput(label="Author Name", max_length=256, required=False,
            default=resp.get("author_name") or None)
        self._icon = ui.TextInput(label="Author Icon URL (optional)", placeholder="https://...",
            required=False, default=resp.get("author_icon") or None)
        self.add_item(self._name); self.add_item(self._icon)
    async def on_submit(self, interaction):
        resp = self._v._dd_responses.setdefault(self._opt_val, {})
        resp["author_name"] = self._name.value.strip() or None
        resp["author_icon"] = self._icon.value.strip() or None
        self._v._rebuild()
        await interaction.response.edit_message(view=self._v)

class _OptionFooterModal(ui.Modal):
    def __init__(self, view, opt_val):
        super().__init__(title="Response — Footer")
        self._v = view; self._opt_val = opt_val
        resp = view._dd_responses.get(opt_val, {})
        self._text = ui.TextInput(label="Footer Text", max_length=2048, required=False,
            default=resp.get("footer_text") or None)
        self._icon = ui.TextInput(label="Footer Icon URL (optional)", placeholder="https://...",
            required=False, default=resp.get("footer_icon") or None)
        self.add_item(self._text); self.add_item(self._icon)
    async def on_submit(self, interaction):
        resp = self._v._dd_responses.setdefault(self._opt_val, {})
        resp["footer_text"] = self._text.value or None
        resp["footer_icon"] = self._icon.value.strip() or None
        self._v._rebuild()
        await interaction.response.edit_message(view=self._v)

class _OptionImagesModal(ui.Modal):
    def __init__(self, view, opt_val):
        super().__init__(title="Response — Images")
        self._v = view; self._opt_val = opt_val
        resp = view._dd_responses.get(opt_val, {})
        self._thumbnail = ui.TextInput(label="Thumbnail URL (optional)", placeholder="https://...",
            required=False, default=resp.get("thumbnail") or None)
        self._image = ui.TextInput(label="Image URL (optional)", placeholder="https://...",
            required=False, default=resp.get("image") or None)
        self.add_item(self._thumbnail); self.add_item(self._image)
    async def on_submit(self, interaction):
        resp = self._v._dd_responses.setdefault(self._opt_val, {})
        resp["thumbnail"] = self._thumbnail.value.strip() or None
        resp["image"]     = self._image.value.strip() or None
        self._v._rebuild()
        await interaction.response.edit_message(view=self._v)


# ── Shared control-panel helpers ──────────────────────────────────────────────
# These are mixed into both builder views via a mixin so the panel code
# (fields, buttons, dropdown, option) is written exactly once.

class _BuilderMixin:
    """
    Provides _ctrl_fields, _ctrl_buttons, _ctrl_dropdown, _ctrl_option panels
    and all shared callbacks. Subclasses must provide:
      self._ed, self._buttons, self._dropdowns, self._dd_responses,
      self.author_id, self._mode, self._cur_opt
    and implement _rebuild(), _ctrl_editor(), _ctrl_send(), _ctrl_sent().
    """

    async def _guard(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "Only the person who ran this command can use these controls.", ephemeral=True)
            return False
        return True

    # ── fields panel ──────────────────────────────────────────────────────

    def _ctrl_fields(self) -> None:
        fields = self._ed.get("fields", [])
        lines  = (
            "\n".join(
                f"> **{i+1}.** `{f['name']}`: {f['value'][:60]}{'…' if len(f['value'])>60 else ''}"
                for i, f in enumerate(fields)
            ) or "> No fields yet."
        )
        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay(f"**Fields Manager ({len(fields)})**"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(lines))
        c.add_item(ui.Separator(visible=False))

        add_btn   = ui.Button(label="Add Field", style=discord.ButtonStyle.success,   custom_id="f_add")
        clear_btn = ui.Button(label="Clear All", style=discord.ButtonStyle.danger,    custom_id="f_clear")
        back_btn  = ui.Button(label="← Back",    style=discord.ButtonStyle.secondary, custom_id="f_back")

        async def add_cb(i):
            if not await self._guard(i): return
            await i.response.send_modal(_AddFieldModal(self))
        async def clear_cb(i):
            if not await self._guard(i): return
            self._ed["fields"] = []
            self._rebuild()
            await i.response.edit_message(view=self)
        async def back_cb(i):
            if not await self._guard(i): return
            self._mode = "editor"; self._rebuild()
            await i.response.edit_message(view=self)

        add_btn.callback = add_cb; clear_btn.callback = clear_cb; back_btn.callback = back_cb
        c.add_item(ui.ActionRow(add_btn, clear_btn, back_btn))
        self.add_item(c)

    # ── buttons panel ─────────────────────────────────────────────────────

    def _ctrl_buttons(self) -> None:
        lines = (
            "\n".join(f"> **{i+1}.** `{b['label']}` → {b['url']}" for i, b in enumerate(self._buttons))
            or "> No buttons yet. Only link (URL) buttons are supported."
        )
        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay(f"**Buttons Manager ({len(self._buttons)})**"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(lines))
        c.add_item(ui.Separator(visible=False))

        add_btn   = ui.Button(label="Add Button", style=discord.ButtonStyle.success,   custom_id="btn_add")
        clear_btn = ui.Button(label="Clear All",  style=discord.ButtonStyle.danger,    custom_id="btn_clear")
        back_btn  = ui.Button(label="← Back",     style=discord.ButtonStyle.secondary, custom_id="btn_back")

        async def add_cb(i):
            if not await self._guard(i): return
            await i.response.send_modal(_AddButtonModal(self))
        async def clear_cb(i):
            if not await self._guard(i): return
            self._buttons.clear(); self._rebuild()
            await i.response.edit_message(view=self)
        async def back_cb(i):
            if not await self._guard(i): return
            self._mode = "editor"; self._rebuild()
            await i.response.edit_message(view=self)

        add_btn.callback = add_cb; clear_btn.callback = clear_cb; back_btn.callback = back_cb
        c.add_item(ui.ActionRow(add_btn, clear_btn, back_btn))
        self.add_item(c)

    # ── dropdown panel (container builder only) ───────────────────────────

    def _ctrl_dropdown(self) -> None:
        dd   = self._dropdowns[0] if self._dropdowns else None
        opts = dd.get("options", []) if dd else []
        ph   = dd.get("placeholder", "Not set") if dd else "Not set"

        lines = [f"**Dropdown Manager**\n\n-# Placeholder: **{ph}**  |  Options: **{len(opts)}**"]
        for i, opt in enumerate(opts, 1):
            has_resp  = "✅" if self._dd_responses.get(opt["value"], {}).get("title") else "❌"
            desc_part = f" — {opt['description']}" if opt.get("description") else ""
            lines.append(f"> **{i}.** `{opt['label']}`{desc_part}  [Response: {has_resp}]")

        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay("\n".join(lines)))
        c.add_item(ui.Separator())
        c.add_item(ui.Separator(visible=False))

        ph_btn  = ui.Button(label="Set Placeholder", style=discord.ButtonStyle.secondary, custom_id="dd_ph")
        add_btn = ui.Button(label="Add Option",      style=discord.ButtonStyle.success,   custom_id="dd_add")
        clr_btn = ui.Button(label="Clear All",       style=discord.ButtonStyle.danger,    custom_id="dd_clear")
        bk_btn  = ui.Button(label="← Back",          style=discord.ButtonStyle.secondary, custom_id="dd_back")

        async def ph_cb(i):
            if not await self._guard(i): return
            await i.response.send_modal(_SetDropdownPlaceholderModal(self))
        async def add_cb(i):
            if not await self._guard(i): return
            if len(opts) >= 25:
                await i.response.send_message("Maximum 25 options.", ephemeral=True); return
            await i.response.send_modal(_AddDropdownOptionModal(self))
        async def clr_cb(i):
            if not await self._guard(i): return
            self._dropdowns.clear(); self._dd_responses.clear(); self._rebuild()
            await i.response.edit_message(view=self)
        async def bk_cb(i):
            if not await self._guard(i): return
            self._mode = "editor"; self._rebuild()
            await i.response.edit_message(view=self)

        ph_btn.callback = ph_cb; add_btn.callback = add_cb
        clr_btn.callback = clr_cb; bk_btn.callback = bk_cb
        c.add_item(ui.ActionRow(ph_btn, add_btn, clr_btn, bk_btn))

        if opts:
            sel = ui.Select(
                placeholder="Select an option to edit its response...",
                custom_id="dd_sel",
                options=[
                    discord.SelectOption(label=o["label"][:100], value=o["value"][:100],
                        description=o.get("description") or None)
                    for o in opts[:25]
                ],
            )
            async def sel_cb(i):
                if not await self._guard(i): return
                self._mode = "option"; self._cur_opt = i.data["values"][0]
                self._rebuild()
                await i.response.edit_message(view=self)
            sel.callback = sel_cb
            c.add_item(ui.ActionRow(sel))

        self.add_item(c)

    # ── option panel ──────────────────────────────────────────────────────

    def _ctrl_option(self) -> None:
        ov   = self._cur_opt
        dd   = self._dropdowns[0] if self._dropdowns else None
        opt  = next((o for o in (dd or {}).get("options",[]) if o["value"] == ov), None)
        lbl  = opt["label"] if opt else (ov or "Unknown")
        resp = self._dd_responses.get(ov, {})
        color_str    = f"#{resp['color']:06X}" if resp.get("color") else "Default"
        desc_preview = resp.get("description") or "Not set"
        if len(desc_preview) > 120: desc_preview = desc_preview[:120] + "…"

        lines = [
            f"**Response Embed — {lbl}**\n",
            f"-# Title: **{resp.get('title') or '❌ Not set (required)'}**",
            f"-# Description: {desc_preview}",
            f"-# Author: {resp.get('author_name') or 'Not set'}",
            f"-# Color: `{color_str}`",
            f"-# Footer: {resp.get('footer_text') or 'Not set'}",
            f"-# Thumbnail: {'✅ Set' if resp.get('thumbnail') else 'Not set'}",
            f"-# Image: {'✅ Set' if resp.get('image') else 'Not set'}",
        ]
        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay("\n".join(lines)))
        c.add_item(ui.Separator())
        c.add_item(ui.Separator(visible=False))

        content_btn = ui.Button(label="Set Content",  style=discord.ButtonStyle.primary,   custom_id="oe_content")
        author_btn  = ui.Button(label="Set Author",   style=discord.ButtonStyle.secondary, custom_id="oe_author")
        footer_btn  = ui.Button(label="Set Footer",   style=discord.ButtonStyle.secondary, custom_id="oe_footer")
        images_btn  = ui.Button(label="Set Images",   style=discord.ButtonStyle.secondary, custom_id="oe_images")
        back_btn    = ui.Button(label="← Dropdown",   style=discord.ButtonStyle.secondary, custom_id="oe_back")

        async def content_cb(i):
            if not await self._guard(i): return
            await i.response.send_modal(_OptionContentModal(self, ov))
        async def author_cb(i):
            if not await self._guard(i): return
            await i.response.send_modal(_OptionAuthorModal(self, ov))
        async def footer_cb(i):
            if not await self._guard(i): return
            await i.response.send_modal(_OptionFooterModal(self, ov))
        async def images_cb(i):
            if not await self._guard(i): return
            await i.response.send_modal(_OptionImagesModal(self, ov))
        async def back_cb(i):
            if not await self._guard(i): return
            self._mode = "dropdown"; self._cur_opt = None
            self._rebuild()
            await i.response.edit_message(view=self)

        content_btn.callback = content_cb; author_btn.callback  = author_cb
        footer_btn.callback  = footer_cb;  images_btn.callback  = images_cb
        back_btn.callback    = back_btn.callback = back_cb
        c.add_item(ui.ActionRow(content_btn, author_btn, footer_btn))
        c.add_item(ui.ActionRow(images_btn, back_btn))
        self.add_item(c)

    # ── shared editor callbacks ───────────────────────────────────────────

    async def _cb_title(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(_TitleModal(self))
    async def _cb_desc(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(_DescModal(self))
    async def _cb_author(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(_AuthorModal(self))
    async def _cb_footer(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(_FooterModal(self))
    async def _cb_color(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(_ColorModal(self))
    async def _cb_images(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(_ImagesModal(self))
    async def _cb_ts(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(_TimestampModal(self))
    async def _cb_import(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(_ImportModal(self))
    async def _cb_export(self, i):
        if not await self._guard(i): return
        ed  = self._ed
        obj = {k: v for k, v in {
            "title":       ed.get("title"),
            "description": ed.get("description"),
            "color":       ed.get("color"),
            "timestamp":   ed.get("timestamp"),
            "fields":      ed.get("fields") or [],
            "author":      {"name": ed["author_name"], "icon_url": ed.get("author_icon")} if ed.get("author_name") else None,
            "footer":      {"text": ed["footer_text"], "icon_url": ed.get("footer_icon")} if ed.get("footer_text") else None,
            "thumbnail":   {"url": ed["thumbnail"]} if ed.get("thumbnail") else None,
            "image":       {"url": ed["image"]} if ed.get("image") else None,
        }.items() if v is not None}
        js     = json.dumps(obj, indent=2)
        chunks = [js[k:k+1900] for k in range(0, len(js), 1900)]
        await i.response.send_message(f"```json\n{chunks[0]}\n```", ephemeral=True)
    async def _cb_fields(self, i):
        if not await self._guard(i): return
        self._mode = "fields"; self._rebuild()
        await i.response.edit_message(view=self)
    async def _cb_btns(self, i):
        if not await self._guard(i): return
        self._mode = "buttons"; self._rebuild()
        await i.response.edit_message(view=self)
    async def _cb_cancel(self, i):
        if not await self._guard(i): return
        self._mode = "editor"; self._rebuild()
        await i.response.edit_message(view=self)
    async def _cb_discard(self, i):
        if not await self._guard(i): return
        try: await i.message.delete()
        except Exception: pass
        await i.response.defer()


# ═══════════════════════════════════════════════════════════════════════════════
# ── Container Builder (Components V2 output) ──────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

class EmbedBuilderView(_BuilderMixin, ui.LayoutView):

    def __init__(self, author_id, embed_data=None, buttons=None, dropdowns=None,
                 dd_responses=None, target_message=None, send_label="Send Message"):
        ui.LayoutView.__init__(self, timeout=600)
        self.author_id       = author_id
        self._ed             = embed_data   if embed_data   is not None else _default_embed_data()
        self._buttons        = buttons      if buttons      is not None else []
        self._dropdowns      = dropdowns    if dropdowns    is not None else []
        self._dd_responses   = dd_responses if dd_responses is not None else {}
        self.target_message  = target_message
        self.send_label      = send_label
        self._mode           = "editor"
        self._cur_opt: str | None = None
        self._sent_mention: str = ""
        self._rebuild()

    def _rebuild(self) -> None:
        self.clear_items()
        self.add_item(self._build_preview())
        {
            "editor":   self._ctrl_editor,
            "fields":   self._ctrl_fields,
            "buttons":  self._ctrl_buttons,
            "dropdown": self._ctrl_dropdown,
            "option":   self._ctrl_option,
            "send":     self._ctrl_send,
            "sent":     self._ctrl_sent,
        }[self._mode]()

    def _build_preview(self) -> ui.Container:
        c = ui.Container(accent_color=self._ed.get("color") or 0x2F3136)
        _render_into(c, self._ed, self._buttons, self._dropdowns, self._dd_responses)
        return c

    def _ctrl_editor(self) -> None:
        S, P, G, D = (discord.ButtonStyle.secondary, discord.ButtonStyle.primary,
                      discord.ButtonStyle.success, discord.ButtonStyle.danger)
        dd    = self._dropdowns[0] if self._dropdowns else None
        dd_st = f"{len(dd['options'])} option(s)" if dd else "None"

        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay("**Container Embed Builder**"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(
            f"-# Fields: **{len(self._ed.get('fields',[]))}**"
            f"  |  Buttons: **{len(self._buttons)}**"
            f"  |  Dropdown: **{dd_st}**"
        ))
        c.add_item(ui.Separator(visible=False))

        row0 = ui.ActionRow(
            ui.Button(label="Title",       style=S, custom_id="eb_title"),
            ui.Button(label="Description", style=S, custom_id="eb_desc"),
            ui.Button(label="Author",      style=S, custom_id="eb_author"),
            ui.Button(label="Footer",      style=S, custom_id="eb_footer"),
            ui.Button(label="Color",       style=S, custom_id="eb_color"),
        )
        row1 = ui.ActionRow(
            ui.Button(label="Images",      style=S, custom_id="eb_images"),
            ui.Button(label="Timestamp",   style=S, custom_id="eb_ts"),
            ui.Button(label="Import JSON", style=S, custom_id="eb_import"),
            ui.Button(label="Export JSON", style=S, custom_id="eb_export"),
        )
        row2 = ui.ActionRow(
            ui.Button(label=f"Fields ({len(self._ed.get('fields',[]))})", style=P, custom_id="eb_fields"),
            ui.Button(label=f"Buttons ({len(self._buttons)})",            style=G, custom_id="eb_btns"),
            ui.Button(label="Dropdown",                                   style=P, custom_id="eb_dd"),
        )
        send_lbl = self.send_label if self.target_message is None else "Finish"
        row3 = ui.ActionRow(
            ui.Button(label=send_lbl,  style=G, custom_id="eb_send"),
            ui.Button(label="Discard", style=D, custom_id="eb_discard"),
        )
        cb_map = {
            "eb_title": self._cb_title,   "eb_desc":    self._cb_desc,
            "eb_author": self._cb_author, "eb_footer":  self._cb_footer,
            "eb_color": self._cb_color,   "eb_images":  self._cb_images,
            "eb_ts":    self._cb_ts,      "eb_import":  self._cb_import,
            "eb_export": self._cb_export, "eb_fields":  self._cb_fields,
            "eb_btns":  self._cb_btns,    "eb_dd":      self._cb_dd,
            "eb_send":  self._cb_send,    "eb_discard": self._cb_discard,
        }
        for row in (row0, row1, row2, row3):
            for item in row.children: item.callback = cb_map[item.custom_id]
            c.add_item(row)
        self.add_item(c)

    async def _cb_dd(self, i):
        if not await self._guard(i): return
        self._mode = "dropdown"; self._rebuild()
        await i.response.edit_message(view=self)

    def _ctrl_send(self) -> None:
        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay("**Send Container Embed**"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay("-# Select the channel to send your embed to."))
        c.add_item(ui.Separator(visible=False))
        sel_row = ui.ActionRow(ui.ChannelSelect(
            placeholder="Select a channel...",
            custom_id="eb_channel_sel",
            channel_types=[discord.ChannelType.text, discord.ChannelType.news],
        ))
        sel_row.children[0].callback = self._cb_channel_sel
        c.add_item(sel_row)
        cancel_btn = ui.Button(label="Cancel", style=discord.ButtonStyle.secondary, custom_id="eb_cancel")
        cancel_btn.callback = self._cb_cancel
        c.add_item(ui.ActionRow(cancel_btn))
        self.add_item(c)

    def _ctrl_sent(self) -> None:
        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay("**Container Embed Sent**"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(f"Your embed was sent to {self._sent_mention}."))
        c.add_item(ui.Separator(visible=False))
        new_btn = ui.Button(label="Build Another", style=discord.ButtonStyle.secondary, custom_id="eb_new")
        new_btn.callback = self._cb_reset
        c.add_item(ui.ActionRow(new_btn))
        self.add_item(c)

    async def _cb_send(self, i):
        if not await self._guard(i): return
        if self.target_message is not None:
            try:
                updated_lv = _build_sent_layoutview(self._ed, self._buttons, self._dropdowns, self._dd_responses)
                await self.target_message.edit(view=updated_lv)
                self._mode = "sent"
                self._sent_mention = self.target_message.channel.mention
                self._rebuild()
                await i.response.edit_message(view=self)
            except Exception as ex:
                await i.response.send_message(f"Failed to update: `{ex}`", ephemeral=True)
        else:
            self._mode = "send"; self._rebuild()
            await i.response.edit_message(view=self)

    async def _cb_channel_sel(self, interaction: discord.Interaction):
        if not await self._guard(interaction): return
        channel_id = int(interaction.data["values"][0])
        channel    = interaction.guild.get_channel(channel_id)
        if channel is None:
            await interaction.response.send_message("Could not find that channel.", ephemeral=True); return
        try:
            final_lv = _build_sent_layoutview(self._ed, self._buttons, self._dropdowns, self._dd_responses)
            sent     = await channel.send(view=final_lv)
            save_embed_message(interaction.guild.id, channel.id, sent.id, interaction.user.id)
            if self._dropdowns and self._dd_responses:
                save_dropdown_responses(interaction.guild.id, sent.id, self._dd_responses)
            self._mode = "sent"; self._sent_mention = channel.mention
            self._rebuild()
            await interaction.response.edit_message(view=self)
        except discord.Forbidden:
            await interaction.response.send_message(
                f"I don't have permission to send messages in {channel.mention}.", ephemeral=True)
        except Exception as ex:
            await interaction.response.send_message(f"Failed to send: `{ex}`", ephemeral=True)

    async def _cb_reset(self, i):
        if not await self._guard(i): return
        self._ed = _default_embed_data(); self._buttons = []; self._dropdowns = []
        self._dd_responses = {}; self._mode = "editor"; self._cur_opt = None
        self._sent_mention = ""; self.target_message = None
        self._rebuild()
        await i.response.edit_message(view=self)


# ═══════════════════════════════════════════════════════════════════════════════
# ── Normal Embed Builder (classic discord.Embed output) ───────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

class NormalEmbedBuilderView(_BuilderMixin, ui.LayoutView):
    """
    Same fields/buttons UX as EmbedBuilderView but sends a classic discord.Embed.
    No dropdown support (embeds don't support persistent selects).
    Controls are still Components V2.
    """

    def __init__(self, author_id: int, target_message: discord.Message | None = None,
                 send_label: str = "Send Embed"):
        ui.LayoutView.__init__(self, timeout=600)
        self.author_id      = author_id
        self._ed            = _default_embed_data()
        self._buttons: list = []
        self._dropdowns     = []        # unused but required by mixin
        self._dd_responses  = {}        # unused but required by mixin
        self.target_message = target_message
        self.send_label     = send_label
        self._mode          = "editor"
        self._cur_opt       = None
        self._sent_mention: str = ""
        self._rebuild()

    # ── preview: rendered as a real discord.Embed shown as a text summary ─

    def _build_preview(self) -> ui.Container:
        """Show a text summary of the embed being built."""
        ed        = self._ed
        color_str = f"#{ed['color']:06X}" if ed.get("color") else "Default"
        lines     = ["###  Preview\n"]
        if ed.get("author_name"): lines.append(f"**{ed['author_name']}**")
        if ed.get("title"):       lines.append(f"## {ed['title']}")
        if ed.get("description"): lines.append(ed["description"][:300])
        for f in ed.get("fields", [])[:5]:
            lines.append(f"**{f['name']}**\n{f['value'][:80]}")
        if ed.get("footer_text"): lines.append(f"-# {ed['footer_text']}")
        lines.append(
            f"\n> **Color:** `{color_str}`"
            f"  ·  **Fields:** `{len(ed.get('fields',[]))}`"
            f"  ·  **Buttons:** `{len(self._buttons)}`"
        )
        if ed.get("thumbnail"): lines.append("> **Thumbnail:** set")
        if ed.get("image"):     lines.append("> **Image:** set")
        if ed.get("timestamp"): lines.append("> **Timestamp:** set")

        c = ui.Container(accent_color=ed.get("color") or 0x2F3136)
        c.add_item(ui.TextDisplay("\n".join(lines)))
        return c

    # ── rebuild ───────────────────────────────────────────────────────────

    def _rebuild(self) -> None:
        self.clear_items()
        self.add_item(self._build_preview())
        {
            "editor":  self._ctrl_editor,
            "fields":  self._ctrl_fields,
            "buttons": self._ctrl_buttons,
            "send":    self._ctrl_send,
            "sent":    self._ctrl_sent,
        }[self._mode]()

    # ── editor panel ──────────────────────────────────────────────────────

    def _ctrl_editor(self) -> None:
        S, P, G, D = (discord.ButtonStyle.secondary, discord.ButtonStyle.primary,
                      discord.ButtonStyle.success, discord.ButtonStyle.danger)

        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay("**Normal Embed Builder**"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(
            f"-# Fields: **{len(self._ed.get('fields',[]))}**"
            f"  |  Buttons: **{len(self._buttons)}**"
        ))
        c.add_item(ui.Separator(visible=False))

        row0 = ui.ActionRow(
            ui.Button(label="Title",       style=S, custom_id="ne_title"),
            ui.Button(label="Description", style=S, custom_id="ne_desc"),
            ui.Button(label="Author",      style=S, custom_id="ne_author"),
            ui.Button(label="Footer",      style=S, custom_id="ne_footer"),
            ui.Button(label="Color",       style=S, custom_id="ne_color"),
        )
        row1 = ui.ActionRow(
            ui.Button(label="Images",      style=S, custom_id="ne_images"),
            ui.Button(label="Timestamp",   style=S, custom_id="ne_ts"),
            ui.Button(label="Import JSON", style=S, custom_id="ne_import"),
            ui.Button(label="Export JSON", style=S, custom_id="ne_export"),
        )
        row2 = ui.ActionRow(
            ui.Button(label=f"Fields ({len(self._ed.get('fields',[]))})", style=P, custom_id="ne_fields"),
            ui.Button(label=f"Buttons ({len(self._buttons)})",            style=G, custom_id="ne_btns"),
        )
        send_lbl = self.send_label if self.target_message is None else "Finish"
        row3 = ui.ActionRow(
            ui.Button(label=send_lbl,  style=G, custom_id="ne_send"),
            ui.Button(label="Discard", style=D, custom_id="ne_discard"),
        )
        cb_map = {
            "ne_title":   self._cb_title,   "ne_desc":    self._cb_desc,
            "ne_author":  self._cb_author,  "ne_footer":  self._cb_footer,
            "ne_color":   self._cb_color,   "ne_images":  self._cb_images,
            "ne_ts":      self._cb_ts,      "ne_import":  self._cb_import,
            "ne_export":  self._cb_export,  "ne_fields":  self._cb_fields,
            "ne_btns":    self._cb_btns,    "ne_send":    self._cb_send,
            "ne_discard": self._cb_discard,
        }
        for row in (row0, row1, row2, row3):
            for item in row.children: item.callback = cb_map[item.custom_id]
            c.add_item(row)
        self.add_item(c)

    # ── send panel ────────────────────────────────────────────────────────

    def _ctrl_send(self) -> None:
        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay("**Send Normal Embed**"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay("-# Select the channel to send your embed to."))
        c.add_item(ui.Separator(visible=False))
        sel_row = ui.ActionRow(ui.ChannelSelect(
            placeholder="Select a channel...",
            custom_id="ne_channel_sel",
            channel_types=[discord.ChannelType.text, discord.ChannelType.news],
        ))
        sel_row.children[0].callback = self._cb_channel_sel
        c.add_item(sel_row)
        cancel_btn = ui.Button(label="Cancel", style=discord.ButtonStyle.secondary, custom_id="ne_cancel")
        cancel_btn.callback = self._cb_cancel
        c.add_item(ui.ActionRow(cancel_btn))
        self.add_item(c)

    def _ctrl_sent(self) -> None:
        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay("**Normal Embed Sent**"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(f"Your embed was sent to {self._sent_mention}."))
        c.add_item(ui.Separator(visible=False))
        new_btn = ui.Button(label="Build Another", style=discord.ButtonStyle.secondary, custom_id="ne_new")
        new_btn.callback = self._cb_reset
        c.add_item(ui.ActionRow(new_btn))
        self.add_item(c)

    # ── callbacks ─────────────────────────────────────────────────────────

    async def _cb_send(self, i):
        if not await self._guard(i): return
        if self.target_message is not None:
            try:
                emb = _ed_to_discord_embed(self._ed)
                bv  = self._build_button_view()
                await self.target_message.edit(embed=emb, view=bv)
                self._mode = "sent"
                self._sent_mention = self.target_message.channel.mention
                self._rebuild()
                await i.response.edit_message(view=self)
            except Exception as ex:
                await i.response.send_message(f"Failed to update: `{ex}`", ephemeral=True)
        else:
            self._mode = "send"; self._rebuild()
            await i.response.edit_message(view=self)

    async def _cb_channel_sel(self, interaction: discord.Interaction):
        if not await self._guard(interaction): return
        channel_id = int(interaction.data["values"][0])
        channel    = interaction.guild.get_channel(channel_id)
        if channel is None:
            await interaction.response.send_message("Could not find that channel.", ephemeral=True); return
        try:
            emb  = _ed_to_discord_embed(self._ed)
            bv   = self._build_button_view()
            sent = await channel.send(embed=emb, view=bv)
            save_embed_message(interaction.guild.id, channel.id, sent.id, interaction.user.id)
            self._mode = "sent"; self._sent_mention = channel.mention
            self._rebuild()
            await interaction.response.edit_message(view=self)
        except discord.Forbidden:
            await interaction.response.send_message(
                f"I don't have permission to send messages in {channel.mention}.", ephemeral=True)
        except Exception as ex:
            await interaction.response.send_message(f"Failed to send: `{ex}`", ephemeral=True)

    def _build_button_view(self) -> discord.ui.View | None:
        """Build a plain discord.ui.View with link buttons if any are set."""
        if not self._buttons:
            return None
        v = discord.ui.View(timeout=None)
        for b in self._buttons[:5]:
            v.add_item(discord.ui.Button(
                label=b["label"][:80], url=b["url"],
                style=discord.ButtonStyle.link,
            ))
        return v

    async def _cb_reset(self, i):
        if not await self._guard(i): return
        self._ed = _default_embed_data(); self._buttons = []
        self._mode = "editor"; self._cur_opt = None
        self._sent_mention = ""; self.target_message = None
        self._rebuild()
        await i.response.edit_message(view=self)


# ═══════════════════════════════════════════════════════════════════════════════
# ── Type-picker view ──────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

class EmbedTypePicker(ui.LayoutView):
    """
    Shown by `embed create`. Two buttons: Container Builder / Normal Embed Builder.
    On click, replaces itself with the chosen builder.
    """

    def __init__(self, author_id: int):
        super().__init__(timeout=60)
        self.author_id = author_id
        self._build()

    def _build(self) -> None:
        self.clear_items()
        c = ui.Container(accent_color=0x2F3136)
        c.add_item(ui.TextDisplay("## Choose Embed Type"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(
            "**Container Builder**\n"
            "-# Uses Components V2 — modern container layout with sections, galleries, "
            "dropdowns and a coloured accent bar.\n\n"
            "**Normal Embed Builder**\n"
            "-# Uses a classic Discord embed — title, description, fields, thumbnail, "
            "image, footer and colour. Supported everywhere."
        ))
        c.add_item(ui.Separator(visible=False))

        container_btn = ui.Button(label="Container Builder", style=discord.ButtonStyle.primary,   custom_id="pick_container")
        normal_btn    = ui.Button(label="Normal Embed",      style=discord.ButtonStyle.secondary, custom_id="pick_normal")
        cancel_btn    = ui.Button(label="Cancel",            style=discord.ButtonStyle.danger,    custom_id="pick_cancel")

        container_btn.callback = self._pick_container
        normal_btn.callback    = self._pick_normal
        cancel_btn.callback    = self._pick_cancel

        c.add_item(ui.ActionRow(container_btn, normal_btn, cancel_btn))
        self.add_item(c)

    async def _guard(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "Only the person who ran this command can use these controls.", ephemeral=True)
            return False
        return True

    async def _pick_container(self, interaction: discord.Interaction):
        if not await self._guard(interaction): return
        new_view = EmbedBuilderView(author_id=self.author_id)
        await interaction.response.edit_message(view=new_view)

    async def _pick_normal(self, interaction: discord.Interaction):
        if not await self._guard(interaction): return
        new_view = NormalEmbedBuilderView(author_id=self.author_id)
        await interaction.response.edit_message(view=new_view)

    async def _pick_cancel(self, interaction: discord.Interaction):
        if not await self._guard(interaction): return
        try: await interaction.message.delete()
        except Exception: pass
        await interaction.response.defer()


# ═══════════════════════════════════════════════════════════════════════════════
# ── Cog ───────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

class Embed(commands.Cog):
    def __init__(self, bot):
        self.bot    = bot
        self.client = bot

    def _err_view(self, text: str) -> ui.LayoutView:
        lv = ui.LayoutView(timeout=30)
        c  = ui.Container(accent_color=0xFF4444)
        c.add_item(ui.TextDisplay(text))
        lv.add_item(c)
        return lv

    async def _open_container_editor(self, ctx: commands.Context, target_message=None):
        dd_responses = (
            get_dropdown_responses(ctx.guild.id, target_message.id)
            if target_message is not None else {}
        )
        view = EmbedBuilderView(
            author_id=ctx.author.id,
            dd_responses=dd_responses,
            target_message=target_message,
            send_label="Send Message" if target_message is None else "Finish",
        )
        await ctx.send(view=view)

    @commands.hybrid_group(name="embed", invoke_without_command=True, help="Create or manage saved embeds.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 7, commands.BucketType.user)
    @commands.has_permissions(manage_messages=True)
    async def embed(self, ctx: commands.Context):
        # Root command without subcommand → show picker
        await ctx.send(view=EmbedTypePicker(author_id=ctx.author.id))

    @embed.command(name="create", help="Open the embed builder — choose between Container or Normal embed.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 7, commands.BucketType.user)
    @commands.has_permissions(manage_messages=True)
    async def create_embed(self, ctx: commands.Context):
        await ctx.send(view=EmbedTypePicker(author_id=ctx.author.id))

    @embed.command(name="list", help="List embeds saved by this server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 7, commands.BucketType.user)
    @commands.has_permissions(manage_messages=True)
    async def list_embeds(self, ctx: commands.Context):
        entries = list_embed_messages(ctx.guild.id)
        lv      = ui.LayoutView(timeout=30)
        c       = ui.Container(accent_color=0x2F3136)
        if not entries:
            c.add_item(ui.TextDisplay("**Embed List**\n\n> No saved embeds found for this server."))
        else:
            lines = [
                f"> `{e['message_id']}` · <#{e['channel_id']}> · <@{e['created_by']}>"
                for e in entries[:20]
            ]
            if len(entries) > 20:
                lines.append(f"> …and **{len(entries) - 20}** more.")
            c.add_item(ui.TextDisplay(f"**Embed List ({len(entries)})**\n\n" + "\n".join(lines)))
        lv.add_item(c)
        await ctx.send(view=lv)

    @embed.command(name="edit", help="Edit an existing saved embed.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 7, commands.BucketType.user)
    @commands.has_permissions(manage_messages=True)
    async def edit_embed(self, ctx: commands.Context, message_id: int):
        entry = get_embed_entry(ctx.guild.id, message_id)
        if not entry:
            return await ctx.send(view=self._err_view(
                "<:crossout:1575858163004088370> Not Found\n\n> That message ID is not registered. Use `embed list` to see saved IDs."))
        channel = ctx.guild.get_channel(entry["channel_id"])
        if not channel:
            return await ctx.send(view=self._err_view("<:crossout:1575858163004088370> Channel Not Found\n\n> The stored channel no longer exists."))
        try:
            target = await channel.fetch_message(message_id)
        except discord.NotFound:
            return await ctx.send(view=self._err_view("<:crossout:1575858163004088370> Message Not Found\n\n> That message no longer exists."))
        except discord.Forbidden:
            return await ctx.send(view=self._err_view("<:crossout:1575858163004088370> No Permission\n\n> I can't read messages in that channel."))
        await self._open_container_editor(ctx, target_message=target)

    @embed.command(name="delete", help="Delete a saved embed message entry.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 7, commands.BucketType.user)
    @commands.has_permissions(manage_messages=True)
    async def delete_embed(self, ctx: commands.Context, message_id: int):
        entry = get_embed_entry(ctx.guild.id, message_id)
        if not entry:
            return await ctx.send(view=self._err_view("<:crossout:1575858163004088370> Not Found\n\n> That message ID is not registered."))
        channel = ctx.guild.get_channel(entry["channel_id"])
        note = "Registry entry removed."
        if channel:
            try:
                m = await channel.fetch_message(message_id)
                await m.delete(); note = "Message and registry entry deleted."
            except discord.NotFound:  note = "Message already gone; registry entry removed."
            except discord.Forbidden: note = "No permission to delete message; registry entry removed."
            except Exception:         note = "Could not delete message; registry entry removed."
        delete_embed_entry(ctx.guild.id, message_id)
        lv = ui.LayoutView(timeout=30)
        c  = ui.Container(accent_color=0x57F287)
        c.add_item(ui.TextDisplay(f" Embed Deleted\n\n> {note}"))
        lv.add_item(c)
        await ctx.send(view=lv)


async def setup(bot):
    await bot.add_cog(Embed(bot))