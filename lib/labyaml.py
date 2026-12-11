"""A small YAML subset (block mappings, block lists, flow mappings and flow lists of scalars), read
and written with the standard library only, plus helpers for lab names in a profile.

Scripts in bin/ load lib/ with sys.path.append (not insert), so the standard library always wins a
name clash, which keeps `python3 -I` safe.
"""
import json
import re
import urllib.parse

PLAIN = re.compile(r"^[A-Za-z0-9_./@+~-][A-Za-z0-9_./:@+~() -]*$")
RESERVED = {"true", "false", "null", "yes", "no", "on", "off", "~", ""}


def scalar_out(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    s = str(v)
    if (PLAIN.match(s) and s.lower() not in RESERVED and not re.fullmatch(r"-?\d+", s)
            and ": " not in s and " #" not in s and not s.endswith((" ", ":"))):
        return s
    return json.dumps(s, ensure_ascii=False)


def flow_out(v):
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k}: {flow_out(x)}" for k, x in v.items()) + "}"
    if isinstance(v, list):
        return "[" + ", ".join(flow_out(x) for x in v) + "]"
    return scalar_out(v)


def is_flat(v):
    return all(not isinstance(x, (dict, list)) for x in (v.values() if isinstance(v, dict) else v))


def dump(data, indent=0):
    """Block style, except flat mappings and lists inside a service or list item, which go flow."""
    pad, out = " " * indent, []
    for k, v in data.items():
        if isinstance(v, dict) and v and (indent < 4 or not is_flat(v)):
            out.append(f"{pad}{k}:")
            out.extend(dump(v, indent + 2))
        elif isinstance(v, list) and v and any(isinstance(x, dict) for x in v):
            out.append(f"{pad}{k}:")
            out.extend(f"{pad}  - {flow_out(x)}" for x in v)
        else:
            out.append(f"{pad}{k}: {flow_out(v)}")
    return out


def scalar_in(s):
    s = s.strip()
    if s.startswith('"'):
        return json.loads(s)
    if s.startswith("'"):
        return s[1:-1].replace("''", "'")
    if s in ("null", "~", ""):
        return None
    if s in ("true", "false"):
        return s == "true"
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    return s


def split_flow(body):
    parts, depth, cur, quote = [], 0, "", None
    for ch in body:
        if quote:
            cur += ch
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
        elif ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
            continue
        cur += ch
    if cur.strip():
        parts.append(cur)
    return [p.strip() for p in parts]


def value_in(s):
    s = s.strip()
    if s.startswith("{"):
        out = {}
        for part in split_flow(s[1:-1]):
            k, _, v = part.partition(":")
            out[k.strip()] = value_in(v)
        return out
    if s.startswith("["):
        return [value_in(p) for p in split_flow(s[1:-1])]
    return scalar_in(s)


def strip_comment(line):
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


def load(text):
    lines = [(len(l) - len(l.lstrip(" ")), l.strip())
             for l in (strip_comment(x) for x in text.splitlines()) if l.strip()]
    pos = 0

    def block(indent):
        nonlocal pos
        if pos < len(lines) and lines[pos][1].startswith("- "):
            items = []
            while pos < len(lines) and lines[pos][0] == indent and lines[pos][1].startswith("- "):
                items.append(value_in(lines[pos][1][2:]))
                pos += 1
            return items
        out = {}
        while pos < len(lines) and lines[pos][0] == indent:
            key, _, rest = lines[pos][1].partition(":")
            pos += 1
            if rest.strip():
                out[key.strip()] = value_in(rest)
            elif pos < len(lines) and lines[pos][0] > indent:
                out[key.strip()] = block(lines[pos][0])
            elif pos < len(lines) and lines[pos][0] == indent and lines[pos][1].startswith("- "):
                out[key.strip()] = block(indent)
            else:
                out[key.strip()] = None
        if pos < len(lines) and lines[pos][0] > indent:
            raise SystemExit(f"unexpected indentation at: {lines[pos][1]!r}")
        return out

    return block(lines[0][0]) if lines else {}



def host_of(url):
    return urllib.parse.urlsplit(url).hostname if url else None


def deny_terms(profile):
    """The lab names in a profile, for a leak scan's deny list: every host, the apps domain and the
    cluster's own domain, the cluster-<guid> name, the GUID and the portal service name."""
    lab, cluster = profile.get("lab") or {}, profile.get("cluster") or {}
    urls = [s.get("url") for s in (profile.get("services") or {}).values()]
    urls += [cluster.get("api"), cluster.get("console"), lab.get("lab_ui"), lab.get("workshop_url")]
    terms = {host_of(u) for u in urls if u}
    apps = cluster.get("apps_domain")
    if apps:
        terms |= {apps, apps.split(".", 1)[1] if "." in apps else apps}
    if lab.get("guid"):
        terms |= {lab["guid"], f"cluster-{lab['guid']}"}
    if lab.get("service"):
        terms.add(lab["service"])
    return sorted(t for t in terms if t and t != "catalog.demo.redhat.com")
